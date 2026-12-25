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
import hashlib, json, os, platform, subprocess, sys
from importlib import metadata
from pathlib import Path
import numpy, scipy, pandas

config_path, summary_path, command, started, ended, rc, seed, repeats, workers, *inputs = sys.argv[1:]
hashes = {}
missing = []
for item in inputs:
    p = Path(item)
    if p.is_file():
        hashes[str(p)] = hashlib.sha256(p.read_bytes()).hexdigest()
    else:
        missing.append(str(p))

def _git(*args):
    try:
        return subprocess.check_output(["git", *args], text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        return None

try:
    pytest_version = metadata.version("pytest")
except metadata.PackageNotFoundError:
    pytest_version = None

launcher = Path("validation/research_replication/run_r07.sh")
launcher_sha256 = hashlib.sha256(launcher.read_bytes()).hexdigest() if launcher.is_file() else None
dirty = _git("status", "--porcelain")
cfg = {
    "command": command.strip(), "seed": int(seed), "replicates": int(repeats),
    "workers": int(workers), "python": platform.python_version(),
    "python_implementation": platform.python_implementation(),
    "numpy": numpy.__version__, "scipy": scipy.__version__, "pandas": pandas.__version__,
    "pytest": pytest_version,
    "platform": platform.platform(), "machine": platform.machine(),
    "git_commit": _git("rev-parse", "HEAD"),
    "git_dirty": None if dirty is None else bool(dirty),
    "started": started, "ended": ended, "exit_code": int(rc), "input_sha256": hashes,
    "missing_inputs": missing, "launcher_sha256": launcher_sha256,
}
extra = os.environ.get("EXTRA_CONFIG_JSON", "")
if extra:
    # Extra fields may add structured seeds, but must not overwrite the base
    # provenance recorded above.
    cfg = {**json.loads(extra), **cfg}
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
MODEL_INPUTS=(
  validation/models/two_stage_regoes.py
  validation/models/profile.py
  validation/models/observation.py
  validation/models/regoes_logistic.py
  validation/models/registry.py
)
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
  run_logged production-aligned r06_summary.json 20261226 60 validation/research_replication/r06_validation.py "${MODEL_INPUTS[@]}" -- \
    "$PYTHON" validation/research_replication/r06_validation.py --replicates 60 --workers "$WORKERS" --out "$OUT/production-aligned"
fi
run_logged width r07_width.json 20261226 5 "$OUT/production-aligned/r06_trials.csv.gz" validation/research_replication/r07_evidence.py validation/research_replication/r06_validation.py "${MODEL_INPUTS[@]}" -- \
  "$PYTHON" validation/research_replication/r07_evidence.py width --replicates 5 --workers "$WORKERS" --out "$OUT/width"
EXTRA_CONFIG_JSON='{"refit_seed": 20261240}' run_logged mechanism r07_mechanism.json 20261226 60 "$OUT/production-aligned/r06_trials.csv.gz" validation/research_replication/r07_evidence.py validation/research_replication/r06_validation.py "${MODEL_INPUTS[@]}" -- \
  "$PYTHON" validation/research_replication/r07_evidence.py mechanism --trials "$OUT/production-aligned/r06_trials.csv.gz" --out "$OUT/mechanism"
run_logged tobit-lod r07_tobit_lod.json 20261226 20 validation/research_replication/r07_tobit_lod.py validation/research_replication/r06_validation.py "${MODEL_INPUTS[@]}" -- \
  "$PYTHON" validation/research_replication/r07_tobit_lod.py --replicates 20 --workers "$WORKERS" --out "$OUT/tobit-lod"
EXTRA_CONFIG_JSON='{"simulation_seed": 20261226, "stress_seed": 20261229, "stress_problems": 240}' run_logged box-relaxation r07_box_relaxation.json 20261226 20 validation/research_replication/r07_box_relaxation.py validation/research_replication/r06_validation.py validation/datasets/foerster-2016-timekill-v1/stage1-slopes-r.csv validation/datasets/foerster-2016-timekill-v1/drc-parameters-r.csv "${MODEL_INPUTS[@]}" -- \
  "$PYTHON" validation/research_replication/r07_box_relaxation.py --stress-problems 240 --replicates 20 --workers "$WORKERS" --out "$OUT/box-relaxation"
EXTRA_CONFIG_JSON='{"boot_seed": 20261231, "B": 19}' run_logged wild-bootstrap r07_wild_bootstrap.json 20261226 10 validation/research_replication/r07_wild_bootstrap.py validation/research_replication/r06_validation.py "${MODEL_INPUTS[@]}" -- \
  "$PYTHON" validation/research_replication/r07_wild_bootstrap.py --replicates 10 --B 19 --workers "$WORKERS" --out "$OUT/wild-bootstrap"
run_logged tobit-parity r07_tobit.json 0 0 validation/research_replication/r07_tobit.py validation/research_replication/r06_real_data.py validation/datasets/foerster-2016-timekill-v1/foerster-2016-timekill-v1.csv validation/datasets/foerster-2016-timekill-v1/stage1-slopes-r.csv "${MODEL_INPUTS[@]}" -- \
  "$PYTHON" validation/research_replication/r07_tobit.py --out "$OUT/tobit-parity"
run_logged real-r06 r06_real_data.json 20261226 0 validation/research_replication/r06_real_data.py validation/datasets/foerster-2016-timekill-v1/foerster-2016-timekill-v1.csv validation/datasets/foerster-2016-timekill-v1/stage1-slopes-r.csv validation/datasets/foerster-2016-timekill-v1/drc-parameters-r.csv "${MODEL_INPUTS[@]}" -- \
  "$PYTHON" validation/research_replication/r06_real_data.py --r-slopes validation/datasets/foerster-2016-timekill-v1/stage1-slopes-r.csv --r-drc validation/datasets/foerster-2016-timekill-v1/drc-parameters-r.csv --out "$OUT/real-r06"
EXTRA_CONFIG_JSON='{"boot_seed": 20261231, "B": 99}' run_logged wild-hc2-diagnostic r07_wild_hc2_diagnostic.json 20261226 10 validation/research_replication/r07_wild_hc2_diagnostic.py validation/research_replication/r06_validation.py "${MODEL_INPUTS[@]}" -- \
  "$PYTHON" validation/research_replication/r07_wild_hc2_diagnostic.py --out "$OUT/wild-hc2-diagnostic"
