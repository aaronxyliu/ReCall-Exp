# Building the manuscript

From this directory, run the following with Tectonic installed.

```sh
mkdir -p build
tectonic --outdir build main.tex
```

Open `build/main.pdf`. The evaluation section controls which RQ sections appear in the PDF. The [experiment guide](../README.md) maps each question to the corresponding inputs, runs, scoring commands and figures.

## Revised Evaluation and Discussion

From the manuscript directory, run `python3 evaluation-75/preview.py` to build `output/pdf/ReCall-7.5-revised.pdf` with the shorter Evaluation. This uses the same Discussion as `main.tex` and requires a populated Tectonic cache. The main file keeps the full-length Evaluation.

The checks below use saved outputs and the sibling dataset and baseline checkouts. They need no new inference.

```sh
python3 ../RQ2/common_pairs.py
python3 ../scripts/rq1/plot-minfeatures-sweep.py
node evaluation-short/check-threshold.mjs
```

- RQ2 uses [per-repository counts](../RQ2/common-pairs.csv) for the 46,767 pairs with both definitions available across input settings. Rescoring retains the original candidate pools.
- RQ3 uses [archived replay data](../results/rq1-minfeatures-1-10/README.md) for the sweep, including source precision and calibrated runtime estimates. The Node script independently checks overall precision for the separate threshold-10 model run using predictions with at least one labeled endpoint.
- Discussion uses [pooled edge counts](../RQ3/relations/boundaries/preservation-pooled.csv). Edge preservation divides preserved edges by eligible edges. Endpoint coverage divides the number of distinct functions incident to preserved edges by 58,128.
