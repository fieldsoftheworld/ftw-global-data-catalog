#!/bin/bash
# Download the preserved-AWS COG+QA pairs for one year into out/ so validate_year.py can check them.
# Usage: YEAR=2020 sbatch --export=ALL,YEAR jobs/fetch_existing.sbatch
#SBATCH --job-name=ftw-fetch-existing
#SBATCH --account=bjey-tgirails
#SBATCH --qos=bjey-tgirails
#SBATCH --partition=cpu,cpu_amd
#SBATCH -c8
#SBATCH --mem=8G
#SBATCH --time=12:00:00
#SBATCH --output=logs/ftw-fetch-existing-%j.out
set -euo pipefail
: "${YEAR:?}"
cd /projects/bjey/isaaccorley/ftw-rails-inference
/projects/bjey/isaaccorley/s2-mosaics-fix/env/bin/python -u jobs/fetch_existing.py "$YEAR" 24
