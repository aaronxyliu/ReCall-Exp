"""Measure overlap with D-Bundlr's released dataset after freezing the protocol."""

import argparse
from collections import Counter
from hashlib import md5, sha256
import json
from pathlib import Path
import sys
import tarfile

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import baseline


def published_data(archive):
    digest = md5(archive.read_bytes()).hexdigest()
    if digest != "b3bc8b9ecf5469c524aea82f68a54f40":
        raise ValueError("Training artifact checksum differs from the Zenodo record")
    versions, bodies = set(), set()
    records = missing_version = 0
    with tarfile.open(archive, "r|gz") as saved:
        for member in saved:
            if not member.isfile() or not member.name.endswith(".jsonl"):
                continue
            with saved.extractfile(member) as stream:
                for line in stream:
                    row = json.loads(line)
                    label = row["label"]
                    if label.get("packageVersion"):
                        versions.add((label["packageName"], label["packageVersion"]))
                    else:
                        missing_version += 1
                    bodies.add(sha256(row["code"].encode()).digest())
                    records += 1
    return versions, bodies, records, missing_version


def same_text(checker, corpus, role, subject):
    indices = np.fromfile(corpus / "subjects" / subject / f"{role}.u32", dtype="<u4")
    data, offsets = checker[role]
    return np.array([
        sha256(memoryview(data[offsets[i]:offsets[i + 1]])).digest() in checker["bodies"]
        for i in indices
    ], dtype=bool)


def inspect_subject(corpus, output, subject, entry, released, checker):
    staged = baseline.ROOT / "standalone-v2/subjects" / subject / "input"
    unit_metadata = {row["id"]: (row["library"]["name"], row["library"]["version"])
                     for row in baseline.read(staged / "source.json")["files"]}
    manifest_versions = set(unit_metadata.values())
    same_versions = manifest_versions & released
    inventory = corpus.parent / "predictions" / subject
    receipt = baseline.read(baseline.ROOT / "evaluation" / subject / "receipt.json")["files"]
    src_overlap = same_text(checker, corpus, "source", subject)
    bundle_overlap = same_text(checker, corpus, "bundle", subject)
    labels = baseline.read(output / "subjects" / subject / "source-labels.json")["labelsToRows"]
    unique_labels = {next(iter(rows)) for rows in map(set, labels.values()) if len(rows) == 1}
    source = {}
    for i, f in enumerate(baseline.read(inventory / "source.json")["functions"]):
        if i not in unique_labels:
            continue
        library, version = unit_metadata[f["unit"]]
        key = library, f'{receipt[f["unit"]]["originalSHA256"]}@{f["span"][0]}-{f["span"][1]}'
        source[key] = (library, version) in released, bool(src_overlap[i])
    targets = {f'{f["unit"]}@{f["span"][0]}-{f["span"][1]}': i
               for i, f in enumerate(baseline.read(inventory / "bundle.json")["functions"])}
    truth = baseline.read(baseline.DATASET / "qualified-dataset" / entry["records"])["pairs"]
    counts = Counter()
    for pair in truth:
        source_key = pair["library"], pair["source"].rsplit("#", 1)[1]
        target = targets.get(pair["bundled"])
        if source_key not in source or target is None:
            continue
        counts["eligiblePairs"] += 1
        version, source_body = source[source_key]
        counts["eligibleSameReleasedPackageVersion"] += version
        counts["eligibleSourceTextInReleasedData"] += source_body
        counts["eligibleBundleTextInReleasedData"] += int(bundle_overlap[target])
    return {"subject": subject, "sameReleasedPackageVersions": sorted(same_versions),
            "sourceTextRowsFound": int(src_overlap.sum()), "bundleTextRowsFound": int(bundle_overlap.sum()), **counts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    versions, bodies, records, missing_version = published_data(Path(__file__).parent / "artifacts/full-dataset.tgz")
    checker = {"bodies": bodies}
    for role in ("source", "bundle"):
        offsets = np.fromfile(args.corpus / f"{role}.u64", dtype="<u8")
        data = np.memmap(args.corpus / f"{role}.utf8", dtype=np.uint8, mode="r")
        checker[role] = data, offsets
    subjects = baseline.read(args.output / "inference-protocol.json")["subjects"]
    entries = {e["subject"]: e for e in baseline.read(baseline.DATASET / "qualified-dataset/index.json")["subjects"]}
    rows = [inspect_subject(args.corpus, args.output, subject, entries[subject], versions, checker)
            for subject in subjects]
    totals = Counter()
    for row in rows:
        totals.update({key: value for key, value in row.items() if isinstance(value, int)})
    result = {"records": records, "missingPackageVersion": missing_version, "distinctBodies": len(bodies),
              "aggregate": dict(totals), "subjects": rows}
    baseline.write(args.output / "released-data-overlap.json", result)
    print(json.dumps(result["aggregate"], indent=2))


if __name__ == "__main__":
    main()
