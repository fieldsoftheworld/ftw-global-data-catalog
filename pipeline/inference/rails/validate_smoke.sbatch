#!/bin/bash
#SBATCH --job-name=ftw-smokeval
#SBATCH --partition=cpu
#SBATCH --account=bjey-tgirails
#SBATCH --cpus-per-task=2
#SBATCH --mem=16G
#SBATCH --time=00:30:00
set -euo pipefail
source /projects/bjey/isaaccorley/ftw-rails-inference/jobs/env.sh
unset LD_LIBRARY_PATH
find "$SMOKE_ROOT" -type f -printf '%s %p\n' | sort -k2
"$ENV_DIR/bin/python" "$R/jobs/validate_smoke.py" "$SMOKE_ROOT"
"$ENV_DIR/bin/python" "$INF/cog_checks.py" --help 2>&1 | head -20 || true
