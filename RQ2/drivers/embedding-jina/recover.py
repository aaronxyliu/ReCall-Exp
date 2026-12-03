"""Run official Jina code-to-code embeddings and global cosine retrieval."""

import argparse
import hashlib
import json
import mmap
import os
from pathlib import Path
import time

# On M5, the default accelerator can round float32 matrix-multiply operands.
# Keep full precision for cosine rankings and leave BF16 model weights intact.
os.environ["MLX_ENABLE_TF32"] = "0"

import mlx.core as mx
from mlx_lm.models.qwen2 import ModelArgs, Qwen2Model
import numpy as np
from transformers import AutoTokenizer

MODEL = "jinaai/jina-code-embeddings-0.5b"
REVISION = "4db235132dafbe56a8b9c5f59b59795ecf58a4a7"
WEIGHT_HASH = "e4be672e203959409ac76ded4387f324d17539f3456cab628bd66bd5d0439675"
PREFIX = {
    "source": "Candidate code snippet:\n",
    "bundle": "Find an equivalent code snippet given the following code snippet:\n",
}
MAX_LENGTH = 8192
N_DIM = 896
N_SAVED = 11
TIE_EPSILON = 1e-6


def read(path):
    return json.loads(path.read_bytes())


def atomic_json(path, data):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def open_array(path, shape, dtype):
    if path.exists():
        array = np.load(path, mmap_mode="r+")
        if array.shape != shape or array.dtype != np.dtype(dtype):
            raise ValueError(f"Incompatible checkpoint {path}")
        return array
    return np.lib.format.open_memmap(path, mode="w+", dtype=dtype, shape=shape)


class Store:
    def __init__(self, corpus, run, role):
        self.offsets = np.fromfile(corpus / f"{role}.u64", dtype="<u8")
        self.file = (corpus / f"{role}.utf8").open("rb")
        self.text = mmap.mmap(self.file.fileno(), 0, access=mmap.ACCESS_READ)
        count = len(self.offsets) - 1
        self.vectors = open_array(run / f"{role}-vectors.npy", (count, N_DIM), np.float32)
        self.done = open_array(run / f"{role}-done.npy", (count,), np.bool_)
        self.prefix = PREFIX[role]

    def snippet(self, id_):
        lower, upper = self.offsets[id_:id_ + 2]
        return self.prefix + self.text[int(lower):int(upper)].decode("utf-8")

    def commit(self, ids, vectors):
        self.vectors[ids] = vectors
        self.vectors.flush()
        self.done[ids] = True
        self.done.flush()


def encoder(model_path):
    config = read(model_path / "config.json")
    weights = model_path / "model.safetensors"
    with weights.open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != WEIGHT_HASH:
            raise ValueError("Unexpected checkpoint bytes")
    model = Qwen2Model(ModelArgs.from_dict(config))
    model.load_weights(list(mx.load(str(weights)).items()), strict=True)
    model.eval()
    mx.eval(model.parameters())
    tokenizer = AutoTokenizer.from_pretrained(str(model_path), local_files_only=True)
    return model, tokenizer


def batch_embeddings(model, sequences, pad_token):
    # Right padding is invisible to the last real token under causal attention.
    length = max(map(len, sequences))
    tokens = np.full((len(sequences), length), pad_token, dtype=np.int32)
    ends = np.empty(len(sequences), dtype=np.int32)
    for index, sequence in enumerate(sequences):
        tokens[index, :len(sequence)] = sequence
        ends[index] = len(sequence) - 1
    vectors = model(mx.array(tokens))[mx.arange(len(sequences)), mx.array(ends)].astype(mx.float32)
    vectors = vectors / mx.linalg.norm(vectors, axis=1, keepdims=True)
    return np.asarray(vectors)


