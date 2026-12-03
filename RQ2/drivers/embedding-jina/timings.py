"""Record measured repository times and allocate shared time to libraries."""

import csv
from collections import Counter, defaultdict
import json
import mmap
from pathlib import Path

import numpy as np


UNATTRIBUTED = "(unattributed bundle functions)"


def read(path):
    return json.loads(path.read_bytes())


def write_csv(path, rows):
    if not rows:
        return
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(path)


def prior_times(run):
    log = run / "reduced-precision-startup" / "recovery.log"
    if not log.is_file():
        return {}
    rows = {}
    for line in log.read_text().splitlines():
        if line.startswith("{"):
            row = json.loads(line)
            if row.get("status") == "ranked":
                rows[row["subject"]] = row
    return rows


class TokenWeights:
    def __init__(self, run, role, protocol):
        corpus = run / "corpus"
        self.offsets = np.fromfile(corpus / f"{role}.u64", dtype="<u8")
        with (corpus / f"{role}.utf8").open("rb") as file:
            self.code = mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ)
        self.prefix = protocol["prefix"][role]
        self.limit = protocol["maxLength"]
        self.seen = np.zeros(len(self.offsets) - 1, dtype=bool)

    def attribute(self, vectors, libraries, tokenizer):
        owners = defaultdict(set)
        for vector, library in zip(vectors, libraries, strict=True):
            if not self.seen[vector]:
                owners[int(vector)].add(library)
        indices = list(owners)
        counts = Counter()
        for first in range(0, len(indices), 4096):
            ids = indices[first:first + 4096]
            texts = [
                self.prefix + self.code[int(self.offsets[i]):int(self.offsets[i + 1])].decode("utf-8")
                for i in ids
            ]
            lengths = tokenizer(
                texts, truncation=True, max_length=self.limit, return_length=True,
                return_attention_mask=False, verbose=False,
            )["length"]
            for i, length in zip(ids, lengths, strict=True):
                share = length / len(owners[i])
                for library in owners[i]:
                    counts[library] += share
            self.seen[ids] = True
        return counts


def proportion(seconds, weights, library, total):
    return seconds * weights.get(library, 0) / total if total else 0.0


def write_timing_report(run, scored, index, protocol, staged, qualified, complete):
    if not scored:
        return
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(Path(__file__).parent / ".model", local_files_only=True)
    vectors = {role: TokenWeights(run, role, protocol) for role in ("source", "bundle")}
    entries = {item["subject"]: item for item in index}
    archived = prior_times(run)
    repositories, libraries = [], []
    for row in scored:
        subject = row["subject"]
        old = archived.get(subject, {})
        measured = row["timing"]
        repo_seconds = {
            role: measured["embedding"][role]["seconds"] + old.get("embedding", {}).get(role, {}).get("seconds", 0)
            for role in vectors
        }
        search = measured["searchSeconds"]
        repositories.append({
            "subject": subject,
            "source_embedding_seconds": repo_seconds["source"],
            "bundle_embedding_seconds": repo_seconds["bundle"],
            "final_search_seconds": search,
            "measured_final_pipeline_seconds": measured["elapsedSeconds"] + sum(
                stats["seconds"] for stats in old.get("embedding", {}).values()
            ),
            "superseded_search_seconds": old.get("searchSeconds", 0),
        })
        scope = run / "corpus" / "subjects" / subject
        output = run / "predictions" / subject
        manifest = read(staged / "subjects" / subject / "input/source.json")
        source_units = {unit["id"]: unit["library"]["name"] for unit in manifest["files"]}
        bundle_units = {
            pair["bundled"]: pair["library"]
            for pair in read(qualified / entries[subject]["records"])["pairs"]
        }
        labels = {
            "source": [source_units[item["unit"]] for item in read(output / "source.json")["functions"]],
            "bundle": [
                bundle_units.get(f'{item["unit"]}@{item["span"][0]}-{item["span"][1]}', UNATTRIBUTED)
                for item in read(output / "bundle.json")["functions"]
            ],
        }
        weights = {
            role: store.attribute(np.fromfile(scope / f"{role}.u32", dtype="<u4"), labels[role], tokenizer)
            for role, store in vectors.items()
        }
        counts = {role: Counter(owners) for role, owners in labels.items()}
        totals = {role: sum(values.values()) for role, values in weights.items()}
        for library in sorted(set(source_units.values()) | set(counts["bundle"])):
            source_embedding = proportion(repo_seconds["source"], weights["source"], library, totals["source"])
            bundle_embedding = proportion(repo_seconds["bundle"], weights["bundle"], library, totals["bundle"])
            rank = proportion(search, counts["bundle"], library, len(labels["bundle"]))
            libraries.append({
                "subject": subject, "library": library,
                "source_functions": counts["source"][library], "bundle_functions": counts["bundle"][library],
                "source_tokens_allocated": weights["source"][library],
                "bundle_tokens_allocated": weights["bundle"][library],
                "source_embedding_seconds_allocated": source_embedding,
                "bundle_embedding_seconds_allocated": bundle_embedding,
                "search_seconds_allocated": rank,
                "total_seconds_allocated": source_embedding + bundle_embedding + rank,
            })
    suffix = "" if complete else "-partial"
    write_csv(run / f"repo-timings{suffix}.csv", repositories)
    write_csv(run / f"library-timings{suffix}.csv", libraries)
