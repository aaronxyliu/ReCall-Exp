"""Evaluate Jina rankings and pair assignments using the held-out dataset."""

import argparse
from collections import defaultdict
from pathlib import Path
import sys
import tempfile

import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import baseline

BASE = baseline.ROOT
RUN_INPUT = BASE / "standalone-v2"
INVENTORIES = BASE / "runs" / "standalone-v2-web-2026-11-17" / "subjects"
QUALIFIED = baseline.DATASET / "qualified-dataset"
KS = (1, 3, 10)


def split_location(location):
    file, span = location.rsplit("@", 1)
    return file, tuple(map(int, span.split("-")))


def key_maps(subject, kinds, receipt):
    source_manifest = baseline.read(RUN_INPUT / "subjects" / subject / "input/source.json")
    source_units = {
        unit["id"]: (unit["library"]["name"], receipt["files"][unit["id"]]["originalSHA256"])
        for unit in source_manifest["files"]
    }
    source_keys = defaultdict(list)
    for row, fn in enumerate(kinds["source"]):
        source_keys[(*source_units[fn["unit"]], tuple(fn["span"]))].append(row)
    target_keys = {
        (fn["unit"], tuple(fn["span"])): row for row, fn in enumerate(kinds["bundle"])
    }
    return source_keys, target_keys


def shortlist(entry, kinds, receipt, ranked, epsilon):
    source_keys, target_keys = key_maps(entry["subject"], kinds, receipt)
    candidates, scores = ranked["source_rows"], ranked["similarities"]
    hits = dict.fromkeys(KS, 0)
    reciprocal_sum = 0.0
    eligible = 0
    for pair in baseline.read(QUALIFIED / entry["records"])["pairs"]:
        target = target_keys.get(split_location(pair["bundled"]))
        file, span = split_location(pair["source"])
        origins = source_keys.get((pair["library"], file.rsplit("#", 1)[1], span))
        if target is None or not origins:
            continue
        eligible += 1
        correct = np.isin(candidates[target], origins)
        if not correct.any():
            continue
        best = scores[target, correct].max()
        # The worst position within the tie is used. Eleven saved candidates
        # allow ties that cross the reporting cutoff to be recognized.
        rank = 1 + int(np.sum(~correct & (scores[target] >= best - epsilon)))
        if len(scores[target]) > 10 and scores[target, 10] >= best - epsilon:
            rank = max(rank, 11)
        for k in KS:
            hits[k] += rank <= k
        if rank <= 10:
            reciprocal_sum += 1 / rank
    tied = int(np.sum(scores[:, 0] - scores[:, 1] <= epsilon)) if scores.shape[1] > 1 else 0
    return {
        "eligible": eligible, "hitCounts": {str(k): v for k, v in hits.items()},
        "mrrAt10Sum": reciprocal_sum, "queries": len(scores), "topScoreTies": tied,
    }


def score_subject(entry, run, changes, epsilon):
    subject = entry["subject"]
    output = run / "predictions" / subject
    ranking = output / "ranking.npz"
    folder = run / "corpus" / "subjects" / subject
    scorefile = output / "score.json"
    if scorefile.exists():
        return baseline.read(scorefile)
    receipt = baseline.read(BASE / "evaluation" / subject / "receipt.json")
    inputs = RUN_INPUT / "subjects" / subject
    kinds = {}
    for role in baseline.KINDS:
        file = INVENTORIES / subject / "out" / f"{role}.json"
        inventory = file.read_bytes()
        specification = baseline.read(folder / f"{role}.json")
        if baseline.sha(inventory) != specification["sha256"]:
            raise ValueError(f"Function inventory changed for {subject}/{role}")
        kinds[role] = baseline.read(file)["functions"]
        if len(kinds[role]) != specification["count"]:
            raise ValueError(f"Function count changed for {subject}/{role}")
        target = output / f"{role}.json"
        if not target.exists():
            target.write_bytes(inventory)
        elif target.read_bytes() != inventory:
            raise ValueError(f"Inventory output changed for {subject}/{role}")
        manifest = baseline.read(inputs / "input" / f"{role}.json")
        for unit in manifest["files"]:
            changed = changes.get(unit["path"])
            if changed:
                row = receipt["files"][unit["id"]]
                if row["stagedSHA256"] != changed["previousSHA256"]:
                    raise ValueError("v2 masking receipt does not match the original staged hash")
                row["stagedSHA256"] = changed["sha256"]

    with np.load(ranking) as ranked:
        promotions = [
            {"bundleId": kinds["bundle"][bid]["id"], "sourceId": kinds["source"][sid]["id"]}
            for bid, sid in zip(ranked["accepted_bundle"], ranked["accepted_source"], strict=True)
        ]
        retrieval = shortlist(entry, kinds, receipt, ranked, epsilon)
    baseline.write(output / "recovery.json", {"promotions": promotions})
    with tempfile.TemporaryDirectory() as temporary:
        receipt_path = Path(temporary) / "receipt.json"
        baseline.write(receipt_path, receipt)
        result = baseline.score(entry, inputs, receipt_path, output)
    if len(promotions) != result["predictedPairsWithinOracle"] + result["predictedTargetsOutsideOracle"]:
        raise ValueError(f"Prediction totals do not reconcile for {subject}")
    row = {**result, "predictions": len(promotions), "retrieval": retrieval, "timing": baseline.read(output / "run.json")}
    temporary = scorefile.with_suffix(".tmp")
    baseline.write(temporary, row)
    temporary.replace(scorefile)
    return row


