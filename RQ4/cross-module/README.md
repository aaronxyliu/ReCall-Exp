# Cross-module ablation for Table 7

See [results](results.md) for the protocol, comparison and sensitivity checks. In the CSV files use policy `cache` for the primary estimate and `proxy` for sensitivity only. The dataset named `qualified` is Original. Net loss equals lost correct matches minus newly recovered correct matches. Anchor coverage is correct POG matches divided by all annotated pairs. Relative change is the signed difference of FRG correct matches divided by Full FRG correct matches, pooling repositories before division.

Run from ReCall Exp with the original input archives and existing runtime and analysis dependencies. Use a fresh temporary directory with room for the extracted archives. Both commands below regenerate the reports in this directory.

```sh
set -e
t=$(mktemp -d)
d=RQ4/cross-module
p=RQ4/relation-groups
sh "$d/prepare.sh" "$t"
python3 "$p/run.py" "$t/orig" ../cross-module/replay 4 > "$t/orig/run.log"
python3 "$p/run.py" "$t" ../cross-module/replay 5 > "$t/run.log"
python3 "$d/report.py" "$t"
```

To check the aggregate from the locally archived per-subject scores, hashed pair sets and logs without extracting inputs or rerunning matching, use the following commands. Keep the existing reference CSVs under RQ3/sim-ablation/cross-module and RQ4/relation-groups for consistency checks.

```sh
set -e
t=$(mktemp -d)
d=RQ4/cross-module
unzip -q "$d/records.zip" -d "$t"
python3 "$d/report.py" "$t"
```
