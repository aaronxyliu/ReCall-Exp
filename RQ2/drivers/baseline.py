"""Prepare recovery-only inputs and score predictions outside the recovery session."""

import argparse
import hashlib
import json
import re
import runpy
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATASET = ROOT.parent / "ReCall Dataset"
EXPORTS = ROOT.parent / "ReCall Exp/results/rq1-real-latest-2026-11-10"
KINDS = ("source", "bundle")
# Recognize standalone trailers and trailers following the final semicolon
# emitted by minifiers. Preserve source text in map-generating libraries.
DIRECTIVE = re.compile(
    r"(?m)(?:^|(?<=;))[\t ]*(?://[\t ]*[@#][\t ]*sourceMappingURL[\t ]*="
    r"[\t ]*[^\s`'\x22]+[\t ]*(?=[\r\n\u2028\u2029]|\Z)"
    r"|/\*[\t ]*[@#][\t ]*sourceMappingURL[\t ]*=[^\r\n\u2028\u2029]*?"
    r"\*/[\t ]*(?=[\r\n\u2028\u2029]|\Z))"
)
RESIDUAL = re.compile(
    r"(?:\/\/|/\*)[\t ]*[@#][\t ]*sourceMappingURL[\t ]*=[\t ]*"
    r"[^\s`'\x22]+[\t ]*(?:\*/[\t ]*)?(?=[\r\n\u2028\u2029]|\Z)"
)
INLINE_PAYLOAD = re.compile(
    r"sourceMappingURL[\t ]*=[\t ]*data:[^\s,`'\x22]*,[^\s`'\x22]+", re.I
)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def utf16_length(code):
    return len(code.encode("utf-16-le")) // 2


def blank(comment):
    return "".join(
        char if char in "\r\n\u2028\u2029" else " " * utf16_length(char)
        for char in comment
    )


def sanitize(raw, path):
    code = raw.decode("utf-8")
    clean, count = DIRECTIVE.subn(lambda match: blank(match[0]), code)
    if RESIDUAL.search(clean) or INLINE_PAYLOAD.search(clean):
        raise ValueError(f"Unsupported source-map directive in {path}")
    return clean.encode("utf-8"), count


def prepare(entry, export, stage, receipt):
    subject = entry["subject"]
    if read(export / "source.json").get("referenceOrigin") != "independent-package-directory":
        raise ValueError(f"Independent package export required for {subject}")
    if stage.exists() or receipt.exists():
        raise FileExistsError(f"Choose a fresh staging destination for {subject}")
    input_dir = stage / "input"
    input_dir.mkdir(parents=True)
    (stage / "PROMPT.md").write_bytes((ROOT / "PROMPT.md").read_bytes())
    (stage / "out").mkdir()
    originals = {}
    for kind in KINDS:
        records = []
        files = read(export / f"{kind}.json")["files"]
        for item in files:
            path = Path(item["path"]).resolve()
            relative = path.relative_to(export.resolve())
            suffix = Path(path.name.partition("?")[0].partition("#")[0]).suffix.lower()
            if suffix == ".map" or (kind == "source" and suffix not in {
                ".js", ".mjs", ".cjs", ".jsx", ".ts", ".mts", ".cts", ".tsx"
            }):
                raise ValueError(f"Unexpected input extension for {path}")
            raw = path.read_bytes()
            original_hash = sha(raw)
            if kind == "bundle" and item["id"].rsplit("#", 1)[-1] != original_hash:
                raise ValueError(f"Captured hash mismatch for {path}")
            clean, count = sanitize(raw, path)
            target = input_dir / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(clean)
            record = {"id": item["id"], "path": relative.as_posix()}
            if kind == "source":
                record["library"] = item["library"]
                record["packageRoot"] = Path(item["packageRoot"]).resolve().relative_to(
                    export.resolve()
                ).as_posix()
            else:
                for field in ("environment", "runtimeGroup"):
                    if field in item:
                        record[field] = item[field]
            records.append(record)
            originals[item["id"]] = {
                "original": path.relative_to(ROOT.parent).as_posix(),
                "originalSHA256": original_hash,
                "stagedSHA256": sha(clean),
                "directivesRemoved": count,
            }
        write(input_dir / f"{kind}.json", {"subject": subject, "files": records})
    oracle = DATASET / "qualified-dataset" / entry["records"]
    receipt.parent.mkdir(parents=True, exist_ok=True)
    write(receipt, {"subject": subject, "oracleSHA256": sha(oracle.read_bytes()), "files": originals})