def summarize(index, rows):
    correct = sum(row["correctTargets"] for row in rows)
    assessed = sum(row["predictedPairsWithinOracle"] for row in rows)
    eligible = sum(row["retrieval"]["eligible"] for row in rows)
    covered = sum(row["denominator"] for row in rows)
    total = sum(entry["oneToOnePairs"] for entry in index)
    hits = {str(k): sum(row["retrieval"]["hitCounts"][str(k)] for row in rows) for k in KS}
    return {
        "completedSubjects": len(rows), "totalSubjects": len(index),
        "correctPairs": correct, "scoredGroundTruthPairs": covered, "cohortGroundTruthPairs": total,
        "recoveryOnScoredSubjects": correct / covered if covered else None,
        "fullCohortRecovery": correct / total if len(index) == len(rows) else None,
        "assessedPredictions": assessed, "assessedPrecision": correct / assessed if assessed else None,
        "unassessedPredictions": sum(row["predictedTargetsOutsideOracle"] for row in rows),
        "eligibleGroundTruthPairs": eligible,
        "hitCounts": hits, "hitRates": {k: v / eligible if eligible else None for k, v in hits.items()},
        "mrrAt10": sum(row["retrieval"]["mrrAt10Sum"] for row in rows) / eligible if eligible else None,
        "topScoreTies": sum(row["retrieval"]["topScoreTies"] for row in rows),
        "queries": sum(row["retrieval"]["queries"] for row in rows),
        "embeddingSeconds": sum(stats["seconds"] for row in rows for stats in row["timing"]["embedding"].values()),
        "searchSeconds": sum(row["timing"]["searchSeconds"] for row in rows),
        "recoverySeconds": sum(row["timing"]["elapsedSeconds"] for row in rows),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("--allow-partial", action="store_true")
    parser.add_argument("--timings", action="store_true", help="Write timing tables for a partial checkpoint as well")
    args = parser.parse_args()
    index = baseline.read(QUALIFIED / "index.json")["subjects"]
    preflight = baseline.read(BASE / "evaluation/standalone-v2-inputs.json")
    changes = {row["subject"]: {f["path"]: f for f in row["changedFiles"]} for row in preflight["subjects"]}
    protocol = baseline.read(args.run / "protocol.json")
    rows = []
    for entry in index:
        directory = args.run / "predictions" / entry["subject"]
        if not (directory / "run.json").exists():
            if args.allow_partial:
                continue
            parser.error(f"Recovery checkpoint missing for {entry['subject']}")
        row = score_subject(entry, args.run, changes[entry["subject"]], protocol["tieEpsilon"])
        rows.append(row)
        print(entry["subject"], row["correctTargets"], "/", row["denominator"], flush=True)
    overall = summarize(index, rows)
    if len(rows) == len(index):
        first_log = args.run / "reduced-precision-startup" / "recovery.log"
        progress = args.run / "progress.json"
        if first_log.exists() and baseline.read(progress).get("status") == "complete":
            started = first_log.stat()
            overall["wallClockSecondsIncludingRestart"] = (
                progress.stat().st_mtime - getattr(started, "st_birthtime", started.st_ctime)
            )
    filename = "scores.json" if len(rows) == len(index) else "scores-partial.json"
    baseline.write(args.run / filename, {"protocol": protocol, "aggregate": overall, "subjects": rows})
    if len(rows) == len(index) or args.timings:
        from timings import write_timing_report

        write_timing_report(args.run, rows, index, protocol, RUN_INPUT, QUALIFIED, len(rows) == len(index))
    print(overall)


if __name__ == "__main__":
    main()
