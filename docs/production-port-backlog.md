# Remaining production integration

Audit on November 30, 2026. This list excludes the pending 2017/2019 inference.
It distinguishes public reusable components from the account-specific production
controllers retained in `taylor-geospatial/global-ftw-2e`.

| Priority | Remaining work | Evidence and consequence |
|---|---|---|
| 1 | Wire the corrected stages into one portable run chain | `postprocessing/run_year.sh` and `postprocessing/aws/chain.sh` go directly from extraction to simplification. Insert IO filtering with exact expected-tile coverage, input/output identity checks, failure handling and resume metadata. Explicitly select the production extraction recipe rather than relying on the legacy default. |
| 1 | Make metadata generators understand processing generations | `tools/build_vector_items.py` still has October-era 1% tile-coverage claims, a 9–12% sparse-year count comparison, and filtering prose that only recognizes water/sea rules. The current generated catalog is reconciled from completed release receipts; running the old generators indiscriminately can replace correct descriptions with old claims. Derive the recipe and crop-filter description from explicit validated release metadata. |
| 2 | Expose the production release gate through portable orchestration | Public QA utilities exist, but `validate_vector.py` samples geometry validity. Wire the full production validation and exact 60-zone/index/PMTiles/catalog/byte-binding requirements into a clear release command. A structural catalog pass or a sample must not stand in for full vector QA. |
| 2 | Consolidate current documentation and exception provenance | Several sections of `pipeline/README.md` and the detailed postprocessing README describe the October recipe and original keep list. Retain them as history; make current settings and stage order authoritative in one guide. Record recovery decisions and exact per-year exceptions as provenance, without exporting private AWS launch plans or replaying completed controllers. |
| Separate data-quality work | Validate and deploy the northern precision candidate | `io_area_eligibility.py` is currently unconnected and undeployed. Area round-trip drift and older IO crop labels are distinct issues. No latitude exclusion or temporal-policy change was enabled by the port. A deployment requires its own QA and affected-data publication plan. |

Already addressed in the current port: explicit R10/H100 extraction settings,
cross-zone IO source selection and filtering, Coarsen 0.5.0 raster handling and
resume fingerprints, current vector counts and release-bound metadata, and a
common field-coverage metric for the Portolan year cards. Four selectable styles
remain available inside each collection. Polygon and PMTiles data were not
rebuilt for the count or thumbnail maintenance.

Start with [the production guide](production-pipeline.md). The legacy launchers
remain reproducible history; they are not yet a one-command reproduction of the
corrected published releases.
