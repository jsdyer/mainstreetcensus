"""Review a local Business Bench build and save only exact industry links."""
import csv
from html import unescape
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://coolcode.ca/businessbench/"


def matches(edition, directory):
    # June 2022 and earlier use the previous NAICS classification.
    if edition["period"] < "2022-12":
        return {}
    return {code: BASE + "records/" + code + "/#by-revenue"
            for code, name in edition["industries"].items()
            if re.fullmatch("[0-9]{4}", code) and name and directory.get(code) == name}


def collect(bench, edition):
    result = {}
    with (bench / "data/benchmarks.csv").open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            code, name = row["naics"], row["industry"]
            if (row["geography"] != "Canada" or not re.fullmatch("[0-9]{4}", code)
                    or edition["industries"].get(code) != name):
                continue
            page = (bench / "records" / code / "index.html").read_text(encoding="utf-8")
            title = re.search(r'<h1[^>]*>([^<]+)</h1>', page)
            if (code in result or not title or unescape(title[1]) != name
                    or f'rel="canonical" href="{BASE}records/{code}/"' not in page
                    or '<section id="by-revenue"' not in page or 'id="size-empty" hidden' not in page):
                raise ValueError(f"Review Business Bench profile {code} before updating the links")
            result[code] = name
    if not result:
        raise ValueError("No matching industry profiles")
    return result


if __name__ == "__main__":
    web = ROOT / "web"
    latest = json.loads((web / "data/editions.json").read_text())["editions"][0]
    directory = collect(Path(sys.argv[1]), latest)
    (web / "benchmarks.json").write_text(
        json.dumps(directory, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Checked {len(directory)} matching profiles for {latest['label']}")
