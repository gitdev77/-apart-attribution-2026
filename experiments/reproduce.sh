#!/usr/bin/env bash
# Reproduce and verify the experiment pipeline; never modifies files under data/.
# Usage: bash experiments/reproduce.sh            (verify + tests + pilot rebuild check)
#        bash experiments/reproduce.sh --regen    (also regenerate pilot round 2 into scratch and diff; ~7 min, needs Ollama)
set -euo pipefail
cd "$(dirname "$0")/.."
echo "== 1. data integrity"; shasum -a 256 -c data/CHECKSUMS.sha256
echo "== 2. unit tests";     python3 -m unittest experiments/test_attribution.py
echo "== 3. rebuild pilot_r2 and main handoffs from frozen logs into a temp copy and compare"
TMP=$(mktemp -d); mkdir -p "$TMP/data/pilot_r2" "$TMP/data/main"
cp data/pilot_r2/sessions.jsonl "$TMP/data/pilot_r2/"
cp data/main/sessions.jsonl data/main/GATE_APPROVED "$TMP/data/main/"
python3 - "$TMP" <<'PY2'
import os, subprocess, sys, hashlib
tmp, ok = sys.argv[1], True
for split, d in (("pilot", "pilot_r2"), ("main", "main")):
    rel = os.path.relpath(os.path.join(tmp, "data", d), os.getcwd())
    subprocess.run([sys.executable, "experiments/build_handoff.py", "--split", split, "--data-dir", rel],
                   check=True, stdout=subprocess.DEVNULL)
    a = hashlib.sha256(open(os.path.join(tmp, "data", d, "handoff.csv"), "rb").read()).hexdigest()
    b = hashlib.sha256(open(os.path.join("data", d, "handoff.csv"), "rb").read()).hexdigest()
    print(f"{d} handoff rebuild identical:", a == b)
    ok &= a == b
sys.exit(0 if ok else 1)
PY2
if [[ "${1:-}" == "--regen" ]]; then
  echo "== 4. regenerate pilot round 2 (seed base 1100) and diff the logs"
  python3 experiments/simulate.py --split pilot --seed-base 1100 --out "$TMP/regen.jsonl"
  python3 - "$TMP/regen.jsonl" <<'PY'
import json, sys
strip = lambda s: {k: v for k, v in s.items() if k != "calls"}   # wall-clock latency legitimately differs
a = [strip(json.loads(l)) for l in open("data/pilot_r2/sessions.jsonl")][1:]
b = [strip(json.loads(l)) for l in open(sys.argv[1])][1:]
print("pilot_r2 regenerated sessions identical (excluding wall-clock):", a == b)
PY
fi
echo "== main split: frozen source log; scored once after GO (J1-R11), see data/main/HANDOFF.md"
