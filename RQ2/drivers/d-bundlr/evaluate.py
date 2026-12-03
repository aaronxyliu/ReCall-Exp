"""Resolve D-Bundlr labels against pinned sources and score exact origins."""

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import sys
import time

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import baseline

DATASET = baseline.DATASET / "qualified-dataset"
STAGED = baseline.ROOT / "standalone-v2/subjects"


def location(text):
    unit, span = text.rsplit("@", 1)
    return unit, tuple(map(int, span.split("-")))


def load_inventory(corpus, subject, role):
    file = corpus.parent / "predictions" / subject / f"{role}.json"
    expected = baseline.read(corpus / "subjects" / subject / f"{role}.json")
    if baseline.sha(file.read_bytes()) != expected["sha256"]:
        raise ValueError(f"Inventory hash mismatch for {subject}/{role}")
    inventory = baseline.read(file)["functions"]
    if len(inventory) != expected["count"]:
        raise ValueError(f"Inventory count mismatch for {subject}/{role}")
    return inventory


def resolve(subject, folder, corpus, labels):
    start = time.monotonic()
    inventory = {role: load_inventory(corpus, subject, role) for role in ("source", "bundle")}
    resolved = baseline.read(folder / "source-labels.json")
    if resolved["subject"] != subject:
        raise ValueError("Source index subject mismatch")
    choices = {int(label): set(rows) for label, rows in resolved["labelsToRows"].items()}
    if any(not 0 <= label < len(labels) or any(not 0 <= row < len(inventory["source"]) for row in rows)
           for label, rows in choices.items()):
        raise ValueError(f"Invalid source index for {subject}")
    only = {label: next(iter(rows)) for label, rows in choices.items() if len(rows) == 1}
    with np.load(folder / "predictions.npz") as ranked:
        top, confidence = ranked["row"][:, 0], ranked["probabilities"][:, 0]
    if len(top) != len(inventory["bundle"]):
        raise ValueError(f"Bundle prediction count mismatch for {subject}")
    candidates = defaultdict(list)
    status = Counter()
    skip = baseline.read(folder / "inference.json").get("noResolvableSourceLabel", 0)
    for target, (label, score) in enumerate(zip(top, confidence, strict=True)):
        if label < 0:
            status["noResolvableSourceLabel" if skip else "inferenceFailure"] += 1
        elif label in only:
            candidates[only[label]].append((float(score), target))
        elif label in choices:
            status["ambiguousSourceLabel"] += 1
        else:
            status["unresolvedSourceLabel"] += 1
    promotions = []
    for source, matches in candidates.items():
        matches.sort(reverse=True)
        if len(matches) > 1 and matches[0][0] == matches[1][0]:
            status["sourceConflicts"] += len(matches)
            continue
        status["sourceConflicts"] += len(matches) - 1
        best_score, target = matches[0]
        promotions.append({"bundleId": inventory["bundle"][target]["id"],
                           "sourceId": inventory["source"][source]["id"], "score": best_score})
    promotions.sort(key=lambda row: row["bundleId"])
    if len(promotions) + sum(status.values()) != len(top):
        raise ValueError(f"Candidate resolution totals do not reconcile for {subject}")
    baseline.write(folder / "recovery.json", {"promotions": promotions})
    stats = {"subject": subject, "resolvedTop1": sum(map(len, candidates.values())),
             "acceptedPairs": len(promotions), **status, "resolutionSeconds": time.monotonic() - start}
    baseline.write(folder / "resolution.json", stats)
    return inventory, resolved, only, promotions, stats


def score(entry, inventory, source_labels, only, promotions, ranked):
    subject = entry["subject"]
    manifest = STAGED / subject / "input/source.json"
    libraries = {u["id"]: u["library"]["name"] for u in baseline.read(manifest)["files"]}
    receipt = baseline.read(baseline.ROOT / "evaluation" / subject / "receipt.json")
    source = [
        (libraries[f["unit"]], receipt["files"][f["unit"]]["originalSHA256"], tuple(f["span"]))
        for f in inventory["source"]
    ]
    bundle = [(f["unit"], tuple(f["span"])) for f in inventory["bundle"]]
    source_ids = {f["id"]: index for index, f in enumerate(inventory["source"])}
    bundle_ids = {f["id"]: index for index, f in enumerate(inventory["bundle"])}
    source_keys = set(source)
    bundle_rows = {key: index for index, key in enumerate(bundle)}
    labels_by_key = defaultdict(set)
    for label, index in only.items():
        labels_by_key[source[index]].add(label)
    oracle_file = DATASET / entry["records"]
    if baseline.sha(oracle_file.read_bytes()) != receipt["oracleSHA256"]:
        raise ValueError(f"Ground truth hash mismatch for {subject}")
    oracle = {}
    eligible = set()
    counts = Counter()
    for pair in baseline.read(oracle_file)["pairs"]:
        target = location(pair["bundled"])
        file, span = location(pair["source"])
        expected = (pair["library"], file.rsplit("#", 1)[-1], span)
        oracle[target] = expected
        counts["groundTruth"] += 1
        supported_package = pair["library"] in source_labels["supportedPackages"]
        endpoints_present = expected in source_keys and target in bundle_rows
        counts["groundTruthWithBothEndpoints"] += int(endpoints_present)
        if supported_package:
            counts["supportedPackagePairs"] += 1
            counts["supportedPackageWithBothEndpoints"] += int(endpoints_present)
        if expected in labels_by_key:
            counts["resolvableSourcePairs"] += 1
        if expected in labels_by_key and target in bundle_rows:
            eligible.add(target)
            row = ranked[bundle_rows[target]]
            correct = labels_by_key[expected]
            counts["labelHitAt1"] += int(row[0] in correct)
            counts["labelHitAt5"] += int(any(label in correct for label in row))
    counts["eligibleGroundTruth"] = len(eligible)
    if len(oracle) != counts["groundTruth"] or len(oracle) != entry["oneToOnePairs"]:
        raise ValueError(f"Unexpected oracle pair count for {subject}")
    for pair in promotions:
        target = bundle[bundle_ids[pair["bundleId"]]]
        actual = source[source_ids[pair["sourceId"]]]
        expected = oracle.get(target)
        if expected is None:
            counts["unassessed"] += 1
            continue
        counts["assessed"] += 1
        counts["correct"] += int(actual == expected)
        counts["crossLibrary"] += int(actual[0] != expected[0])
        if target in eligible:
            counts["assessedEligible"] += 1
            counts["correctEligible"] += int(actual == expected)
            counts["crossLibraryEligible"] += int(actual[0] != expected[0])
    counts.setdefault("assessed", 0)
    counts.setdefault("correct", 0)
    counts.setdefault("crossLibrary", 0)
    counts.setdefault("unassessed", 0)
    if counts["correct"] != counts["correctEligible"] or counts["assessed"] + counts["unassessed"] != len(promotions):
        raise ValueError(f"Prediction totals do not reconcile for {subject}")
    return counts, [oracle[key][0] if key in oracle else "(unattributed bundle functions)" for key in bundle]


