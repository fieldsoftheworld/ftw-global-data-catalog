#!/bin/bash
#SBATCH --job-name=ftw-cpubench --account=bjey-tgirails --nodes=1 --ntasks=1
#SBATCH --cpus-per-task=64 --mem=64G --time=01:00:00
#SBATCH --output=/projects/bjey/isaaccorley/ftw-rails-inference/logs/%x-%j.out
unset LD_LIBRARY_PATH; lscpu | grep -E 'Model name|^CPU\(s\)'; hostname
/u/isaaccorley/ftw-rails-inference/env/bin/python -u /projects/bjey/isaaccorley/ftw-rails-inference/jobs/bench_cpu.py \
  /projects/bjey/isaaccorley/ftw-rails-inference/inputs/golden/model/ftw-q-unet-efb3.onnx 16,32,64 2>&1 | grep -v setaffinity
