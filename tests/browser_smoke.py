"""Exercise the real saved edition, static profiles and an editable comparison."""
from functools import partial
from http.server import SimpleHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import csv
import os
import threading
import json
from tempfile import TemporaryDirectory
from playwright.sync_api import sync_playwright,expect

ROOT=Path(__file__).resolve().parents[1]


def main():
    ed=json.loads((ROOT/"dist/data/editions.json").read_text())["editions"][0]
    rows=json.loads((ROOT/"dist/data"/ed["id"]/"7225.json").read_text())
    with TemporaryDirectory() as folder:
        Path(folder,"mainstreetcensus").symlink_to(ROOT/"dist",target_is_directory=True)
        class Quiet(SimpleHTTPRequestHandler):
            def log_message(self,*args):pass
        server=ThreadingHTTPServer(("127.0.0.1",0),partial(Quiet,directory=folder))
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        url=f"http://127.0.0.1:{server.server_port}/mainstreetcensus/"
        try:
            with sync_playwright() as p:
                br=p.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH") or None,args=["--no-sandbox"])
                pg=br.new_page(viewport={"width":1280,"height":900})
                pg.route("**/assets/tool-metrics.js",lambda route:route.fulfill(body=""))
                pg.goto(url); expect(pg.locator("#compare")).to_be_visible()
                expect(pg.locator("#result")).to_contain_text(f'{rows["5915001"][0]:,}')
                expect(pg.locator("#result .benchmark a")).to_have_attribute("href","https://coolcode.ca/businessbench/records/7225/#by-revenue")
                (ROOT/"browser-checks").mkdir(exist_ok=True)
                expect(pg.locator('.finding:visible')).to_have_count(3)
                pg.screenshot(path=str(ROOT/"browser-checks/desktop.png"))
                pg.set_viewport_size({"width":320,"height":800})
                expect(pg.locator('.finding:visible')).to_have_count(1)
                # The illustrated shops follow the active edition and both boundaries.
                florists=pg.get_by_role("button",name="Florists",exact=True)
                assert pg.locator("#industry").bounding_box()["y"] < 800
                # Labels must clear the illustrated block at narrow viewports.
                assert pg.locator(".street").evaluate("""street => {
                  const r=street.getBoundingClientRect();
                  return Array.from(street.querySelectorAll('span')).every(label =>
                    label.getBoundingClientRect().top >= r.top + r.width * 190 / 660 - 1);
                }""")
                florists.click()
                expect(pg.locator("#industry")).to_have_value("4593")
                expect(florists).to_have_attribute("aria-pressed","true")
                pg.select_option("#edition","33100269")
                expect(florists).to_have_attribute("value","4531")
                florists.click()
                expect(pg.locator("#result h2")).to_have_text("Florists")
                expect(pg.locator("#industry")).to_have_value("4531")
                expect(pg.locator("#result")).to_contain_text("June 2020")
                pg.get_by_role("button",name="Use Langley example").click()
                expect(pg.locator("#industry")).to_have_value("7225")
                first=pg.locator('.finding:visible').inner_text()
                pg.click('#next-findings')
                assert pg.locator('.finding:visible').inner_text()!=first
                assert pg.evaluate('document.documentElement.scrollWidth <= innerWidth')
                from urllib.parse import parse_qs,urlsplit
                choice=parse_qs(urlsplit(pg.locator('.finding:visible').get_attribute('href')).query)['industry'][0]
                pg.locator('.finding:visible').click()
                expect(pg.locator('#industry')).to_have_value(choice)
                pg.goto(url)
                pg.locator('.flip-link').click()
                expect(pg.locator('#order')).to_have_value('flip')
                expect(pg.locator('.mix-row').first).to_be_visible()
                pg.goto(url)
                expect(pg.locator('#compare')).to_be_visible()
                pg.set_viewport_size({"width":390,"height":844})
                pg.get_by_label("First place",exact=True).fill("Halifax Regional Municipality, NS · 1209034")
                pg.get_by_label("Second place",exact=True).fill("Halifax metro area · 205")
                pg.get_by_role("button",name="Compare locations").click()
                expect(pg.locator("#result")).to_contain_text(f'{rows["1209034"][0]:,}')
                pg.get_by_role("button",name="Auto repair").click()
                expect(pg.locator("#result h2")).to_contain_text("Automotive repair")
                expect(pg.locator("#result")).to_contain_text("Halifax metro area")
                expect(pg.locator("#result")).to_contain_text("Halifax Regional Municipality")
                expect(pg.locator(".boundary-warning")).to_contain_text("boundaries may overlap")
                pg.get_by_text("See counts by employee-size band").click()
                expect(pg.locator("#result table tbody tr")).to_have_count(8)
                pg.reload();expect(pg.get_by_label("Second place",exact=True)).to_have_value("Halifax metro area · 205")
                pg.screenshot(path=str(ROOT/"browser-checks/mobile.png"))
                assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth")
                pg.get_by_role("button",name="Use Langley example").click()
                expect(pg.locator("#result")).to_contain_text("Township of Langley")
                pg.select_option("#edition","33100269")
                expect(pg.locator("#result")).to_contain_text("June 2020")
                expect(pg.locator("#result")).to_contain_text("244")
                expect(pg.locator("#coverage")).to_contain_text("469 places")
                expect(pg.locator("#csv")).to_have_attribute("download","business-mix-2020-06.csv")
                assert "edition=33100269" in pg.url
                pg.reload()
                expect(pg.locator("#edition")).to_have_value("33100269")
                expect(pg.locator("#edition-source a")).to_have_attribute("href","https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3310026901")
                pg.goto(url+"?edition=33100269&industry=4592&a=1001113&b=5915002")
                expect(pg.locator("#changed-selection")).to_contain_text("Industry 4592")
                expect(pg.locator("#changed-selection")).to_contain_text("Place 1001113")
                assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth")
                native=br.new_page(viewport={"width":320,"height":720},java_script_enabled=False)
                native.goto(url+"records/halifax-restaurant-locations/")
                expect(native.locator("main")).to_contain_text(f'{rows["205"][0]:,}')
                native.get_by_role("link",name="Explore this industry across Canada").click()
                native.get_by_role("link",name="Halifax metro area",exact=True).click()
                expect(native.locator("h1")).to_contain_text("Halifax metro area")
                assert native.evaluate("document.documentElement.scrollWidth <= innerWidth")
                pg.goto(url)
                pg.get_by_role("link",name="Saskatchewan",exact=True).click()
                region = json.loads((ROOT/"dist/records/region-saskatchewan/rankings.json").read_text())
                pg.get_by_role("combobox", name="Industry", exact=True).select_option("4451")
                pg.get_by_label("Find a community").fill("regina")
                expect(pg.locator("#regional-rows tr").first).to_contain_text("Regina")
                pg.reload()
                expect(pg.get_by_label("Find a community")).to_have_value("regina")
                expect(pg.get_by_role("combobox", name="Industry", exact=True)).to_have_value("4451")
                pg.get_by_label("Find a community").fill("no_such_community")
                expect(pg.locator("#regional-status")).to_have_text("No communities match this selection.")
                pg.get_by_label("Find a community").fill("")
                pg.get_by_role("button", name="Show all matching communities").click()
                expect(pg.locator("#regional-rows tr")).to_have_count(len(region["industries"]["4451"]))
                pg.locator("#regional-rows a").first.click()
                expect(pg.locator("#result")).to_contain_text("Grocery and convenience retailers")
                expect(pg.locator("#result")).to_contain_text(region["areas"][region["industries"]["4451"][0][0]])
                native.goto(url+"records/region-nunavut/")
                expect(native.locator("h1")).to_contain_text("Nunavut")
                expect(native.locator("#regional-rows")).to_contain_text("Iqaluit")
                expect(native.get_by_role("link", name="Download all regional industries and size bands (CSV)")).to_be_visible()
                assert native.evaluate("document.documentElement.scrollWidth <= innerWidth")
                pg.set_viewport_size({"width":320,"height":800})
                pg.goto(url+"?edition=33101176&industry=8111&a=5915002&b=5915001#result")
                expect(pg.locator(".insight strong")).to_have_text("3.46×")
                expect(pg.locator("#result .benchmark a")).to_have_attribute("href","https://coolcode.ca/businessbench/records/8111/#by-revenue")
                expect(pg.locator(".benchmark")).to_contain_text("Canada-wide")
                pg.locator(".concentration summary").click()
                expect(pg.locator(".concentration details")).to_contain_text("60 of 1,233")
                expect(pg.locator(".concentration details")).to_contain_text("(60 ÷ 1,233) ÷ (92 ÷ 6,542) → 3.46×")
                pg.select_option("#order","relative")
                pg.fill("#find","8111")
                expect(pg.locator(".ratio-score")).to_contain_text("3.46×")
                assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth")
                pg.locator(".reverse").click()
                expect(pg.locator(".insight strong")).to_have_text("0.29×")
                expect(pg.locator("#find")).to_have_value("8111")
                expect(pg.locator("#order")).to_have_value("relative")
                expect(pg.locator("#edition")).to_have_value("33101176")
                with pg.expect_download() as saved:
                    pg.locator("#csv").click()
                with saved.value.path().open() as stream:
                    repair = [row for row in csv.DictReader(stream) if row["NAICS"]=="8111"]
                assert len(repair)==2 and repair[0]["Reference DGUID"]==repair[1]["DGUID"]
                assert round(float(repair[0]["Share relative to reference (x)"]),2)==0.29
                pg.goto(url+"?industry=8111&a=5915001&b=5915001&order=relative#result")
                expect(pg.locator(".insight")).to_contain_text("same place")
                expect(pg.locator("#mix-status")).to_contain_text("two different places")
                expect(pg.locator(".reverse")).to_have_count(0)
                pg.goto(url+"?edition=33101176&industry=3255&a=5915002&b=5915001&order=relative&find=3255#result")
                expect(pg.locator(".insight")).to_contain_text("Missing counts stay unknown")
                expect(pg.locator(".ratio-score")).to_have_count(0)
                pg.goto(url+"?edition=33100269&industry=8111&a=5915002&b=5915001#result")
                expect(pg.locator(".insight strong")).to_have_text("3.66×")
                expect(pg.locator(".benchmark")).to_have_count(0)
                pg.goto(url+"?industry=8111&a=5915001&b=5915002#mix")
                expect(pg.locator("#mix")).to_be_visible()
                expect(pg.locator("#industries a").first).to_contain_text("Automotive repair")
                expect(pg.locator("#result")).to_contain_text("The order flips")
                expect(pg.locator("#ranking a").first).to_contain_text("City of Langley")
                pg.fill("#town","Township of Langley")
                expect(pg.locator("#ranking a").first).to_contain_text("Township of Langley")
                pg.select_option("#scope","metro")
                expect(pg.locator("#rank-status")).to_contain_text("No places match")
                pg.fill("#town","")
                pg.select_option("#rank","count")
                pg.select_option("#minimum","0")
                pg.fill("#find","film")
                pg.locator("#industries a").filter(has_text="5121").first.click()
                expect(pg.locator("#result")).to_contain_text("Motion picture")
                expect(pg.locator("#scope")).to_have_value("metro")
                expect(pg.locator("#find")).to_have_value("film")
                pg.locator("#ranking a").first.click()
                expect(pg.locator("#result")).to_contain_text("metro area")
                expect(pg.locator("#result")).to_contain_text("5121")
                with pg.expect_download() as saved:
                    pg.locator("#csv").click()
                assert "Motion picture" in saved.value.path().read_text()
                assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth")
                pg.goto(url+"?edition=33101176&industry=8111&a=5915002&b=5915001#peers")
                expect(pg.locator(".peer-row")).to_have_count(4)
                expect(pg.locator(".peer-summary")).to_contain_text("City of Langley")
                expect(pg.locator("#peers a[href*='businessbench']")).to_have_attribute(
                    "href","https://coolcode.ca/businessbench/records/8111/?area=59&edition=33101176&a=5915002&b=5915001#lease")
                pg.locator(".peer-province summary").click()
                expect(pg.locator(".peer-province tbody tr")).to_have_count(13)
                assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth")
                pg.goto(url+"?edition=33101016&industry=8111&a=5915002&b=5915001&by=residents#peers")
                expect(pg.locator(".peer-row")).to_have_count(4)
                expect(pg.locator(".peer-selected .peer-density")).to_contain_text("July 2025")
                pg.select_option("#peer-region","province")
                expect(pg.locator(".peer-row a")).to_have_count(3)
                assert all(", BC" in a for a in pg.locator(".peer-row a").all_text_contents())
                assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth")
                pg.select_option("#peer-place","b")
                expect(pg.locator(".peer-summary")).to_contain_text("Township of Langley")
                with pg.expect_download() as saved:
                    pg.locator("#peers a[download]").click()
                with open(saved.value.path()) as handle:
                    people=list(csv.DictReader(handle))
                assert people[0]["DGUID"]=="2021A00055915001"
                assert people[0]["Scope"]=="province" and people[0]["Match by"]=="residents"
                pg.reload()
                expect(pg.locator(".peer-summary")).to_contain_text("Township of Langley")
                expect(pg.locator("#peer-region")).to_have_value("province")
                expect(pg.locator("#peer-size")).to_have_value("residents")
                pg.locator(".peer-hits a").first.click()
                expect(pg.locator("#peer-output")).to_contain_text("per 10,000 residents")
                native.goto(url+"records/nova-scotia-fishing/")
                expect(native.locator("main")).to_contain_text("per 1,000")
                br.close()
        finally:
            server.shutdown();thread.join()
if __name__=="__main__":main()