def ratio(a, b):
    return a / b if b else None


def rates(counts):
    return {
        "webpackRecovery": ratio(counts["correct"], counts["groundTruth"]),
        "webpackPrecision": ratio(counts["correct"], counts["assessed"]),
        "webpackCLMR": ratio(counts["crossLibrary"], counts["assessed"]),
        "eligibleRecovery": ratio(counts["correctEligible"], counts["eligibleGroundTruth"]),
        "eligiblePrecision": ratio(counts["correctEligible"], counts["assessedEligible"]),
        "eligibleCLMR": ratio(counts["crossLibraryEligible"], counts["assessedEligible"]),
        "eligibleLabelHitAt1": ratio(counts["labelHitAt1"], counts["eligibleGroundTruth"]),
        "eligibleLabelHitAt5": ratio(counts["labelHitAt5"], counts["eligibleGroundTruth"]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--partial", action="store_true")
    args = parser.parse_args()
    entries = baseline.read(DATASET / "index.json")["subjects"]
    subjects = {e["subject"]: e for e in entries if e["subject"].startswith("webpack/")}
    protocol = baseline.read(args.output / "inference-protocol.json")
    if set(protocol["subjects"]) != subjects.keys():
        raise ValueError("Inference cohort differs from the Webpack cohort")
    labels = baseline.read(args.output / "labels.json")
    mapped = []
    for subject in protocol["subjects"]:
        folder = args.output / "subjects" / subject
        if args.partial and not (folder / "inference.json").exists():
            continue
        mapped.append((subject, *resolve(subject, folder, args.corpus, labels)))
    if not mapped:
        raise ValueError("No completed subjects to score")
    totals = Counter()
    rows, times, library_times = [], [], []
    seen = set()
    for subject, inventory, source_labels, only, promotions, stats in mapped:
        folder = args.output / "subjects" / subject
        with np.load(folder / "predictions.npz") as ranked:
            labels_by_target = ranked["row"]
            counts, owners = score(subjects[subject], inventory, source_labels, only, promotions, labels_by_target)
        totals.update(counts)
        inference = baseline.read(folder / "inference.json")
        queried = Counter()
        if inference["queries"]:
            texts = np.fromfile(args.corpus / "subjects" / subject / "bundle.u32", dtype="<u4")
            new_texts = {}
            for text, owner, result in zip(texts, owners, labels_by_target, strict=True):
                if text in seen:
                    continue
                new_texts.setdefault(text, owner)
                if result[0] >= 0:
                    seen.add(text)
            queried.update(new_texts.values())
            if sum(queried.values()) != inference["newDistinctTexts"]:
                raise ValueError(f"Inference cache counts do not reconcile for {subject}")
        for library, functions in sorted(Counter(owners).items()):
            inferred = queried[library]
            query_time = inference["seconds"] * inferred / sum(queried.values()) if queried else 0.0
            library_times.append({"subject": subject, "library": library, "bundle_functions": functions,
                                  "new_distinct_queries": inferred, "allocated_query_seconds": query_time})
        timing = {"subject": subject, "query_seconds": inference["seconds"],
                  "source_index_seconds": source_labels["seconds"], "resolution_seconds": stats["resolutionSeconds"]}
        timing["processing_seconds"] = sum(value for field, value in timing.items() if field.endswith("_seconds"))
        times.append(timing)
        rows.append({"subject": subject, "counts": dict(counts), "rates": rates(counts), "timing": timing,
                     "resolution": stats, "inference": inference})
    total_seconds = sum(row["processing_seconds"] for row in times)
    model_seconds = protocol["modelLoadSeconds"]
    all_scores = {"completedSubjects": len(rows), **totals, **rates(totals),
                  "processingSeconds": total_seconds + model_seconds, "modelLoadSeconds": model_seconds}
    suffix = "-partial" if args.partial else ""
    for name, records in (("repo-timings", times), ("library-timings", library_times)):
        with (args.output / f"{name}{suffix}.csv").open("w", newline="") as output:
            writer = csv.DictWriter(output, fieldnames=list(records[0]))
            writer.writeheader()
            writer.writerows(records)
    baseline.write(args.output / f"scores{suffix}.json", {"aggregate": all_scores, "subjects": rows})
    print(json.dumps(all_scores, indent=2))


if __name__ == "__main__":
    main()
