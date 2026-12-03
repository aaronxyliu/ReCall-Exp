"""Explain exact-origin retrieval and acceptance losses from saved Jina rankings."""

import argparse
from collections import Counter
import math
from pathlib import Path

import numpy as np

from evaluate import BASE, QUALIFIED, baseline, key_maps, split_location


def text_bytes(store, index):
    data, offsets = store
    return data[offsets[index]:offsets[index + 1]].tobytes()


def audit_subject(entry, run, stores, epsilon):
    subject = entry["subject"]
    saved = run / "predictions" / subject
    corpus = run / "corpus" / "subjects" / subject
    kinds = {}
    text_ids = {role: np.fromfile(corpus / f"{role}.u32", dtype="<u4") for role in stores}
    for role in stores:
        inventory = saved / f"{role}.json"
        if baseline.sha(inventory.read_bytes()) != baseline.read(corpus / f"{role}.json")["sha256"]:
            raise ValueError(f"Function inventory changed for {subject}/{role}")
        kinds[role] = baseline.read(inventory)["functions"]
        if len(text_ids[role]) != len(kinds[role]):
            raise ValueError(f"Text index does not match the {role} inventory for {subject}")
    multiplicity = {role: np.bincount(ids) for role, ids in text_ids.items()}
    receipt = baseline.read(BASE / "evaluation" / subject / "receipt.json")
    oracle = QUALIFIED / entry["records"]
    if baseline.sha(oracle.read_bytes()) != receipt["oracleSHA256"]:
        raise ValueError(f"Ground truth changed for {subject}")
    source_keys, target_keys = key_maps(subject, kinds, receipt)
    counts = Counter()
    text_groups = {"identical": Counter(), "different": Counter()}
    ndcg_sum = 0.0
    with np.load(saved / "ranking.npz") as ranking:
        candidate_rows, scores = ranking["source_rows"], ranking["similarities"]
        accepted = dict(zip(ranking["accepted_bundle"], ranking["accepted_source"], strict=True))
    for pair in baseline.read(oracle)["pairs"]:
        target = target_keys.get(split_location(pair["bundled"]))
        file, span = split_location(pair["source"])
        origins = source_keys.get((pair["library"], file.rsplit("#", 1)[1], span))
        counts["ground_truth"] += 1
        if target is None or not origins:
            continue
        counts["both_endpoints_available"] += 1
        source_texts = text_ids["source"][origins]
        bundle_text = text_ids["bundle"][target]
        source_tied = np.all(multiplicity["source"][source_texts] > 1)
        bundle_tied = multiplicity["bundle"][bundle_text] > 1
        counts["identical_source_candidates"] += int(source_tied)
        counts["identical_bundled_queries"] += int(bundle_tied)
        counts["either_identical_text_collision"] += int(source_tied or bundle_tied)

        raw_bundle = text_bytes(stores["bundle"], bundle_text)
        identical = any(text_bytes(stores["source"], text) == raw_bundle for text in source_texts)
        group = text_groups["identical" if identical else "different"]
        group["available"] += 1
        correct = np.isin(candidate_rows[target], origins)
        rank = len(candidate_rows[target]) + 1
        if correct.any():
            best = scores[target, correct].max()
            rank = 1 + int(np.sum(~correct & (scores[target] >= best - epsilon)))
            if scores.shape[1] > 10 and scores[target, 10] >= best - epsilon:
                rank = max(rank, 11)
        hit = int(correct.any() and rank <= 10)
        hit1 = int(correct.any() and rank == 1)
        recovered = int(accepted.get(target) in origins)
        counts["hit_at_10"] += hit
        counts["hit_at_1"] += hit1
        counts["recovered"] += recovered
        if hit:
            ndcg_sum += 1 / math.log2(rank + 1)
        if recovered and (not hit1 or source_tied or bundle_tied):
            raise ValueError(f"Recovery conflicts with ranking or text multiplicity for {subject}")
        group["hit_at_10"] += hit
        group["hit_at_1"] += hit1
        group["recovered"] += recovered
    saved_score = baseline.read(saved / "score.json")
    retrieval = saved_score["retrieval"]
    expected = (
        saved_score["denominator"], retrieval["eligible"], retrieval["hitCounts"]["10"],
        retrieval["hitCounts"]["1"], saved_score["correctTargets"],
    )
    observed = tuple(counts[key] for key in (
        "ground_truth", "both_endpoints_available", "hit_at_10", "hit_at_1", "recovered"
    ))
    if observed != expected:
        raise ValueError(f"Diagnostic totals disagree with the saved score for {subject}")
    return counts, text_groups, ndcg_sum


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    epsilon = baseline.read(args.run / "protocol.json")["tieEpsilon"]
    corpus = args.run / "corpus"
    stores = {}
    for role in ("source", "bundle"):
        offsets = np.fromfile(corpus / f"{role}.u64", dtype="<u8")
        data = np.memmap(corpus / f"{role}.utf8", dtype=np.uint8, mode="r")
        stores[role] = data, offsets
    totals = Counter()
    text_totals = {"identical": Counter(), "different": Counter()}
    ndcg_sum = 0.0
    for entry in baseline.read(QUALIFIED / "index.json")["subjects"]:
        counts, groups, ndcg = audit_subject(entry, args.run, stores, epsilon)
        totals.update(counts)
        for name, counts in groups.items():
            text_totals[name].update(counts)
        ndcg_sum += ndcg
    print(dict(totals))
    print({name: dict(counts) for name, counts in text_totals.items()})
    print("Tie-adjusted exact-origin nDCG@10:", ndcg_sum / totals["both_endpoints_available"])


if __name__ == "__main__":
    main()
