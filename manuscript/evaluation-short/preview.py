"""Build the alternate manuscript without editing the original paper files."""
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import subprocess

os.chdir(Path(__file__).resolve().parent.parent)
main = Path("main.tex").read_text()
intro = Path("sections/introduction.tex").read_text()

assert main.count(r"\input{sections/evaluation}") == 1
preview = main.replace(r"\input{sections/evaluation}", r"\input{evaluation-short/evaluation}")
preview = preview.replace(r"\input{sections/introduction}", intro)
output = Path("output/pdf")
output.mkdir(exist_ok=True, parents=True)
with TemporaryDirectory(dir=".") as temp:
    src = Path(temp)/"ReCall-short.tex"
    src.write_text(preview)
    subprocess.run(["tectonic","--only-cached","--outdir",str(output),"-Z","search-path=.",str(src)],check=True)
