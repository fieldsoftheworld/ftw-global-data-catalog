# FTW Global (2nd Edition) — Vector field boundaries

<!-- published-counts -->
As of 2026-11-30, the published vector index lists **1,752,054,895 predicted field boundaries** for 2017–2025. The updated releases (2018 and 2020–2025) hold **1,489,568,082** of them. Each year is counted separately, so a field mapped in several years appears once per year. The totals sum `n_parcels` over every zone file in [the published vector index](https://data.source.coop/ftw/global-data-2e/index/vector.parquet).
<!-- /published-counts -->

The 2018 and 2020–2025 collections use the updated processing that each year collection documents. The 2017 and 2019 collections are still the earlier release. Each collection lists its own provenance, footprint and assets.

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

For 2018 and 2020–2025, extraction keeps polygons with a mean field probability of at least 0.10 and an area of at least 900 m², and fills enclosed holes smaller than 100 m². A separate crop filter then compares each polygon with a finite area from 900 through 5,000,000 m² against the union of native Impact Observatory cropland observations from 2017, 2020 and 2024. The overlap covers the polygon's whole footprint, including any part in a neighboring UTM zone. The filter removes polygons with less than 5% overlap and keeps polygons with unknown or incomplete coverage, a nonfinite area, or an area outside that range. The later vector cleanup, documented in each vector collection, has its own 20 m² hole rule, which is separate from the hole filling at extraction.

Each year is an independent prediction, so a parcel `id` carries no meaning across years; comparing years needs a spatial join.

The pipeline that built these files is documented in [pipeline/README.md](https://github.com/fieldsoftheworld/ftw-global-data-catalog/blob/main/pipeline/README.md), and the catalog itself is maintained at [github.com/fieldsoftheworld/ftw-global-data-catalog](https://github.com/fieldsoftheworld/ftw-global-data-catalog).
