import csv
import json
import re
from html.parser import HTMLParser
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from build import ROOT, build, metadata
from refresh import BANDS, PREFIX, discover


class Links(HTMLParser):
    def __init__(self):
        super().__init__(); self.hrefs=[]; self.canonicals=[]
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs)
        if tag=="a" and attrs.get("href"): self.hrefs.append(attrs["href"])
        if tag=="link" and attrs.get("rel")=="canonical": self.canonicals.append(attrs["href"])


class BuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.root=Path(cls.tmp.name)
        shutil.copytree(ROOT/"web",cls.root/"web")
        for f in ("tool.json","README.md"):shutil.copy(ROOT/f,cls.root/f)
        build(cls.root);cls.dist=cls.root/"dist"
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def test_county_chart_is_optional_and_links_to_the_shared_source(self):
        home=(self.dist/"index.html").read_text()
        self.assertEqual(home.count('<details id="i5">'),1)
        self.assertIn('<div id="i5-chart"></div>',home)
        self.assertIn('href="/datadrawer/international/#i5"',home)
        self.assertNotIn("i5.mjs",home)
        self.assertNotIn('id="i5"',(self.dist/"records/index.html").read_text())

    def test_ties_require_two_published_subdivisions_with_different_band_counts(self):
        from pages import matched_teams
        rows={"1000001":[77,6],"1000002":[77,None],"1000003":[77,6],
              "1000004":[29,4],"1000005":[29,25],"205":[77,33]}
        self.assertIsNone(matched_teams(rows))
        self.assertEqual(matched_teams(rows,minimum=20),("1000004","1000005"))
        rows.update({"1000006":[77,30],"1000007":[77,26],"1000008":[120,0],"1000009":[120,25]})
        self.assertEqual(matched_teams(rows),("1000001","1000006"))
        rows["1000009"]=[120,45]
        self.assertEqual(matched_teams(rows),("1000008","1000009"))

    def test_size_tour_reads_each_saved_edition_and_renders_initial_counts_offline(self):
        data=self.dist/"data"
        editions=json.loads((data/"editions.json").read_text())["editions"]
        for edition in editions:
            folder=data/edition["id"]
            for pair in edition["team_examples"]:
                rows=json.loads((folder/(pair["industry"]+".json")).read_text())
                first,second=(rows[pair[key]] for key in ("a","b"))
                self.assertEqual(first[0],second[0])
                self.assertLess(first[1],second[1])
        first=editions[0]
        example=first["team_examples"][0]
        rows=json.loads((data/first["id"]/(example["industry"]+".json")).read_text())
        html=(self.dist/"index.html").read_text().partition('id="teams"')[2].partition("</section>")[0]
        self.assertIn(first["label"],html)
        self.assertIn("1–4 employees",html)
        self.assertIn('id="team-bands" hidden',html)
        for key in ("a","b"):
            total,small=rows[example[key]][:2]
            self.assertIn(f"{small:,} of {total:,}",html)

    def test_highlights_compare_share_and_count_among_eligible_subdivisions(self):
        self.assertIn("Changing a comparison requires JavaScript",(self.dist/"index.html").read_text())
        from pages import highlights
        entry=dict(provinces={"12":"NS"},id="test",label="Test",industries={"1141":"Fishing"})
        geo={k:[k] for k in ("1200001","1200002","1200003","1200004","205")}
        groups={"1141":dict(zip(geo,[[200],[250],[450],[None],[700]]))}
        totals=dict(zip(geo,[[500],[1000],[499],[500],[800]]))
        html=highlights(entry,geo,groups,totals)
        self.assertIn("40.0%",html)
        self.assertIn("a=1200001&amp;b=1200002",html)
    def test_dataset_distinguishes_employer_locations_and_reference_month(self):
        entry = json.loads((self.dist / "data/editions.json").read_text())["editions"][0]
        for path in ("index.html", "records/index.html"):
            page = (self.dist / path).read_text()
            graph = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page).group(1))["@graph"]
            item, = (node for node in graph if node["@type"] == "Dataset")
            self.assertIn("locations with employees", item["description"])
            self.assertIn("selected industries", item["description"])
            self.assertIn(entry["label"], item["description"])
            self.assertEqual(item["temporalCoverage"], entry["period"])
            self.assertEqual(item["datePublished"], entry["release"])
            self.assertIn(entry["id"], item["url"])

    def test_every_sitemap_result_is_navigable_and_canonical(self):
        urls=ET.parse(self.dist/"sitemap.xml").findall(".//{*}loc")
        counts=json.loads((self.dist/"data/status.json").read_text())
        self.assertEqual(len(urls),counts["result_pages"])
        base=metadata(self.root)["url"]; seen=set()
        for node in urls:
            url=node.text
            self.assertNotIn(url,seen);seen.add(url)
            path=self.dist / urlsplit(url).path.removeprefix(base)/"index.html"
            parser=Links();parser.feed(path.read_text());self.assertEqual(parser.canonicals,[url])
            for href in parser.hrefs:
                parts=urlsplit(href)
                if parts.scheme or parts.netloc or href.startswith("#"):continue
                target=(path.parent/parts.path).resolve()
                self.assertTrue(target.exists(),str(target))
    def test_static_share_comparison_requires_published_values_and_nonzero_reference(self):
        from pages import chart
        entry=dict(provinces={"59":"BC"},label="Test",industries={"8111":"Auto repair"},bands=["Total"])
        a,b="5915002","5915001"
        geo={a:["City"],b:["Township"]}
        def render(first,second):
            return chart(entry,"8111",geo,{a:[first],b:[second]},a,b,{a:[1233],b:[6542]})
        self.assertIn("<strong>3.46×</strong>",render(60,92))
        self.assertIn("<strong>0×</strong>",render(0,92))
        self.assertNotIn("×",render(60,0))
        self.assertNotIn("×",render(None,92))

    def test_industry_links_are_specific_and_follow_classifications(self):
        from benchmark_links import matches
        index=json.loads((self.dist/"data/editions.json").read_text())
        directory=json.loads((self.root/"web/benchmarks.json").read_text())
        self.assertNotIn("benchmark_urls",json.loads((self.root/"web/data/editions.json").read_text()))
        routes=index["benchmark_urls"]
        self.assertEqual(routes,matches(index["editions"][0],directory))
        self.assertIn("8111",routes)
        self.assertIn("7225",routes)
        for ed in index["editions"]:
            self.assertEqual(set(ed["benchmark_codes"]),set(matches(ed,directory)) & set(routes))
            if ed["period"] < "2022-12":
                self.assertFalse(ed["benchmark_codes"])
        for code in index["editions"][0]["industries"]:
            page=(self.dist/"records"/("industry-"+code)/"index.html").read_text()
            if code in routes:
                self.assertIn(f'https://coolcode.ca/businessbench/records/{code}/#by-revenue',page)
            else:
                self.assertNotIn("businessbench/records/",page)
        edited={"period":"2026-06","industries":{"8111":"Different definition","../1":"Other","8123":"Other"}}
        self.assertEqual(matches(edited,{"8111":"Original","../1":"Other","8123":"Other"}),
                         {"8123":"https://coolcode.ca/businessbench/records/8123/#by-revenue"})

    def test_langley_halifax_and_industries(self):
        index=json.loads((self.dist/"data/editions.json").read_text())
        ed=index["editions"][0]
        for c in ed["comparisons"]:
            rows = json.loads((self.dist / "data" / ed["id"] / (c["industry"] + ".json")).read_text())
            page=(self.dist/"records"/c["slug"]/"index.html").read_text()
            for area in (c["a"],c["b"]):
                self.assertIn(f'<strong>{rows[area][0]:,}</strong>', page)
                self.assertIn(f' · {area}</small>', page)
            self.assertIn(f'NAICS {c["industry"]}', page)
        self.assertIn("counting-restaurant-locations-in-langley/",(self.dist/"records/langley-restaurant-locations/index.html").read_text())

    def test_regional_coverage_ranking_and_download(self):
        entry = json.loads((self.dist / "data/editions.json").read_text())["editions"][0]
        data = self.dist / "data" / entry["id"]
        geo = json.loads((data / "geographies.json").read_text())
        groups = {code: json.loads((data / (code+".json")).read_text()) for code in entry["industries"]}
        regions = list((self.dist / "records").glob("region-*"))
        self.assertEqual(len(regions), len({k[:2] for k in geo if len(k) == 7}))
        covered = set()
        for region in regions:
            rankings = json.loads((region / "rankings.json").read_text())
            areas = set(rankings["areas"])
            self.assertEqual(len({a[:2] for a in areas}), 1)
            self.assertFalse(covered & areas)
            covered.update(areas)
            with next(region.glob("*.csv")).open() as stream:
                exported = {(r["csd_code"], r["naics"]): r for r in csv.DictReader(stream)}
            for industry, ranked in rankings["industries"].items():
                expected = {a: cells[0] for a, cells in groups[industry].items()
                            if a in areas and cells[0] is not None}
                self.assertEqual(dict(ranked), expected)
                values = [total for _, total in ranked]
                self.assertEqual(values, sorted(values, reverse=True))
                for area, total in ranked:
                    row = exported.pop((area, industry))
                    self.assertEqual(row["community"], geo[area][0])
                    self.assertEqual(row["count_unit"],entry["count_unit"])
                    self.assertEqual([row[b] for b in entry["bands"]],
                                     ["" if v is None else str(v) for v in groups[industry][area]])
            self.assertFalse(exported)
        self.assertEqual(covered, {a for a in geo if len(a) == 7})

    def test_current_edition_dimensions_and_cells(self):
        edition = json.loads((self.dist / "data/editions.json").read_text())["editions"][0]
        folder = self.dist / "data" / edition["id"]
        areas = json.loads((folder / "geographies.json").read_text())
        self.assertEqual(edition["geographies"], len(areas))
        self.assertEqual(edition["bands"], BANDS)
        config = json.loads((ROOT / "sources.json").read_text())
        self.assertTrue(set(config["industries"]) <= set(edition["industries"]))
        self.assertGreater(len(edition["industries"]), 300)
        totals = json.loads((folder / "totals.json").read_text())
        self.assertEqual(set(totals),set(areas))
        mix = json.loads((folder / "mix/5915002.json").read_text())
        self.assertEqual(mix["total"],totals["5915002"][0])
        self.assertEqual(mix["counts"]["8111"],json.loads((folder/"8111.json").read_text())["5915002"][0])
        self.assertFalse(list(folder.glob("*.gz")))
        for area, (name, dguid) in areas.items():
            self.assertTrue(name.strip(), area)
            kind = "S0503" if len(area) == 3 else "A0005"
            self.assertRegex(dguid, rf"^\d{{4}}{kind}{area}$")
        for code in edition["industries"]:
            rows = json.loads((folder / (code + ".json")).read_text())
            self.assertTrue(rows, code)
            self.assertFalse(rows.keys() - areas.keys(), code)
            for area, cells in rows.items():
                self.assertEqual(len(cells), len(BANDS), (code, area))
                self.assertTrue(all(x is None or type(x) is int and x >= 0 for x in cells), (code, area))

    def test_nonmatching_and_older_tables_do_not_override_latest(self):
        fixtures=[{"cubeTitleEn":PREFIX+"June 2026","productId":33101176,"releaseTime":"2026-08-14T00:00:00Z"},
                  {"cubeTitleEn":PREFIX+"December 2026","productId":33109999,"releaseTime":"2027-02-19T00:00:00Z"},
                  {"cubeTitleEn":PREFIX.replace("with employees","without employees")+"June 2027","productId":33100001,"releaseTime":"2027-08-01"}]
        self.assertEqual(discover(fixtures)["id"],"33109999")
        self.assertEqual(discover(fixtures,"2026-06")["id"],"33101176")
        with self.assertRaises(ValueError): discover(fixtures,"2020-12")
        with self.assertRaises(ValueError): discover([])

    def test_custom_counts_stay_out_of_comparisons(self):
        from pages import employer_unit
        with self.assertRaisesRegex(ValueError, "counting unit"):
            employer_unit({"title":"June 2020 dissemination area establishments", "bands":BANDS})
        page=(self.dist/"index.html").read_text()
        for detail in ('id="counting-units"', 'Req3756.ivt', 'Exclude the indeterminate',
                       'pid=3310002501', 'pid=3310026901', 'statistical establishments',
                       '10.5683/SP3/WH3WPN">December 2011 census subdivision file',
                       '10.5683/SP/FLLHOV">June 2020 dissemination area file'):
            self.assertIn(detail,page)

    def test_historical_tables_and_original_geography_ids(self):
        data=self.dist/"data"
        entries=json.loads((data/"editions.json").read_text())["editions"]
        periods=[e["period"] for e in entries]
        self.assertEqual(periods,sorted(periods,reverse=True))
        self.assertTrue({f"{y}-{m}" for y in range(2020,2026) for m in ("06","12")} <= set(periods))
        page=(self.dist/"index.html").read_text()
        for ed in entries:
            folder=data/ed["id"]
            self.assertEqual(ed["count_unit"],"Statistical locations with employees")
            self.assertIn("pid="+ed["id"]+"01",page)
            self.assertEqual(len(json.loads((folder/"bases.json").read_text())),ed["geographies"])
            self.assertFalse((folder/"snapshot.json.gz").exists())
            self.assertTrue((folder/"mix/5915001.json").exists())
            self.assertTrue(all((folder/(code+".json")).exists() for code in ed["industries"]))
        self.assertEqual(json.loads((data/"33100269/7225.json").read_text())["5915001"][0],244)
        self.assertEqual(json.loads((data/"33100576/geographies.json").read_text())["1001113"],["Trepassey","202100051001113"])
    def test_size_bands_are_locations_and_total_not_a_band(self):
        self.assertEqual(BANDS[0],"Total, with employees")
        self.assertIn("500 plus employees",BANDS[1:])
