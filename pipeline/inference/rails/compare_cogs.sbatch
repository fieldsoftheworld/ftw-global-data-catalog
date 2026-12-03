#!/bin/bash
#SBATCH --job-name=ftw-compare --account=bjey-tgirails --partition=cpu,cpu_amd --nodes=1 --ntasks=1
#SBATCH --cpus-per-task=2 --mem=16G --time=01:00:00
#SBATCH --output=/projects/bjey/isaaccorley/ftw-rails-inference/logs/%x-%j.out
R=/projects/bjey/isaaccorley/ftw-rails-inference; unset LD_LIBRARY_PATH
/u/isaaccorley/ftw-rails-inference/env/bin/python -u $R/jobs/compare_cogs.py 2022 $R/manifests/verify/shard_2022_04of32_sample12.txt \
  $R/verify/2022-shard04 $R/out $R/verify/2022-shard04-compare.json