def score(entry, stage, receipt, out):
    record = read(receipt)
    oracle = DATASET / "qualified-dataset" / entry["records"]
    if sha(oracle.read_bytes()) != record["oracleSHA256"]:
        raise ValueError("Ground truth changed since staging")
    inventories = {}
    endpoint_ids = {}
    for kind in KINDS:
        units = []
        metadata = {}
        for item in read(stage / "input" / f"{kind}.json")["files"]:
            identity = record["files"][item["id"]]
            staged_bytes = (stage / "input" / item["path"]).read_bytes()
            if sha(staged_bytes) != identity["stagedSHA256"]:
                raise ValueError(f"Staged input changed for {item['id']}")
            raw = (ROOT.parent / identity["original"]).read_bytes()
            if sha(raw) != identity["originalSHA256"]:
                raise ValueError(f"Original changed for {item['id']}")
            code = raw.decode("utf-8")
            metadata[item["id"]] = (item, utf16_length(code))
            units.append({"id": item["id"], "code": code})
        functions = read(out / f"{kind}.json")["functions"]
        by_id = {}
        spans = set()
        for function in functions:
            item, length = metadata[function["unit"]]
            start, end = function["span"]
            location = (function["unit"], start, end)
            if (type(start) is not int or type(end) is not int or not 0 <= start < end <= length
                    or location in spans or function["id"] in by_id):
                raise ValueError(f"Invalid or repeated {kind} function {function!r}")
            spans.add(location)
            by_id[function["id"]] = location
            if kind == "source":
                function["library"] = item["library"]
            function.pop("codeSpan", None)
        endpoint_ids[kind] = by_id
        inventories[kind] = {"units": units, "functions": functions}
    recovery = read(out / "recovery.json")
    for kind in KINDS:
        ids = [pair[f"{kind}Id"] for pair in recovery["promotions"]]
        if not set(ids) <= endpoint_ids[kind].keys() or len(ids) != len(set(ids)):
            raise ValueError(f"Invalid or repeated accepted {kind} function")
    scorer = runpy.run_path(str(DATASET / "tools/score.py"))["score"]
    return scorer(entry, inventories["source"], inventories["bundle"], recovery)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    staging = commands.add_parser("prepare")
    staging.add_argument("--exports", type=Path, default=EXPORTS)
    staging.add_argument("--subject", action="append")
    scoring = commands.add_parser("score")
    scoring.add_argument("subject")
    scoring.add_argument("--out", type=Path, help="Returned prediction directory")
    args = parser.parse_args()

    entries = {
        entry["subject"]: entry
        for entry in read(DATASET / "qualified-dataset/index.json")["subjects"]
    }
    subjects = (args.subject or list(entries)) if args.command == "prepare" else [args.subject]
    for subject in subjects:
        if subject not in entries:
            parser.error(f"Unknown subject {subject}")
        stage = ROOT / "subjects" / subject
        receipt = ROOT / "evaluation" / subject / "receipt.json"
        if args.command == "score":
            print(json.dumps(score(entries[subject], stage, receipt, args.out or stage / "out"), indent=2))
            continue
        export = args.exports / subject / "input"
        if not (export / "source.json").is_file() and args.subject is None:
            print(f"Unavailable: {subject}")
            continue
        if stage.exists() or receipt.exists():
            if stage.is_dir() and receipt.is_file() and args.subject is None:
                print(f"Already staged: {subject}")
                continue
            parser.error(f"Choose a fresh staging destination for {subject}")
        stage.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=stage.parent) as staging_dir:
            draft = Path(staging_dir)
            prepare(entries[subject], export, draft / "stage", draft / "receipt.json")
            receipt.parent.mkdir(parents=True, exist_ok=True)
            (draft / "stage").rename(stage)
            (draft / "receipt.json").rename(receipt)
        print(f"Staged: {subject}")


if __name__ == "__main__":
    main()
