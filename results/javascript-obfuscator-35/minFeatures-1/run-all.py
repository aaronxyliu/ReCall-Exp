import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

root = Path(__file__).resolve().parent
dataset = root.parents[3] / "ReCall Dataset/javascript-obfuscator-dataset"
subjects = json.loads((dataset / "index.json").read_bytes())["subjects"]

def run(subject):
    name = subject["subject"]
    folder = root / name
    folder.mkdir(parents=True, exist_ok=True)
    if (folder / "obfuscated.json").exists():
        return
    with (folder / "run.log").open("w") as log:
        subprocess.run(["node", "--max-old-space-size=16000", root.parent / "run.mjs", name,
                        "obfuscated", "1"], stdout=log, stderr=log, check=True)
    print(name, flush=True)

with ThreadPoolExecutor(max_workers=2) as pool:
    list(pool.map(run, subjects))
