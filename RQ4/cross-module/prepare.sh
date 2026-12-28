set -eu
t=$1
d=RQ4/relation-groups
prev=RQ4/loo-replay
mkdir -p "$t/orig"
for item in "$prev/prepare.py" "$d/original.py"; do
  sed "s/'anchors','recovery'/'anchors','recovery','sourceModules','bundleModules'/" "$item" > "$t/${item##*/}"
done
python3 "$t/prepare.py" "$t" > "$t/prep.log"
python3 "$t/original.py" "$t/orig" > "$t/orig/prep.log"
python3 "$prev/run.py" "$t" index 6 > "$t/index.log"
python3 "$d/run.py" "$t/orig" index 5 > "$t/orig/index.log"
python3 -W error "$prev/combine.py" "$t/orig" > "$t/orig/combine.log"
python3 -W error "$prev/combine.py" "$t" > "$t/combine.log"
