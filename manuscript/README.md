# Building the manuscript

From this directory, run the following with Tectonic installed.

```sh
mkdir -p build
tectonic --outdir build main.tex
```

Open `build/main.pdf`. The evaluation section controls which RQ sections appear in the PDF. The [experiment guide](../README.md) maps each question to the corresponding inputs, runs, scoring commands and figures.
