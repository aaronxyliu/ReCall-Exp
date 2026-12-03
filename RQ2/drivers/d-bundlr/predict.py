"""Run the released D-Bundlr function classifier on the shared frozen corpus."""

import argparse
import json
from pathlib import Path
import pickle
import shutil
import sys
import time
import zipfile

import numpy as np
import torch
from transformers import RobertaConfig, RobertaTokenizer

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "upstream/codepredict"))
import settings
from model import Model
from predict import predict_candidates
from utils import BundleDataset, convert_examples_to_features, set_seed


class LabelUnpickler(pickle.Unpickler):
    def find_class(self, module, name):
        raise pickle.UnpicklingError(f"Unexpected class in official label map: {module}.{name}")


def checkpoint_members(archive):
    labels = [name for name in archive.namelist() if name.endswith("/labelMap.pkl")]
    weights = [name for name in archive.namelist() if name.endswith("/checkpoint-best-f1/model.bin")]
    if len(labels) != 1 or len(weights) != 1:
        raise ValueError("Expected exactly one label map and one best-F1 checkpoint")
    return labels[0], weights[0]


def read_labels(checkpoint):
    with zipfile.ZipFile(checkpoint) as archive:
        label_path, _ = checkpoint_members(archive)
        with archive.open(label_path) as stream:
            mapping = LabelUnpickler(stream).load()
    if set(mapping.values()) != set(range(len(mapping))):
        raise ValueError("Label IDs are not a contiguous classifier vocabulary")
    labels = [None] * len(mapping)
    for key, index in mapping.items():
        label = key.split("!!")
        if len(label) != 3:
            raise ValueError(f"Invalid original label {key!r}")
        labels[index] = label
    return labels


def load_model(checkpoint, pretrained, device, label_count):
    extracted = checkpoint.with_name("model.bin")
    with zipfile.ZipFile(checkpoint) as archive:
        _, weights = checkpoint_members(archive)
        if not extracted.exists():
            temporary = extracted.with_suffix(".partial")
            with archive.open(weights) as stream, temporary.open("wb") as destination:
                shutil.copyfileobj(stream, destination, length=1024 * 1024)
            temporary.replace(extracted)
        if extracted.stat().st_size != archive.getinfo(weights).file_size:
            raise ValueError("Extracted checkpoint has an unexpected size")
    state = torch.load(extracted, map_location="cpu", weights_only=True)
    config = RobertaConfig.from_pretrained(pretrained, local_files_only=True)
    config.num_labels = label_count
    tokenizer = RobertaTokenizer.from_pretrained(pretrained, local_files_only=True)
    model = Model(encoder=None, config=config, tokenizer=tokenizer)
    model.load_state_dict(state, strict=True)
    return model.to(device).eval(), tokenizer


def batch_predict(codes, model, tokenizer, device):
    features = [convert_examples_to_features({"code": code, "label": None}, tokenizer, {})
                for code in codes]
    active = max(sum(position != tokenizer.pad_token_id for position in row.position_idx)
                 for row in features)
    # Excluding padding is equivalent for the retained tokens. No retained
    # attention row can attend to padding in the upstream attention mask.
    ids = torch.tensor([row.input_ids[:active] for row in features], dtype=torch.long, device=device)
    positions = torch.tensor([row.position_idx[:active] for row in features], dtype=torch.long, device=device)
    masks = np.stack([BundleDataset.compute_attn_mask(row)[:active, :active] for row in features])
    with torch.inference_mode():
        probabilities = torch.sigmoid(model(ids, positions, torch.from_numpy(masks).to(device))).cpu().numpy()
    ranked = np.argsort(probabilities, axis=1)[:, -5:][:, ::-1]
    return ranked, np.take_along_axis(probabilities, ranked, axis=1)


def code_at(store, offsets, index):
    return store[offsets[index]:offsets[index + 1]].tobytes().decode("utf-8")


