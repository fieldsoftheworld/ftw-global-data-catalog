#!/bin/bash
# Release held 2017 arrays once no 2019 chunk is pending (2019-first ordering, 2026-12-02).
LOG=/projects/bjey/isaaccorley/ftw-rails-inference/logs/autoretry.log
while [ -n "$(squeue -h -u $USER -n ftw-cogs-2019 -t PD 2>/dev/null)" ]; do sleep 300; done
ids=$(squeue -h -u $USER -n ftw-cogs-2017 -t PD -o "%A" | sort -u | tr '\n' ' ')
[ -n "$ids" ] && scontrol release $ids && echo "$(date -u +%FT%TZ) RELEASED 2017 holds: $ids" >> $LOG
