#!/bin/bash
# Emit new task-state changes and failure/completion log lines for array jobs. Usage: [ONCE=1] [QUIET=regex] watch_jobs.sh JOBID...
IDS="$*"; J=${IDS// /_}; L=/projects/bjey/isaaccorley/ftw-rails-inference/logs; S=$L/.watch-$J; touch $S.lines $S.states
PAT='FATAL|Traceback|FAILED|FAIL |Killed|oom_kill|CANCELLED|DUE TO TIME|failed|SHARD_DONE|done [0-9]+ tiles'
while true; do
  sacct -j ${IDS// /,} -X -n -P --format=JobID,State,NodeList 2>/dev/null | grep -v '\[' | grep -v '|PENDING|' | sort > $S.now
  out=$(comm -13 $S.states $S.now | sed 's/^/state /'); mv $S.now $S.states
  grep -HE "$PAT" $(for i in $IDS; do echo $L/ftw-cogs-${i}_*.out $L/ftw-cogs-${i}_*.err; done) 2>/dev/null | grep -v "W:onnxruntime" | sed "s#^$L/##" | sort > $S.cur
  out="$out
$(comm -13 $S.lines $S.cur | cut -c1-240)"; mv $S.cur $S.lines
  out=$(echo "$out" | grep -v '^$' | grep -v -E "${QUIET:-^\$}"); [ -n "$out" ] && echo "$out"
  [ -n "$out" ] && [ -n "${ONCE:-}" ] && exit 0
  squeue -h -j ${IDS// /,} 2>/dev/null | grep -q . || { echo "jobs $IDS left the queue"; exit 0; }
  sleep 60
done
