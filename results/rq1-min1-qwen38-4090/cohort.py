"""Run from the experiment root on the 4090. Keep a compressed archive for each subject."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--workspace', type=Path, default=ROOT.parent)
parser.add_argument('--runtime', type=Path)
parser.add_argument('--node')
parser.add_argument('--out', type=Path, default=ROOT)
parser.add_argument('--subject', action='append')
args = parser.parse_args()
BASE = args.workspace.resolve()
runtime = args.runtime.resolve() if args.runtime else BASE/'ReCall'
spec=importlib.util.spec_from_file_location('reproduce', BASE/'ReCall Exp/RQ1/reproduce.py')
released=importlib.util.module_from_spec(spec)
spec.loader.exec_module(released)
node=args.node or BASE/'node-v24.15.0-linux-x64/bin/node'
subjects = released.MANIFEST['subjects']
if args.subject:
    unknown = set(args.subject) - {entry['subject'] for entry in subjects}
    if unknown:
        parser.error('Unknown subjects: ' + ', '.join(sorted(unknown)))
    subjects = [entry for entry in subjects if entry['subject'] in args.subject]
for subject in subjects:
    key=subject['subject']
    folder=args.out.resolve()/key
    folder.mkdir(exist_ok=True,parents=True)
    archive=folder/'evidence.tar.gz'
    if archive.exists():continue
    print(key,flush=True)
    attempt=folder/('attempt-'+str(time.time_ns()))
    attempt.mkdir()
    inputs=attempt/'input'
    package=released.ROOT/subject['archive']
    released.verify(package,subject['sha256'])
    released.extract(package,inputs)
    env=dict(os.environ,RQ1_EVENTS=str(attempt/'events.jsonl'))
    cmd=[node,'--max-old-space-size=32768','--import',ROOT/'observe.mjs',runtime/'bin/recall.mjs','run','--config',ROOT/'config.json','--source-manifest',inputs/'source.json','--bundle-manifest',inputs/'bundle.json','--out',attempt/'run']
    with (attempt/'worker.log').open('w') as log:subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True,env=env)
    assert json.loads((attempt/'run/status.json').read_text())['status']=='fixed-point'
    dataset=BASE/'ReCall Dataset'
    released.verify(dataset/'qualified-dataset'/subject['records'],subject['recordsSHA256'])
    with (attempt/'score.json').open('w') as out:
        subprocess.run([sys.executable,dataset/'tools/score.py',key,'--run',attempt/'run'],stdout=out,check=True)
    score=json.loads((attempt/'score.json').read_text())
    assert score['denominator']==subject['pairs']
    temp=folder/'evidence.partial.tar.gz'
    subprocess.run(['tar','czf',temp,'-C',attempt,'.'],check=True)
    subprocess.run(['gzip','-t',temp],check=True)
    temp.rename(archive)
    shutil.copyfile(attempt/'score.json',folder/'score.json')
    shutil.rmtree(attempt)
