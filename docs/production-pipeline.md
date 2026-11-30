# Production pipeline ports

The November 30 port brings the published cross-zone filtering and raster-aware
simplification into this repository. Production source and hashes are recorded in
`production-port-2026-11-30.json`. Account-specific launchers and completed recovery
controllers stay in `taylor-geospatial/global-ftw-2e`; copying them into a public
runner would also copy assumptions about queues, immutable approvals and accounts.

## Stage order

1. Validate inference COGs and bind their identities to the run.
2. Extract raw outlines. For the updated production recipe, explicitly select
   `FTW_OUTLINE_RECIPE=prob10-holes100-v1` when running `outlines.py`. This uses
   mean field probability 0.10, holes strictly smaller than 100 m² and minimum
   area 900 m². The default `legacy` recipe remains available for reproducibility.
   Recipe selection changes resume fingerprints and propagates to spawned workers.
3. Run `io_crop_filter.py` on raw outlines, before simplification. Source selection
   spans the entire prediction footprint and neighboring UTM cells, including
   antimeridian and high-latitude cases. The crop union uses 2017/2020/2024;
   known coverage requires observations in every vintage. Remove below 5% crop
   overlap only when coverage is complete and the geometry is valid and within
   the existing 900–5,000,000 m² interval. Retain unknown/nonfinite/outside-size
   cases. Read failures other than missing 404/410 cells stop the run.
4. Simplify filtered outlines with Coarsen 0.5.0, a 2.5 m raster grid and 5 m
   tolerance. The fingerprint identifies this recipe; old simplification outputs
   are not accepted as current. Preserve the raw and IO-filtered restart points.
5. Merge, convert to fiboa, run full vector QA, then build A5 and PMTiles with
   Tylertoo. Publish only after counts, payload hashes and catalog bindings agree.

Example for one tile (use immutable inputs and a fresh output directory):

```sh
python pipeline/postprocessing/io_crop_filter.py \
  --input outlines/2025/32QKM_0_0.parquet \
  --prediction /data/raster/2025/32QKM_0_0.tif \
  --tile 32QKM_0_0 --output-dir filtered/2025/32QKM_0_0
```

The result directory contains the retained raw rows, an all-row decision ledger
and `report.json`. That final report is the completion marker. Keep failed partial
directories for diagnosis; do not treat an output file alone as success. A scheduler
must arrange completed `{tile}.parquet` files into the simplifier's year directory
and verify expected coverage before starting downstream work. The legacy AWS/SLURM
chains do not automatically insert this new IO stage: never use them unchanged to
claim a reproduction of the corrected release.

This portable runner uses the production measurement rule and bounded batches;
its synthetic tests cover removal, crop retention, unknown coverage, exact retained
attributes and metadata. It is not a new full-year production audit. Production
controllers also bind remote object versions, recipe approvals and output readback;
callers must retain those checks when wiring this runner into a fleet.

## Northern candidate

`io_area_eligibility.py` is copied for review, but **is not imported by the runner**.
Its native-area boundary correction remains undeployed. No blanket latitude mask
or change to the temporal crop union is enabled by this port. Numerical/geometry
QA does not establish that every prediction is agricultural land.

## Counts and generated catalog metadata

The published index has 1,752,054,895 field-year records across 2017–2025;
1,489,568,082 are in the updated 2018 and 2020–2025 releases. The 2017 and 2019
collections remain historical. These are not unique physical fields across years.

`tools/adopt_vector_release.py` imports generated metadata only after its exact
bytes match a completed publication plan. `tools/apply_v03_metadata.py` then reapplies
the existing Portolan v0.3 conventions. The November 30 adoption updates counts,
bounds, sizes and checksums to the already published cross-zone-v3 release; it does
not regenerate, upload or delete any data. Retained proof hashes are recorded in
`vector-metadata-adoption-2026-11-30.json`.

`tools/published_counts.py --index vector.parquet --catalog-root STAGING
--checked-date YYYY-MM-DD` updates the four summary documents from a checked index.
Use current public bytes in staging, inspect the diff, and publish only those four
files with conditional writes. Do not publish an entire stale checkout to update
one number. Full catalog gates must still pass before merging metadata changes.

## Comparable year-card previews

Portolan cards now all show field coverage using the same fixed bins (2, 10,
25, 50 and 75 percent), palette and world frame. The previous renderer rotated
coverage, count, average size and model score across years; those cards were not
comparable. All four styles remain available within each collection.

`tools/render_thumbnails.py` renders the common coverage metric from existing
PMTiles. `tools/refresh_vector_previews.py` stamps only thumbnail metadata, without
regenerating collection links or counts. Run `tests/test_thumbnails.py` to check
image dimensions, ink, actual palette and checksums. Deploy only reviewed preview
images and collection metadata with conditional writes and byte readback.
Historical production render adapters pin their old renderer; do not replay them
as the current card-render workflow. No polygon or PMTiles rebuild is needed.
