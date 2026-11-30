# FTW field boundaries 2020

210,909,190 parcels in 60 UTM-zone files.

Extraction uses mean field probability 0.10, fills enclosed holes strictly smaller than 100 m² and requires at least 900 m². Independent crop filtering evaluates parcels from 900 to 5,000,000 m² against the native 2017/2020/2024 Impact Observatory crop union. The corrected lookup covers each complete polygon footprint, including neighboring UTM zones. Parcels with less than 5% crop overlap are removed when coverage is known and complete; genuinely unknown or incomplete observations and parcels outside those size bounds are retained by this filter. Subsequent vector cleanup is a separate stage.

Embedded vector provenance, unchanged:

Fields of The World (FTW) model on Sentinel-2 quarterly cloudless mosaics (CDSE sentinel-2-global-mosaics, 2020 Q1-Q4, 4 quarters x B04/B03/B02/B08), 2.5 m field/boundary probabilities, BoundaryVote instance post-processing (nbg-pb-h0.01-t0.5+R10+F10+G2+H100lt+A900+q1), 5 m coverage simplification, parcels > 5 km2 removed, parcels at least 70% Impact Observatory io-lulc 2024 water (inland water, aquaculture ponds, salt pans) removed, parcels with less than 50% of their area on OpenStreetMap land polygons (sea) removed, parcels and parts under 900 m2 removed, interior holes under 20 m2 filled. Attributes are for filtering.

[Collection](https://data.source.coop/ftw/global-data-2e/vector/2020/collection.json) lists the individual files, checksums, PMTiles, styles and corrected STAC GeoParquet mirror.

The nine A5 assets include the established resolution-7 aggregate and separate web aggregates at resolutions 4-11; they retain their original metrics.

Data licence: [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/)
