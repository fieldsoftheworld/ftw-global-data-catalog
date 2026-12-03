# Shared paths for FTW RAILS COG inference (handoff rails-handoff-v1, snapshot 20261102 @ 22afeb9).
export R=/projects/bjey/isaaccorley/ftw-rails-inference
export INF=/u/isaaccorley/github/ftw-gdc-rails-22afeb9/pipeline/inference/production/20261102
export ENV_DIR=/u/isaaccorley/ftw-rails-inference/env
export INDEX_DIR=$R/inputs/index
export HANDOFF_DIR=$R/inputs/handoff
export GOLDEN_DIR=$R/inputs/golden
export MODEL=$GOLDEN_DIR/model/ftw-q-unet-efb3.onnx
export AGAINST=$GOLDEN_DIR/gpu_outputs/rails06_NVIDIA_H100_80GB_HBM3_window31
export OUT_ROOT=$R/out
export SMOKE_ROOT=$R/smoke
export LOG_DIR=$R/logs
export TMPDIR=$R/tmp
export MODEL_SHA=d14285f91870a79833aac3529650f385afec605ed415acdf2227a02a0a88d036
export CODE_SHA=876718a6d18bc77cbc8bcb36eefbcd9cf7e06deb8e2173ccd1412414c61d9820

# Preflight run inside every job: driver >= 580, H100, snapshot/model/code hashes, golden test.
ftw_preflight() {
  local tag=$1
  unset LD_LIBRARY_PATH
  echo "host=$(hostname) job=${SLURM_JOB_ID:-} task=${SLURM_ARRAY_TASK_ID:-} cvd=${CUDA_VISIBLE_DEVICES:-}"
  nvidia-smi --query-gpu=name,uuid,driver_version,memory.total --format=csv,noheader
  local drv; drv=$(nvidia-smi --query-gpu=driver_version --format=csv,noheader | head -1 | cut -d. -f1)
  [ "$drv" -ge 580 ] || { echo "FATAL driver $drv < 580"; return 3; }
  # H100 or A100 80GB only; both gated against the H100 production reference (AGAINST).
  local gname; gname=$(nvidia-smi --query-gpu=name --format=csv,noheader | head -1)
  case "$gname" in
    *H100*80GB*) export REQ_GPU=H100 ;;
    *A100*80GB*) export REQ_GPU=A100 ;;
    *) echo "FATAL unsupported GPU $gname"; return 3 ;;
  esac
  echo "gpu_kind=$REQ_GPU"
  (cd "$INF" && sha256sum -c --quiet SHA256SUMS) || { echo "FATAL snapshot checksum"; return 3; }
  (cd "$INF" && "$ENV_DIR/bin/python" -c "
import qa,sys
m=qa.model_sha256('$MODEL'); c=qa.code_sha256()
print('model',m); print('code',c)
sys.exit(0 if (m=='$MODEL_SHA' and c=='$CODE_SHA') else 1)") || { echo "FATAL model/code hash"; return 3; }
  "$ENV_DIR/bin/python" "$INF/selftest.py" check --root "$GOLDEN_DIR" \
    --onnx "$MODEL" --full-tile --against "$AGAINST" --out "$LOG_DIR/golden-$tag"
  python3 -c "import json,sys; sys.exit(0 if json.load(open('$LOG_DIR/golden-$tag/check.json'))['ok'] else 1)" \
    || { echo "FATAL golden check.json not ok"; return 3; }
  echo "PREFLIGHT_OK $tag"
}
