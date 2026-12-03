# RAILS COG inference jobs

Slurm scripts that ran the 2026-11/12 RAILS COG inference (snapshot 20261102 @ 22afeb9) from
`/projects/bjey/isaaccorley/ftw-rails-inference`, kept here as the run record. Paths are the
RAILS ones; `env.sh` sets them. `NOTES.md` is the run log.

- `ftw-cogs*.sbatch`, `autoretry.py`: inference arrays and retries.
- `post_year.sh`: validate -> index -> headers -> finalize (QA sync, evidence) -> upload, chained afterok.
- `upload_cogs.*`: direct S3 upload to Source Cooperative (skips matching ETags, never deletes).
- `19KGP/`: 2017 `19KGP_0_0` Q3 B08 has a corrupt block in the CDSE product; the block is filled as nodata.
