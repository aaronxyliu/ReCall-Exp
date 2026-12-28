set -eu
t="$1/orig"
mkdir -p "$t"
d=RQ4/relation-groups
prev=RQ4/loo-replay
python3 "$d/original.py" "$t" > "$t/prep.log"
for mode in index replay; do
  if [ "$mode" = index ]; then log=index; else log=run; fi
  python3 "$d/run.py" "$t" "$mode" 3 > "$t/$log.log"
  if [ "$mode" = index ]; then python3 -W error "$prev/combine.py" "$t" > "$t/combine.log"; fi
done
tail -1 "$t/run.log"
