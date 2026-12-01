"""COG header parsing accepts both source_items tag formats."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from build_raster_items import build_item, parse_source_items


class ParseSourceItemsTests(unittest.TestCase):
    def test_json_list(self):
        tag = ('["Sentinel-2_mosaic_2017_Q1_33UUU_0_0", '
               '"Sentinel-2_mosaic_2017_Q2_33UUU_0_0"]')
        self.assertEqual(parse_source_items(tag), [
            "Sentinel-2_mosaic_2017_Q1_33UUU_0_0",
            "Sentinel-2_mosaic_2017_Q2_33UUU_0_0",
        ])

    def test_comma_list(self):
        tag = "Sentinel-2_mosaic_2018_Q1_33UUU_0_0,Sentinel-2_mosaic_2018_Q2_33UUU_0_0"
        self.assertEqual(parse_source_items(tag), [
            "Sentinel-2_mosaic_2018_Q1_33UUU_0_0",
            "Sentinel-2_mosaic_2018_Q2_33UUU_0_0",
        ])

    def test_missing(self):
        self.assertIsNone(parse_source_items(None))
        self.assertIsNone(parse_source_items(""))


ROW = {
    "year": 2017, "tile_key": "10TCN_0_0", "epsg": 32610, "size_bytes": 292240606,
    "field_frac": 0.00142592, "boundary_frac": 0.00090368, "cropland_frac": None,
    "xmin": -125.46678204975093, "ymin": 42.42582194130392,
    "xmax": -124.21500355560458, "ymax": 43.346210651136445,
    "geom": '{"type":"Polygon","coordinates":[[[-125.43115452183962,42.42582194130392],'
            '[-125.46678204975093,43.326246334442224],[-124.23282531250528,43.346210651136445],'
            '[-124.21500355560458,42.44517070373956],[-125.43115452183962,42.42582194130392]]]}',
}
HEADER = {'count': 2,
 'descriptions': ['field', 'boundary'],
 'dtypes': ['uint8', 'uint8'],
 'epsg': 32610,
 'layout': 'grouped',
 'model': 'unet_balanced_fp32.onnx',
 'nodata': [None, None],
 'overviews': [4, 8, 16, 32, 64],
 'scales': [0.00392156862745098, 0.00392156862745098],
 'shape': [40032, 40032],
 'source_items': ['Sentinel-2_mosaic_2017_Q1_10TCN_0_0',
                  'Sentinel-2_mosaic_2017_Q2_10TCN_0_0',
                  'Sentinel-2_mosaic_2017_Q3_10TCN_0_0',
                  'Sentinel-2_mosaic_2017_Q4_10TCN_0_0'],
 'tile_key': '10TCN_0_0',
 'transform': [2.5, 0.0, 300000.0, 0.0, -2.5, 4800000.0],
 'year': 2017}


class BuildItemTests(unittest.TestCase):
    def test_missing_cropland_frac_is_null(self):
        props = build_item(ROW, HEADER)["properties"]
        self.assertIsNone(props["ftw:cropland_frac"])
        self.assertEqual(props["ftw:field_frac"], 0.001426)


if __name__ == "__main__":
    unittest.main()
