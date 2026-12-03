"""Score all accepted ReCall AST pairs against the held-out benchmark."""

import argparse
from collections import Counter, defaultdict
import csv
import gzip
from pathlib import Path
import sys

import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import baseline

QUALIFIED = baseline.DATASET / "qualified-dataset"
UNATTRIBUTED = "(unattributed bundle functions)"


def split(location):
    unit, span = location.rsplit("@", 1)
    return unit, tuple(map(int, span.split("-")))


def endpoint(fn):
    return fn["unit"], tuple(fn["span"])


def rate(numerator, denominator):
    return numerator / denominator if denominator else None


def rates(counts):
    assessed = counts["assessedPairs"]
    correct = counts["recovered"]
    return {
        "recoveryRate": rate(correct, counts["groundTruthPairs"]),
        "assessedPrecision": rate(correct, assessed),
        "crossLibraryMisidentificationRate": rate(counts["crossLibraryPairs"], assessed),
        "crossLibraryShareOfErrors": rate(counts["crossLibraryPairs"], assessed - correct),
    }


def csv_report(path, rows):
    with path.open("w", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def score_subject(entry, output, corpus):
    subject = entry["subject"]
    folder = output / "subjects" / subject
    match = baseline.read(folder / "match.json")
    saved = corpus.parent / "predictions" / subject
    inventory = {}
    for kind in baseline.KINDS:
        file = saved / f"{kind}.json"
        expected = baseline.read(corpus / "subjects" / subject / f"{kind}.json")
        if baseline.sha(file.read_bytes()) != expected["sha256"]:
            raise ValueError(f"Function inventory changed for {subject}/{kind}")
        inventory[kind] = baseline.read(file)["functions"]
        if len(inventory[kind]) != expected["count"] or len(inventory[kind]) != match[kind]["functions"]:
            raise ValueError(f"Function count changed for {subject}/{kind}")

    receipt = baseline.read(baseline.ROOT / "evaluation" / subject / "receipt.json")
    oracle_file = QUALIFIED / entry["records"]
    if baseline.sha(oracle_file.read_bytes()) != receipt["oracleSHA256"]:
        raise ValueError(f"Ground truth changed for {subject}")
    oracle = {}
    for pair in baseline.read(oracle_file)["pairs"]:
        file, span = split(pair["source"])
        oracle[split(pair["bundled"])] = (pair["library"], file.rsplit("#", 1)[1], span)
    if len(oracle) != entry["oneToOnePairs"]:
        raise ValueError(f"Ground truth count changed for {subject}")

    manifest = baseline.ROOT / "standalone-v2/subjects" / subject / "input/source.json"
    source_units = {unit["id"]: unit["library"]["name"] for unit in baseline.read(manifest)["files"]}
    source_keys = [
        (source_units[fn["unit"]], receipt["files"][fn["unit"]]["originalSHA256"], tuple(fn["span"]))
        for fn in inventory["source"]
    ]
    source_key_set = set(source_keys)
    bundle_keys = [endpoint(fn) for fn in inventory["bundle"]]

    n_source, n_bundle = map(len, (source_keys, bundle_keys))
    with gzip.open(folder / "pairs.u32.gz", "rb") as file:
        pair_data = np.frombuffer(file.read(), dtype="<u4")
    offsets, sources = pair_data[:n_bundle + 1], pair_data[n_bundle + 1:]
    if (len(offsets) != n_bundle + 1 or offsets[0] or int(offsets[-1]) != len(sources)
            or len(sources) != match["acceptedPairs"] or (len(sources) and sources.max() >= n_source)
            or np.any(offsets[:-1] > offsets[1:]) or n_source * n_bundle != match["comparisons"]):
        raise ValueError(f"Invalid pair artifact for {subject}")
    bundle_degrees = np.diff(offsets)
    source_degrees = np.bincount(sources, minlength=n_source)
    counts = Counter({
        "groundTruthPairs": len(oracle),
        "sourceFunctions": n_source,
        "bundleFunctions": n_bundle,
        "possibleComparisons": match["comparisons"],
        "acceptedInventoryPairs": len(sources),
        "unsupportedSourceFunctions": match["source"]["unsupportedFunctions"],
        "unsupportedBundleFunctions": match["bundle"]["unsupportedFunctions"],
        "bundleFunctionsWithMatches": int(np.count_nonzero(bundle_degrees)),
        "bundleFunctionsWithMultipleMatches": int(np.count_nonzero(bundle_degrees > 1)),
        "sourceFunctionsWithMatches": int(np.count_nonzero(source_degrees)),
        "sourceFunctionsWithMultipleMatches": int(np.count_nonzero(source_degrees > 1)),
    })
    for row, target in enumerate(bundle_keys):
        expected = oracle.get(target)
        if expected is None:
            counts["unassessedInventoryPairs"] += int(bundle_degrees[row])
            continue
        counts["groundTruthWithBothEndpoints"] += int(expected in source_key_set)
        candidates = sources[offsets[row]:offsets[row + 1]]
        if np.any(candidates[:-1] >= candidates[1:]):
            raise ValueError(f"Repeated or unordered pairs for {subject}")
        distinct = {source_keys[index] for index in candidates}
        recovered = int(expected in distinct)
        cross_library = sum(candidate[0] != expected[0] for candidate in distinct)
        counts["recovered"] += recovered
        counts["assessedInventoryPairs"] += len(candidates)
        counts["assessedPairs"] += len(distinct)
        counts["crossLibraryPairs"] += cross_library
        counts["sameLibraryWrongFunctionPairs"] += len(distinct) - recovered - cross_library
    if counts["assessedInventoryPairs"] + counts["unassessedInventoryPairs"] != len(sources):
        raise ValueError(f"Pair totals did not reconcile for {subject}")
    for key in ("groundTruthWithBothEndpoints", "recovered", "assessedInventoryPairs", "assessedPairs",
                "unassessedInventoryPairs", "crossLibraryPairs", "sameLibraryWrongFunctionPairs"):
        counts.setdefault(key, 0)

    library_seconds = defaultdict(Counter)
    labels = {
        "source": [key[0] for key in source_keys],
        "bundle": [oracle[key][0] if key in oracle else UNATTRIBUTED for key in bundle_keys],
    }
    for kind, owners in labels.items():
        measured = np.fromfile(folder / f"{kind}-normalization-seconds.f64", dtype="<f8")
        raw_seconds = Counter()
        for library, seconds in zip(owners, measured, strict=True):
            raw_seconds[library] += seconds
        raw_total = sum(raw_seconds.values())
        for library, count in Counter(owners).items():
            library_seconds[library][kind + "_functions"] = count
            if raw_total:
                library_seconds[library][kind + "_normalization_seconds"] = (
                    match[kind]["seconds"] * raw_seconds[library] / raw_total
                )
            if kind == "bundle":
                library_seconds[library]["comparison_seconds"] = (
                    match["comparisonSeconds"] * count / n_bundle
                )
    columns = ("source_functions", "bundle_functions", "source_normalization_seconds",
               "bundle_normalization_seconds", "comparison_seconds")
    library_rows = [
        {"subject": subject, "library": library, **{key: values[key] for key in columns},
         "allocated_matching_seconds": sum(values[key] for key in columns[2:])}
        for library, values in sorted(library_seconds.items())
    ]
    timing = {
        "subject": subject,
        "source_normalization_seconds": match["source"]["seconds"],
        "bundle_normalization_seconds": match["bundle"]["seconds"],
        "comparison_seconds": match["comparisonSeconds"],
        "output_seconds": match["outputSeconds"],
        "wall_seconds": match["wallSeconds"],
    }
    return counts, timing, library_rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--partial", action="store_true")
    args = parser.parse_args()
    output = args.output
    protocol = baseline.read(output / "protocol.json")
    corpus = baseline.ROOT.parent / protocol["corpus"]
    index = {entry["subject"]: entry for entry in baseline.read(QUALIFIED / "index.json")["subjects"]}
    if set(protocol["cohort"]) != index.keys():
        raise ValueError("Run cohort differs from the benchmark")
    rows, repo_times, library_times = [], [], []
    totals = Counter()
    for subject in protocol["cohort"]:
        if args.partial and not (output / "subjects" / subject / "match.json").exists():
            continue
        counts, timing, libraries = score_subject(index[subject], output, corpus)
        totals.update(counts)
        rows.append({"subject": subject, **counts, **rates(counts)})
        repo_times.append(timing)
        library_times.extend(libraries)
    aggregate = {"completedSubjects": len(rows), **totals, **rates(totals)}
    if len(rows) == len(index):
        completion = baseline.read(output / "completion.json")
        aggregate.update(completion)
    suffix = "-partial" if args.partial else ""
    baseline.write(output / f"scores{suffix}.json", {"protocol": protocol, "aggregate": aggregate, "subjects": rows})
    if repo_times:
        csv_report(output / f"repo-timings{suffix}.csv", repo_times)
        csv_report(output / f"library-timings{suffix}.csv", library_times)
    print(aggregate)


if __name__ == "__main__":
    main()
