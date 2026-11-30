# FTW Global (2nd Edition) — Vector field boundaries

<!-- published-counts -->
Published inventory checked 2026-11-30: **1,752,054,895 predicted field-boundary records** across 2017–2025. The updated releases (2018 and 2020–2025) contain **1,489,568,082 records**; 2017 and 2019 retain their historical releases. These are field-year records, not unique physical fields across years. Counts sum `n_parcels` once per zone file in [the published vector index](https://data.source.coop/ftw/global-data-2e/index/vector.parquet). The separate high-latitude filtering correction has not been applied.
<!-- /published-counts -->

The 2018, 2020, 2021, 2022, 2023, 2024 and 2025 collections use the updated processing documented in their year collections. Other year links retain historical published collections; they do not imply completion of the updated recipe for those years. Consult each collection for its provenance, footprint and asset inventory.

Per-year collections of predicted agricultural field boundaries as per-UTM-zone GeoParquet. Part of [Fields of the World](https://fieldsofthe.world).

**[Open the interactive map](https://research.taylorgeospatial.org/global-ftw-2e/web/)** to explore the fields over imagery, or **[open the catalog in the Portolan browser](https://browser.portolan-sdi.org/#/external/data.source.coop/ftw/global-data-2e/vector/catalog.json)** to walk the metadata. The files are listed on [Source Cooperative](https://source.coop/ftw/global-data-2e).

Data license: [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/)

## Collections

| Year | Processing | Raster tiles | Predicted parcels |
|---|---|---:|---:|
| [2017](./2017/collection.json) | Historical published collection | See collection | 133,102,683 |
| [2018](./2018/collection.json) | Updated | 14,572 | 204,842,047 |
| [2019](./2019/collection.json) | Historical published collection | See collection | 129,384,130 |
| [2020](./2020/collection.json) | Updated | 14,584 | 210,909,190 |
| [2021](./2021/collection.json) | Updated | 14,584 | 219,511,233 |
| [2022](./2022/collection.json) | Updated | 14,578 | 216,023,434 |
| [2023](./2023/collection.json) | Updated | 14,590 | 214,444,603 |
| [2024](./2024/collection.json) | Updated | 14,593 | 201,675,641 |
| [2025](./2025/collection.json) | Updated | 14,590 | 222,161,934 |

For 2018, 2020, 2021, 2022, 2023, 2024 and 2025, extraction uses a minimum mean field probability of 0.10, fills enclosed holes strictly smaller than 100 m², and uses a minimum area of 900 m². Independent crop filtering evaluates polygons with finite area from 900 through 5,000,000 m² against the union of native cropland observations from 2017, 2020 and 2024, removing polygons with less than 5% overlap. Unknown or incomplete coverage, nonfinite areas and polygons outside that size interval are retained by this filtering stage. Downstream vector cleanup is documented separately in each vector collection; its 20 m² hole-cleanup description is distinct from extraction hole filling.

Each year is an independent prediction, so a parcel `id` carries no meaning across years; comparing years needs a spatial join.

The pipeline that built these files is documented in [pipeline/README.md](https://github.com/fieldsoftheworld/ftw-global-data-catalog/blob/main/pipeline/README.md), and the catalog itself is maintained at [github.com/fieldsoftheworld/ftw-global-data-catalog](https://github.com/fieldsoftheworld/ftw-global-data-catalog).
