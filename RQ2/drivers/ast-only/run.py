"""Run the AST-only baseline on the saved map-free function corpus."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
WORKER = Path(__file__).with_name("match.mjs")


def read(path):
    return json.loads(path.read_bytes())


def write(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("corpus", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    corpus = args.corpus.resolve()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    protocol_file = output / "protocol.json"
    protocol = {
        "corpus": str(corpus.relative_to(ROOT)),
        "node": subprocess.check_output(["node", "--version"], text=True).strip(),
        "recallCommit": subprocess.check_output(
            ["git", "-C", str(ROOT / "ReCall"), "rev-parse", "HEAD"], text=True
        ).strip(),
        "acceptance": "Every within-repository pair with equal non-null ReCall AST signatures.",
        "candidatePolicy": "Exhaustive Cartesian product of inventoried source and bundle rows.",
        "normalizationReuse": "Same text within a repository only.",
        "cohort": read(corpus / "subject-list.json"),
    }
    if protocol_file.exists():
        if read(protocol_file) != protocol:
            raise ValueError("Existing output has a different protocol")
    else:
        write(protocol_file, protocol)
    completion = output / "completion.json"
    if completion.exists() and all(
        (output / "subjects" / subject / "match.json").is_file()
        for subject in protocol["cohort"]
    ):
        print("All repositories already matched.")
        return
    started = time.monotonic()
    for subject in protocol["cohort"]:
        saved = output / "subjects" / subject
        if (saved / "match.json").exists():
            continue
        if saved.exists():
            raise ValueError(f"Unexpected directory {saved}")
        saved.parent.mkdir(parents=True, exist_ok=True)
        print(subject, "started", flush=True)
        work = Path(tempfile.mkdtemp(prefix=f".{saved.name}-", dir=saved.parent))
        try:
            subject_start = time.monotonic()
            subprocess.run(
                ["node", "--disable-warning=ExperimentalWarning", "--max-old-space-size=8192",
                 str(WORKER), str(corpus), subject, str(work)],
                check=True,
            )
            elapsed = time.monotonic() - subject_start
            stats = read(work / "match.json")
            stats["wallSeconds"] = elapsed
            write(work / "match.json", stats)
            work.rename(saved)
        finally:
            if work.exists():
                shutil.rmtree(work)
        print(subject, stats["acceptedPairs"], f"{elapsed:.3f}s", flush=True)
    write(completion, {
        "subjects": len(protocol["cohort"]),
        "invocationWallSeconds": time.monotonic() - started,
        "workerWallSeconds": sum(
            read(output / "subjects" / subject / "match.json")["wallSeconds"]
            for subject in protocol["cohort"]
        ),
    })


if __name__ == "__main__":
    main()
