# Run notes (RAILS COG inference, handoff rails-handoff-v1, snapshot 20261102 @ 22afeb9)

- 2026-11-02 smoke 491056 (H100 rails05) / 491057 (A100 rails12): golden ALL PASS (H100 bit-exact,
  A100 within 1/255 vs H100 ref), smoke tile 01GEM_0_0 valid; H100-vs-A100 same tile max 1, 8.9e-6 frac.
  Fingerprint f353f46673dc5859 == AWS production.
- Smoke 1-tile MaxRSS 25 GB is NOT steady state: production shard 0 hit 59.4 GB at 10 min
  (prefetch 3 + writers 3). Use 96G (RAILS.md template). CPU ~2.2 cores avg -> 6 CPUs ok.
- 2022 array 491202: tasks 0-3 started at 64G (OOM risk; restart at 96G if killed); 4-31 updated to 96G.
- H100 early timing: compute 63-91 s/tile, download 18-56 s (overlapped) ~= AWS.
- Partition defaults: gpu DefMemPerGPU=160G, gpu_a100 DefMemPerGPU=64G (explicit --mem overrides).
- 2022 shard 2 OOM at 64G after 28 tiles (12:20); evidence -> evidence/2022/shard02-20261102T122144; restarted at 96G
- 2022 shard 0 OOM at 64G (12:28); evidence preserved; restarted at 96G as job 491351
- rails08 A100 fails golden repeat/new_session determinism (shard 13, 2026-11-02 ~13:10) — excluded (matches handoff rails08 ref failure)
- shard 13 failed golden on rails08 (no tiles written); resubmitted as 491527 excluding rails08
- 2022 shard 1 OOM at 64G (15:51); evidence preserved; restarted at 96G as 491790
- 2026-11-02 ~16:10 user asked for fewer tiles per job: cancelled PENDING 491202_[14-31] (no work done),
  split each of those 32-shard files 4-way (manifests/sub2022, ~114 tiles) -> job 491823 (72 tasks, 6h limit,
  ftw-cogs-list.sbatch, joblist_2022_sub.txt). 2022 shards 0-13 keep 32-way files (running/restarts).
  2021/2020/2019/2017 frozen at 128 shards (manifests/yYEAR, joblist_YEAR.txt). Index: manifests/shards_v2.json.
- cancelled pending restarts 491338/491351/491527/491790; shards 00,01,02,13 split 4-way -> job 491824 (joblist_2022_restart.txt)
- 2022 shard 3 OOM at 64G (18:15); evidence -> evidence/2022/shard03-20261102T181526; split 4-way (sub2022) -> joblist_2022_shard03.txt (491902 was an empty-list submit, cancelled)
- 2026-11-02 17:10 admins set all GPU nodes DRAIN+REBOOT_REQUESTED ("update kernel"; rolling reboot as each node empties, NextState=UNDRAIN). Running shards continue; pending start after reboot. Preflight golden test re-validates each post-reboot node. Shards 6,7 done 456/456.
- 2026-11-03 03:25 rails07 reboot also timed out -> DOWN+DRAIN (same as rails09); nodes boot fine but Slurm marks timeout, needs admin resume. Shards 8,5 done 456/456. rails04/06 have ~3-day foreign jobs blocking their reboot.
- 2026-11-03 06:21 array 491202 fully done: shards 4-12 each 456/456 (4,5,8,9 A100 ~121-147 s/tile; 6,7,10,11,12 H100 ~79-89). All GPU nodes draining/rebooting; rails07/09/11/14 reboot timed out -> DOWN.
- 2026-11-03 ~12:29 admins resumed rails07/08/09/11/12/14 (post-kernel-update). 491823_0,1 started on rails09 — first jobs on new kernel; golden preflight gates them. rails08 stays excluded.
- 2026-11-03 12:37 rails12 GPU-0670fce6 FAILED golden monsoon_edge repeat (same-session rerun not bit-identical; new_session matched) in 491823_8 -> rails12 excluded (pending jobs + sbatch). Same GPU wrote all of 2022 shard 4 (491202_4, passed golden 11/02) -> shard 4 tiles flagged for sample re-verification. rails12 other GPU (e152ebe1, 491823_3) passed.
- 2026-11-03 shard 4 re-verify: 12-tile sample (manifests/verify) on non-rails12 A100 -> verify/2022-shard04, compare vs out/ (job compare_cogs). Pass = max diff <=1/255 per band.
- 2026-11-03 21:33 491823_12 FETCH FAILED (IncompleteRead) on 1 tile of shard_2022_17of32_0of4; retry queued 492091 (afterany).
- 2026-11-04 ~07:15 emailed help@ncsa.illinois.edu (user-approved): rails04-06 stuck draining since 11/02, A100 reboot timeouts, rails12 GPU-0670fce6 / rails08 nondeterminism.
- 2026-12-02: held 2017 arrays so 2019 tail gets GPUs first; jobs/release_2017_after_2019.sh releases them when no 2019 chunk is pending.
- 2026-12-02: pending chunks were 1h-limited (ftw-cogs-list.sbatch) and timeouts were chunks just over 1h; limit -> 2h on pending jobs + both sbatch files.
- 2026-12-03T12:22Z AWS 2019 tiles (952, outdated code per user) redone on RAILS: manifests/c18_y2019_aws (53 chunks) appended to joblist_2019_c18.txt idx 757-809 -> job 646657; 2017 pending re-held (637140 637141 641463 641585 643063 643229 644002 644338 ) until 2019 drains
- 2026-12-03T12:35Z 19KGP_0_0 2017 (chunk 431, 4 fetch failures): Q3 B08 block row 8192 col 3328 (256x256) undecodable in CDSE's own product (EODATA original sha256 ff5eda66... == mirror copy; published 2025-12-10). Per user: block set to nodata (-32768), window31 fill handles it; patched COG + one-tile index in debug/19KGP (patch.json) -> job 646704. Chunk 431 will GIVE_UP in autoretry; expected.
- 2026-12-03T19:35Z 2017 paused per Isaac (fair share): 8 pending arrays held (scontrol hold), autoretry stopped. Resume: scontrol release on ftw-cogs-2017 + restart autoretry.
- 2026-12-03T21:56Z 2019 DONE: validate/index/headers/finalize OK, upload 647395 16/16 UPLOAD_OK, 14572 tiles, 0 fails, ~5.77 TB to ftw/global-data-2e/raster/2019/. Handed to Isaac for AWS pipeline.
