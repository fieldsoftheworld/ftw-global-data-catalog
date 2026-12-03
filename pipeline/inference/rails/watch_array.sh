#!/bin/bash
# Emit new task-state changes and new failure/milestone log lines for one array job. Usage: watch_array.sh JOBID
J=$1; L=/projects/bjey/isaaccorley/ftw-rails-inference/logs; S=$L/.watch-$J; touch $S.lines $S.states
PAT='FATAL|Traceback|FAILED|FAIL |Killed|oom_kill|CANCELLED|DUE TO TIME|failed|SHARD_DONE|PREFLIGHT_OK|tiles to run|done [0-9]+ tiles'
while true; do
  sacct -j $J -X -n -P --format=JobID,State,NodeList 2>/dev/null | grep -v '\[' | grep -v '|PENDING|' | sort > $S.now
  comm -13 $S.states $S.now | sed 's/^/state /'; mv $S.now $S.states
  grep -HE "$PAT" $L/ftw-cogs-${J}_*.out $L/ftw-cogs-${J}_*.err 2>/dev/null | grep -v "W:onnxruntime" | sed "s#^$L/##" | sort > $S.cur
  comm -13 $S.lines $S.cur | cut -c1-240; mv $S.cur $S.lines
  squeue -h -j $J | grep -q . || { echo "array $J left the queue"; exit 0; }
  sleep 60
done
