"""Verify the archived companion tables and exercise malformed refreshes."""
import json
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import context_data as c


class ContextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder=c.ROOT/"web/data"
        cls.data=json.loads((folder/"context.json").read_text())
        cls.eds=json.loads((folder/"editions.json").read_text())["editions"]

    def test_each_edition_and_population_match_separately(self):
        c.validate(self.data,self.eds)
        self.assertEqual(self.data["province"]["33101176"]["product"],"33101175")
        self.assertEqual(set(self.data["province"]["33101176"]["areas"]), set(c.PROVINCES))
        self.assertEqual(self.data["population"]["2025"]["2021A00055915002"],35444)
        self.assertNotIn("2016A00055915002",self.data["population"]["2025"])

    def test_valid_counts_do_not_hide_missing_or_shifted_keys(self):
        broken=deepcopy(self.data)
        pop=broken["population"]["2025"]
        pop["2021A00059999999"]=pop.pop("2021A00055915002")
        with self.assertRaisesRegex(ValueError,"population loss"):
            c.validate(broken,self.eds,self.data)
        broken=deepcopy(self.data)
        broken["province"]["33101176"]["areas"]["59"]["8111"]=-5
        with self.assertRaisesRegex(ValueError,"invalid provincial"):
            c.validate(broken,self.eds)
        broken=deepcopy(self.data)
        broken["province"]["33101176"]["period"]="2025-06"
        with self.assertRaisesRegex(ValueError,"wrong coverage"):
            c.validate(broken,self.eds)

    def test_zero_suppressed_renamed_and_duplicate(self):
        headers=["DGUID","GEO","REF_DATE",c.NAICS,"UOM","SCALAR_FACTOR","DECIMALS","VALUE","STATUS"]
        row=["2021A000259","British Columbia","2025-01","Repairs [8111]","Number","units","0","0",""]
        data={"period":"2025-06","industries":{"8111":"Repairs"}}
        def read(*rows):
            with patch.object(c,"rows",return_value=iter([headers,*rows])):
                return c.provincial(None,{"id":"33101175"},data)["areas"]["59"]
        self.assertEqual(read(row),{"8111":0})
        self.assertEqual(read(row[:-2]+["","x"]),{})
        self.assertEqual(read(row[:3]+["Renamed [8111]"]+row[4:]),{})
        with self.assertRaisesRegex(ValueError,"duplicate"):
            read(row,row)
        with self.assertRaisesRegex(ValueError,"units"):
            read(row[:5]+["thousands"]+row[6:])
        with self.assertRaisesRegex(ValueError,"unknown province"):
            read(["2021A000235"]+row[1:])