def write_json(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2) + "\n")
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--batch", type=int, default=12)
    parser.add_argument("--device", default="mps")
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--labels-only", action="store_true")
    args = parser.parse_args()
    checkpoint = HERE / "artifacts/saved_models.zip"
    args.output.mkdir(parents=True, exist_ok=True)
    labels = read_labels(checkpoint)
    write_json(args.output / "labels.json", labels)
    if args.labels_only:
        return
    # The original backend selection exposes CUDA and CPU. Use Apple Metal
    # for this runner while retaining the released FP32 model and features.
    torch.set_num_threads(4)
    device = torch.device(args.device)
    settings.device = device
    set_seed()
    load_start = time.monotonic()
    model, tokenizer = load_model(checkpoint, HERE / "artifacts/graphcodebert", device, len(labels))
    load_seconds = time.monotonic() - load_start
    print(f"Loaded {len(labels)} labels on {device} in {load_seconds:.2f}s", flush=True)
    if args.smoke:
        demo = "function makeNamespaceObject(exports) { if (typeof Symbol !== 'undefined' && Symbol.toStringTag) Object.defineProperty(exports, Symbol.toStringTag, {value: 'Module'}); Object.defineProperty(exports, '__esModule', {value: true}); }"
        samples = [demo, "function(e){return e+1}", "function(e){return this.foo(e)}"]
        original_labels = {i: "!!".join(label) for i, label in enumerate(labels)}
        ranked, similarities = batch_predict(samples, model, tokenizer, device)
        for row, code in enumerate(samples):
            original, scores = predict_candidates(model, tokenizer, code, original_labels, n=5)
            actual = [dict(zip(("packageName", "functionFile", "functionName"), labels[i])) for i in ranked[row]]
            if original[0] != actual[0] or not np.allclose(scores, similarities[row], atol=1e-5):
                raise ValueError(f"Batched predictor disagrees with upstream inference for {code}")
            print(actual[0], float(similarities[row, 0]), flush=True)
        return

    corpus = args.corpus
    store = np.memmap(corpus / "bundle.utf8", mode="r", dtype=np.uint8)
    offsets = np.fromfile(corpus / "bundle.u64", dtype="<u8")
    subjects = [s for s in json.loads((corpus / "subject-list.json").read_bytes()) if s.startswith("webpack/")]
    profile = {"subjects": subjects, "batchSize": args.batch, "device": args.device,
               "classifierLabels": len(labels), "torch": str(torch.__version__),
               "modelLoadSeconds": load_seconds}
    write_json(args.output / "inference-protocol.json", profile)
    cache = {}
    for subject in subjects:
        directory = args.output / "subjects" / subject
        directory.mkdir(parents=True, exist_ok=True)
        saved = directory / "predictions.npz"
        timing = directory / "inference.json"
        indices = np.fromfile(corpus / "subjects" / subject / "bundle.u32", dtype="<u4")
        if saved.exists() and timing.exists():
            with np.load(saved) as previous:
                for index, row, scores in zip(indices, previous["row"], previous["probabilities"], strict=True):
                    if row[0] >= 0:
                        cache[int(index)] = (row, scores)
            continue
        started = time.monotonic()
        source_labels = json.loads((directory / "source-labels.json").read_bytes())["labelsToRows"]
        if not any(len(set(rows)) == 1 for rows in source_labels.values()):
            np.savez_compressed(saved, row=np.full((len(indices), 5), -1, dtype=np.int32),
                                probabilities=np.full((len(indices), 5), np.nan, dtype=np.float32))
            write_json(timing, {"subject": subject, "seconds": time.monotonic() - started,
                                "queries": 0, "newDistinctTexts": 0, "failures": 0,
                                "noResolvableSourceLabel": len(indices)})
            print(subject, "has no resolvable source label", flush=True)
            continue
        pending = [int(index) for index in dict.fromkeys(indices) if int(index) not in cache]
        failures = set()
        print(subject, len(indices), len(pending), "new functions", flush=True)
        for first in range(0, len(pending), args.batch):
            batch = pending[first:first + args.batch]
            codes = [code_at(store, offsets, index) for index in batch]
            try:
                ranks, scores = batch_predict(codes, model, tokenizer, device)
                for index, row, values in zip(batch, ranks, scores, strict=True):
                    cache[index] = (row.astype(np.int32), values)
            except (IndexError, KeyError, RecursionError, UnicodeError):
                for index, code in zip(batch, codes, strict=True):
                    try:
                        ranks, scores = batch_predict([code], model, tokenizer, device)
                    except (IndexError, KeyError, RecursionError, UnicodeError):
                        failures.add(index)
                        continue
                    cache[index] = (ranks[0].astype(np.int32), scores[0])
            if first // args.batch % 100 == 0:
                print(subject, min(first + args.batch, len(pending)), "/", len(pending),
                      f"{time.monotonic() - started:.1f}s", flush=True)
        rank_rows = np.full((len(indices), 5), -1, dtype=np.int32)
        probability_rows = np.full((len(indices), 5), np.nan, dtype=np.float32)
        for row, index in enumerate(indices):
            if int(index) in cache:
                rank_rows[row], probability_rows[row] = cache[int(index)]
        temporary = saved.with_suffix(".tmp")
        with temporary.open("wb") as stream:
            np.savez_compressed(stream, row=rank_rows, probabilities=probability_rows)
        temporary.replace(saved)
        write_json(timing, {"subject": subject, "seconds": time.monotonic() - started,
                            "queries": len(indices), "newDistinctTexts": len(pending),
                            "failures": int(np.count_nonzero(rank_rows[:, 0] < 0))})
        print(subject, timing.read_text(), flush=True)


if __name__ == "__main__":
    main()
