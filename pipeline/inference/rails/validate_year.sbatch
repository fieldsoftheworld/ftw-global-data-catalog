#!/bin/bash
# Full pre-upload validation of one year's COGs (headers, fingerprint, sha256).
# Usage: YEAR=2022 sbatch --export=ALL,YEAR jobs/validate_year.sbatch
#SBATCH --job-name=ftw-validate
#SBATCH --account=bjey-tgirails
#SBATCH --qos=bjey-tgirails
#SBATCH --partition=cpu,cpu_amd
#SBATCH -c16
#SBATCH --mem=16G
#SBATCH --time=08:00:00
#SBATCH --output=logs/ftw-validate-%j.out
set -euo pipefail
: "${YEAR:?}"
cd /projects/bjey/isaaccorley/ftw-rails-inference
/projects/bjey/isaaccorley/s2-mosaics-fix/env/bin/python -u jobs/validate_year.py "$YEAR" "logs/validate_$YEAR.jsonl" 16