def encode_missing(store, indices, model, tokenizer, batch_tokens, report):
    todo = np.unique(indices)
    todo = todo[~store.done[todo]]
    n_tokens = 0
    n_embedded = 0
    n_truncated = 0
    for start in range(0, len(todo), 8192):
        chunk = todo[start:start + 8192]
        texts = [store.snippet(int(k)) for k in chunk]
        sequences = tokenizer(texts, truncation=False, verbose=False)["input_ids"]
        n_truncated += sum(len(x) > MAX_LENGTH for x in sequences)
        sequences = [x[:MAX_LENGTH] for x in sequences]
        order = sorted(range(len(chunk)), key=lambda i: len(sequences[i]))
        vectors = np.empty((len(chunk), N_DIM), dtype=np.float32)
        cursor = len(order)
        while cursor:
            length = len(sequences[order[cursor - 1]])
            size = min(cursor, 256, max(1, batch_tokens // length))
            positions = order[cursor - size:cursor]
            batch = [sequences[i] for i in positions]
            vectors[positions] = batch_embeddings(model, batch, tokenizer.pad_token_id)
            cursor -= size
            n_tokens += sum(map(len, batch))
            n_embedded += size
            report(n_embedded, len(todo), n_tokens)
        if not np.isfinite(vectors).all():
            raise ValueError("Non-finite embeddings")
        store.commit(chunk, vectors)
    return {"embedded": n_embedded, "tokens": n_tokens, "truncated": n_truncated}


def exact_rank(source, bundle, block):
    """Save each bundle's top eleven and both directions' top-two margins."""
    src = mx.array(source)
    transpose = src.T
    n_src, n_bundle = len(source), len(bundle)
    n_top = min(n_src, N_SAVED)
    forward_scores = np.empty((n_bundle, n_top), dtype=np.float32)
    forward_indices = np.empty((n_bundle, n_top), dtype=np.int32)
    reverse_best = np.full(n_src, -np.inf, dtype=np.float32)
    reverse_second = reverse_best.copy()
    reverse_index = np.full(n_src, -1, dtype=np.int32)
    for start in range(0, n_bundle, block):
        similarities = mx.array(bundle[start:start + block]) @ transpose
        all_indices = mx.argpartition(-similarities, n_top - 1, axis=1)[:, :n_top]
        top_scores = mx.take_along_axis(similarities, all_indices, axis=1)
        order = mx.argsort(-top_scores, axis=1)
        best_row = mx.argmax(similarities, axis=0)
        best = mx.max(similarities, axis=0)
        masked = mx.where(mx.arange(similarities.shape[0])[:, None] == best_row, -mx.inf, similarities)
        second = mx.max(masked, axis=0)
        results = (mx.take_along_axis(top_scores, order, axis=1),
                   mx.take_along_axis(all_indices, order, axis=1), best_row, best, second)
        mx.eval(*results)
        scores, indices, best_row, best, second = map(np.asarray, results)
        forward_scores[start:start + len(scores)] = scores
        forward_indices[start:start + len(scores)] = indices
        improved = best > reverse_best
        reverse_index[improved] = start + best_row[improved]
        reverse_second = np.maximum(np.maximum(reverse_second, second), np.minimum(reverse_best, best))
        reverse_best = np.maximum(reverse_best, best)

    row = np.arange(n_bundle)
    col = forward_indices[:, 0]
    unique_forward = (forward_scores[:, 0] - forward_scores[:, 1] > TIE_EPSILON
                      if n_top > 1 else np.ones(n_bundle, dtype=bool))
    unique_reverse = reverse_best[col] - reverse_second[col] > TIE_EPSILON
    accepted = unique_forward & unique_reverse & (reverse_index[col] == row)
    return forward_indices, forward_scores, row[accepted], col[accepted]


def run_subject(subject, stores, config, model, tokenizer):
    start = time.monotonic()
    folder = config.corpus / "subjects" / subject
    output = config.run / "predictions" / subject
    output.mkdir(parents=True, exist_ok=True)
    if (output / "run.json").is_file():
        print(subject, "already ranked", flush=True)
        return
    indices = {role: np.fromfile(folder / f"{role}.u32", dtype="<u4") for role in PREFIX}
    stats = {}
    for role, store in stores.items():
        last_report = time.monotonic() - 60
        begin = time.monotonic()

        def report(done, count, tokens):
            nonlocal last_report
            now = time.monotonic()
            if now - last_report >= 20:
                last_report = now
                ready = {key: int(x.done.sum()) for key, x in stores.items()}
                status = {"subject": subject, "role": role, "doneThisStage": done, "totalThisStage": count,
                          "tokens": tokens, "tokensPerSecond": tokens / (now - begin), "cachedVectors": ready}
                atomic_json(config.run / "progress.json", status)
                print(json.dumps(status), flush=True)

        stats[role] = encode_missing(store, indices[role], model, tokenizer, config.batch_tokens, report)
        stats[role]["seconds"] = time.monotonic() - begin
    rank_start = time.monotonic()
    fids, scores, bundle_ids, source_ids = exact_rank(
        stores["source"].vectors[indices["source"]], stores["bundle"].vectors[indices["bundle"]], config.search_block,
    )
    with (output / "ranking.tmp").open("wb") as handle:
        np.savez(handle, source_rows=fids, similarities=scores, accepted_bundle=bundle_ids, accepted_source=source_ids)
    (output / "ranking.tmp").replace(output / "ranking.npz")
    details = {"subject": subject, "status": "ranked", "accepted": len(bundle_ids), "embedding": stats,
               "searchSeconds": time.monotonic() - rank_start, "elapsedSeconds": time.monotonic() - start}
    atomic_json(output / "run.json", details)
    print(json.dumps(details), flush=True)


def main():
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--run", type=Path, required=True)
    args.add_argument("--model", type=Path, required=True)
    args.add_argument("--batch-tokens", type=int, default=16384)
    args.add_argument("--search-block", type=int, default=256)
    args.add_argument("--subject", action="append")
    config = args.parse_args()
    config.corpus = config.run / "corpus"
    subjects = read(config.corpus / "subject-list.json")
    if config.subject and not set(config.subject) <= set(subjects):
        args.error("Unknown subject")
    if not mx.metal.is_available():
        raise RuntimeError("Metal access is required for this backend")
    metadata = {
        "model": MODEL, "revision": REVISION, "weightsSHA256": WEIGHT_HASH,
        "backend": "MLX Qwen2Model with original BF16 weights", "prefix": PREFIX,
        "maxLength": MAX_LENGTH, "dimensions": N_DIM, "search": "exact float32 cosine (MLX_ENABLE_TF32=0)",
        "tieEpsilon": TIE_EPSILON, "acceptance": "unique reciprocal top-1",
        "batchTokens": config.batch_tokens, "searchBlock": config.search_block,
    }
    lock = config.run / ".recover.lock"
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    os.close(fd)
    try:
        path = config.run / "protocol.json"
        if path.exists() and read(path) != metadata:
            raise ValueError("Existing vectors were created with a different protocol")
        atomic_json(path, metadata)
        stores = {role: Store(config.corpus, config.run, role) for role in PREFIX}
        model, tokenizer = encoder(config.model)
        for subject in subjects:
            if not config.subject or subject in config.subject:
                run_subject(subject, stores, config, model, tokenizer)
        if not config.subject:
            atomic_json(config.run / "progress.json", {"status": "complete", "subjects": len(subjects)})
    finally:
        lock.unlink()


if __name__ == "__main__":
    main()
