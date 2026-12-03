#!/bin/bash
#SBATCH --job-name=ftw-headers
#SBATCH --account=bjey-tgirails
#SBATCH --partition=cpu,cpu_amd
#SBATCH -c16
#SBATCH --mem=16G
#SBATCH --time=01:00:00
#SBATCH --output=/projects/bjey/isaaccorley/ftw-rails-inference/logs/ftw-hheaders-%j.out
set -euo pipefail
: "${YEAR:?}"
cd /u/isaaccorley/github/ftw-global-data-catalog
/projects/bjey/isaaccorley/s2-mosaics-fix/env/bin/python -u /projects/bjey/isaaccorley/ftw-rails-inference/jobs/handoff_headers.py "$YEAR"
