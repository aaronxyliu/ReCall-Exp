"""Preview the 7.5-page Evaluation in the current manuscript without changing main.tex."""
import os
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

os.chdir(Path(__file__).resolve().parent.parent)
paper = Path('main.tex').read_text()
section = r'\input{sections/evaluation}'
assert paper.count(section) == 1
output = Path('output/pdf')
output.mkdir(parents=True, exist_ok=True)
with TemporaryDirectory(dir='.') as directory:
    preview = Path(directory) / 'ReCall-7.5-revised.tex'
    preview.write_text(paper.replace(section, r'\input{evaluation-75/evaluation}'))
    subprocess.run(['tectonic', '--only-cached', '-Z', 'search-path=.', '--outdir', str(output), str(preview)], check=True)
