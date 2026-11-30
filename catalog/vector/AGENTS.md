# AGENTS.md — FTW vector tree

The 2018 and 2020–2025 collections use the updated processing that each year collection documents. The 2017 and 2019 collections are still the earlier release. Each collection lists its own provenance, footprint and assets.

Guidance for AI agents. Every claim here is quoted from a source or measured from the data.

- One collection per year: `2017/collection.json`, `2018/collection.json`, `2019/collection.json`, `2020/collection.json`, `2021/collection.json`, `2022/collection.json`, `2023/collection.json`, `2024/collection.json`, `2025/collection.json`.
- Each collection documents its schema in `table:columns` and its own AGENTS.md; read those before querying.
- Data layout: `vector/{year}/zone=NN/utm{NN}.parquet` — hive-partitioned by zone, data files use zone=NN while JSON items use vector/{year}/utmNN/utmNN.json. A whole-year read globs `s3://us-west-2.opendata.source.coop/ftw/global-data-2e/vector/{year}/zone=*/utm*.parquet` with `hive_partitioning=1`; the https form cannot expand a wildcard.
- For 2018 and 2020–2025, extraction keeps polygons with a mean field probability of at least 0.10 and an area of at least 900 m², and fills enclosed holes smaller than 100 m². A separate crop filter then compares each polygon with a finite area from 900 through 5,000,000 m² against the union of native Impact Observatory cropland observations from 2017, 2020 and 2024. The overlap covers the polygon's whole footprint, including any part in a neighboring UTM zone. The filter removes polygons with less than 5% overlap and keeps polygons with unknown or incomplete coverage, a nonfinite area, or an area outside that range. The later vector cleanup, documented in each vector collection, has its own 20 m² hole rule, which is separate from the hole filling at extraction.
- Pipeline and catalog source: https://github.com/fieldsoftheworld/ftw-global-data-catalog
