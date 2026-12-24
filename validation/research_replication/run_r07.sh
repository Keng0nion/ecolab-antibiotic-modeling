#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
OUT="${PWD}/evidence/r07"
WORKERS="${WORKERS:-8}"
PYTHON="${PYTHON:-python3}"
while (($#)); do
  case "$1" in
    --out) OUT="$2"; shift 2 ;;
    --workers) WORKERS="$2"; shift 2 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
done
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"

run_logged() {
  local name="$1" summary="$2" seed="$3" repeats="$4"
  shift 4
  local inputs=()
  while [[ "$1" != "--" ]]; do inputs+=("$1"); shift; done
  shift
  local log="$OUT/$name/run.log" config="$OUT/$name/config.json"
  mkdir -p "$OUT/$name"
  local started ended rc command
  started="$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
  command="$(printf '%q ' "$@")"
  if "$@" >"$log" 2>&1; then rc=0; else rc=$?; fi
  ended="$(date -u '+%Y-%m-%dT%H:%M:%SZ')"
  "$PYTHON" - "$config" "$OUT/$name/$summary" "$command" "$started" "$ended" "$rc" "$seed" "$repeats" "$WORKERS" "${inputs[@]}" <<'PY'
import hashlib, json, os, platform, sys
from datetime import datetime, timezone
from pathlib import Path
import numpy, scipy, pandas

config_path, summary_path, command, started, ended, rc, seed, repeats, workers, *inputs = sys.argv[1:]
hashes = {}
for item in inputs:
    p = Path(item)
    if p.is_file():
        hashes[str(p)] = hashlib.sha256(p.read_bytes()).hexdigest()
cfg = {
    "command": command.strip(), "seed": int(seed), "replicates": int(repeats),
    "workers": int(workers), "python": platform.python_version(),
    "numpy": numpy.__version__, "scipy": scipy.__version__, "pandas": pandas.__version__,
    "started": started, "ended": ended, "exit_code": int(rc), "input_sha256": hashes,
}
extra = os.environ.get("EXTRA_CONFIG_JSON", "")
if extra:
    cfg.update(json.loads(extra))
if Path(config_path).parent.name == "production-aligned":
    cfg["run_scope"] = "full"
Path(config_path).write_text(json.dumps(cfg, indent=2) + "\n")
summary = Path(summary_path)
if summary.is_file():
    payload = json.loads(summary.read_text())
    payload["config"] = cfg
    summary.write_text(json.dumps(payload, indent=2) + "\n")
PY
  if ((rc != 0)); then echo "$name failed with exit code $rc; see $log" >&2; return "$rc"; fi
}

cd "$ROOT"
if "$PYTHON" - "$OUT/production-aligned/config.json" <<'PY'
import json, sys
from pathlib import Path
try:
    cfg = json.loads(Path(sys.argv[1]).read_text())
except (OSError, ValueError):
    sys.exit(1)
sys.exit(0 if cfg.get("run_scope") == "full" and cfg.get("exit_code") == 0 else 1)
PY
then
  echo "production-aligned evidence already has a complete successful run record"
else
  run_logged production-aligned r06_summary.json 20261226 60 validation/research_replication/r06_validation.py validation/models/two_stage_regoes.py -- \
    "$PYTHON" validation/research_replication/r06_validation.py --replicates 60 --workers "$WORKERS" --out "$OUT/production-aligned"
fi
run_logged width r07_width.json 20261226 5 "$OUT/production-aligned/r06_trials.csv.gz" validation/research_replication/r07_evidence.py validation/models/two_stage_regoes.py -- \
  "$PYTHON" validation/research_replication/r07_evidence.py width --replicates 5 --workers "$WORKERS" --out "$OUT/width"
run_logged mechanism r07_mechanism.json 20261226 60 "$OUT/production-aligned/r06_trials.csv.gz" validation/research_replication/r07_evidence.py -- \
  "$PYTHON" validation/research_replication/r07_evidence.py mechanism --trials "$OUT/production-aligned/r06_trials.csv.gz" --out "$OUT/mechanism"
run_logged tobit-lod r07_tobit_lod.json 20261226 20 validation/research_replication/r07_tobit_lod.py validation/research_replication/r06_validation.py validation/models/two_stage_regoes.py -- \
  "$PYTHON" validation/research_replication/r07_tobit_lod.py --replicates 20 --workers "$WORKERS" --out "$OUT/tobit-lod"
EXTRA_CONFIG_JSON='{"simulation_seed": 20261226, "stress_seed": 20261229}' run_logged box-relaxation r07_box_relaxation.json 20261226 20 validation/research_replication/r07_box_relaxation.py validation/datasets/foerster-2016-timekill-v1/stage1-slopes-r.csv validation/datasets/foerster-2016-timekill-v1/drc-parameters-r.csv -- \
  "$PYTHON" validation/research_replication/r07_box_relaxation.py --stress-problems 240 --replicates 20 --workers "$WORKERS" --out "$OUT/box-relaxation"
run_logged wild-bootstrap r07_wild_bootstrap.json 20261226 10 validation/research_replication/r07_wild_bootstrap.py validation/models/two_stage_regoes.py -- \
  "$PYTHON" validation/research_replication/r07_wild_bootstrap.py --replicates 10 --B 19 --workers "$WORKERS" --out "$OUT/wild-bootstrap"
run_logged tobit-parity r07_tobit.json 0 0 validation/research_replication/r07_tobit.py validation/datasets/foerster-2016-timekill-v1/foerster-2016-timekill-v1.csv validation/datasets/foerster-2016-timekill-v1/stage1-slopes-r.csv -- \
  "$PYTHON" validation/research_replication/r07_tobit.py --out "$OUT/tobit-parity"
run_logged real-r06 r06_real_data.json 20261226 0 validation/research_replication/r06_real_data.py validation/datasets/foerster-2016-timekill-v1/stage1-slopes-r.csv validation/datasets/foerster-2016-timekill-v1/drc-parameters-r.csv -- \
  "$PYTHON" validation/research_replication/r06_real_data.py --r-slopes validation/datasets/foerster-2016-timekill-v1/stage1-slopes-r.csv --r-drc validation/datasets/foerster-2016-timekill-v1/drc-parameters-r.csv --out "$OUT/real-r06"
run_logged wild-hc2-diagnostic r07_wild_hc2_diagnostic.json 20261226 10 validation/research_replication/r07_wild_hc2_diagnostic.py validation/models/two_stage_regoes.py -- \
  "$PYTHON" validation/research_replication/r07_wild_hc2_diagnostic.py --out "$OUT/wild-hc2-diagnostic"
