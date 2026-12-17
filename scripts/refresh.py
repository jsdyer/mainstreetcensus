"""Find the latest semiannual employer-location cube and retain a bounded industry extract."""
import argparse
import csv
import gzip
from datetime import datetime, timezone
from io import BytesIO, TextIOWrapper
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
CATALOGUE = "https://www150.statcan.gc.ca/t1/wds/rest/getAllCubesListLite"
PREFIX = "Canadian Business Counts, with employees, census metropolitan areas and census subdivisions, "
TITLE = re.compile(re.escape(PREFIX) + r"(June|December) (20\d{2})", re.I)
BANDS = ["Total, with employees", "1 to 4 employees", "5 to 9 employees", "10 to 19 employees",
         "20 to 49 employees", "50 to 99 employees", "100 to 199 employees", "200 to 499 employees", "500 plus employees"]
PROVINCES = dict(zip("10 11 12 13 24 35 46 47 48 59 60 61 62".split(),
                     "NL PE NS NB QC ON MB SK AB BC YT NT NU".split()))
NAICS = "North American Industry Classification System (NAICS)"


def fetch(url, limit):
    req = Request(url, headers={"User-Agent": "CoolCode Main Street Census (+https://coolcode.ca/mainstreetcensus/)"})
    with urlopen(req, timeout=120) as res:
        data = res.read(limit + 1)
    if not data or len(data) > limit:
        raise ValueError("Empty or unexpectedly large Statistics Canada response")
    return data


def discover(cubes, requested=None):
    editions = []
    for cube in cubes:
        title = cube.get("cubeTitleEn", "")
        match = TITLE.fullmatch(title)
        if not match:
            continue
        month, year = match.groups()
        period = year + ("-06" if month.lower() == "june" else "-12")
        product_id = str(cube["productId"])
        if not re.fullmatch(r"33\d{6}", product_id):
            raise ValueError("Unexpected table identifier")
        editions.append({"id": product_id, "period": period, "label": month.title()+" "+year,
                         "release": cube["releaseTime"][:10], "title": title})
    if not editions:
        raise ValueError("No matching local employer location table in the publisher catalogue")
    if requested:
        editions = [item for item in editions if item["period"] == requested]
        if not editions:
            raise ValueError("No matching edition for "+requested)
    return max(editions, key=lambda e: (e["period"], e["release"], e["id"]))


def write(path, obj):
    path.write_text(json.dumps(obj, separators=(",", ":"), ensure_ascii=False)+"\n", encoding="utf-8")


def extract(archive, edition, config, target):
    product = edition["id"]
    labels, geo, counts = {}, {}, {code:{} for code in config["industries"]}
    legacy_codes = {}
    with ZipFile(archive) as z:
        if sum(i.file_size for i in z.infolist()) > 512_000_000:
            raise ValueError("Unexpected uncompressed cube size")
        with z.open(product+"_MetaData.csv") as source:
            metadata = csv.reader(TextIOWrapper(source, encoding="utf-8-sig"))
            next(metadata)
            identity = next(metadata)
            if identity[:2] != [edition["title"], product]:
                raise ValueError("Table identity differs from the catalogue")
            if product == "33100576":
                # June 2022 omits A in some subdivision DGUIDs. Verify against
                # the same table's geography member before using the numeric code.
                for meta in metadata:
                    if len(meta) >= 4 and meta[0] == "1" and re.fullmatch(r"\[\d{7}\]", meta[2]):
                        legacy_codes[meta[3]] = (meta[1], meta[2][1:-1])
        with z.open(product+".csv") as source:
            rows = csv.reader(TextIOWrapper(source, encoding="utf-8-sig", newline=""))
            fields = next(rows)
            i_geo,i_name,i_group,i_band,i_value,i_status,i_unit,i_scalar = map(fields.index,(
                "DGUID","GEO",NAICS,"Employment size","VALUE","STATUS","UOM","SCALAR_FACTOR"))
            band_ids = {name:i for i,name in enumerate(BANDS)}
            coordinate = fields.index("COORDINATE") if legacy_codes else None
            geo_codes = {}
            for row in rows:
                group = row[i_group]
                code = group.rpartition("[")[2].removesuffix("]")
                if config.get("all_four_digit") and re.fullmatch(r"\d{4}", code):
                    counts.setdefault(code, {})
                if code not in counts and code != "1":
                    continue
                if row[i_unit] != "Number" or row[i_scalar] != "units":
                    raise ValueError("Location unit changed")
                dguid = row[i_geo]
                if dguid not in geo_codes:
                    match = re.fullmatch(r"\d{4}(?:A0005(\d{7})|S0503(\d{3}))", dguid)
                    if match:
                        area = match[1] or match[2]
                    elif legacy_codes and re.fullmatch(r"20210005\d{7}", dguid):
                        area = dguid[-7:]
                        if legacy_codes.get(row[coordinate].split(".")[0]) != (row[i_name], area):
                            raise ValueError("Subdivision differs from June 2022 metadata: "+dguid)
                    else:
                        raise ValueError("Unknown boundary type: "+dguid)
                    geo_codes[dguid] = area
                    if area in geo:
                        raise ValueError("Ambiguous area identifier")
                    geo[area] = [config["names"].get(area,row[i_name]), dguid]
                area = geo_codes[dguid]
                counts.setdefault(code, {})
                label = group.rpartition(" [")[0]
                if labels.setdefault(code,label) != label:
                    raise ValueError("Industry classification label changed inside one cube")
                band = band_ids[row[i_band]]
                series = counts[code].setdefault(area,[None]*len(BANDS))
                if series[band] is not None:
                    raise ValueError("Duplicate published cell")
                value = row[i_value]
                if value and (row[i_status] or not re.fullmatch(r"\d+",value)):
                    raise ValueError("Unrecognized numeric status in employer count")
                series[band] = int(value) if value else None
    if set(labels) != set(counts) or not geo:
        raise ValueError("Missing configured industry or geography coverage")
    for example in config["comparisons"]:
        group = counts[example["industry"]]
        if any(area not in group or group[area][0] is None for area in (example["a"],example["b"])):
            raise ValueError("Missing featured published employer-location total")
    target.mkdir()
    write(target/"geographies.json",geo)
    # Keep old JSON paths and add compact deterministic sector archives for the build.
    extra = {}
    if "1" in counts:
        write(target/"totals.json", counts.pop("1"))
        del labels["1"]
    elif config.get("all_four_digit"):
        raise ValueError("Missing all-industry denominator")
    for code, records in counts.items():
        if code in config["industries"]:
            write(target/(code+".json"), records)
        else:
            extra.setdefault(code[:2], {})[code] = records
    for sector, groups in extra.items():
        raw = json.dumps(groups, separators=(",", ":")).encode()
        (target/("groups-"+sector+".json.gz")).write_bytes(gzip.compress(raw, mtime=0))
    return {**edition, "industries": labels, "geographies":len(geo), "bands":BANDS,
            "provinces":PROVINCES, "aliases":config.get("aliases",{}), "comparisons":config["comparisons"], "featured_areas":config["featured_areas"]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--backfill", metavar="YYYY-MM", help="Import one older edition without changing the latest check time")
    parser.add_argument("--catalogue",type=Path,help="Replay a saved official WDS catalogue")
    parser.add_argument("--zip",type=Path,help="Replay the matching official English table export")
    parser.add_argument("--context-dir",type=Path,help="Replay matching Statistics Canada population and provincial ZIPs")
    args = parser.parse_args()
    config = json.loads((ROOT/"sources.json").read_text())
    catalogue = args.catalogue.read_bytes() if args.catalogue else fetch(CATALOGUE,32_000_000)
    edition = discover(json.loads(catalogue), args.backfill)
    data = ROOT/"web/data"
    data.mkdir(parents=True,exist_ok=True)
    index = data/"editions.json"
    previous = json.loads(index.read_text()) if index.exists() else {"editions":[]}
    if args.backfill:
        if not previous["editions"] or previous["editions"][0]["period"] <= edition["period"]:
            raise ValueError("Backfill requires a period older than the current edition")
        # Discover the historical classification independently. Only the opening
        # comparison is required. Do not apply modern retail aliases to 2017 codes.
        config = dict(config, all_four_digit=True, industries=[], aliases={},
                      comparisons=config["comparisons"][:1], featured_areas=[])
    elif previous["editions"] and previous["editions"][0]["period"] > edition["period"]:
        raise ValueError("Source catalogue regressed to an earlier edition")
    archive = args.zip or BytesIO(fetch(f"https://www150.statcan.gc.ca/n1/tbl/csv/{edition['id']}-eng.zip",100_000_000))
    with TemporaryDirectory(dir=data) as temp:
        stage = Path(temp)/edition["id"]
        entry = extract(archive,edition,config,stage)
        if args.backfill:
            # Store one deterministic compressed snapshot. The offline builder
            # expands it to the usual per-industry and per-place browser requests.
            bundle = {}
            for sector in sorted(stage.glob("groups-*.json.gz")):
                bundle.update(json.loads(gzip.decompress(sector.read_bytes())))
                sector.unlink()
            for name in ("geographies", "totals"):
                path = stage/(name+".json")
                bundle[name] = json.loads(path.read_text())
                path.unlink()
            raw = json.dumps(bundle, separators=(",", ":"), ensure_ascii=False).encode()
            (stage/"snapshot.json.gz").write_bytes(gzip.compress(raw, mtime=0))
            entry["imported_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        entries = [entry]+[item for item in previous["editions"] if item["id"]!=edition["id"]]
        entries.sort(key=lambda item: (item["period"], item["release"], item["id"]), reverse=True)
        checked = previous["checked_at"] if args.backfill else datetime.now(timezone.utc).isoformat(timespec="seconds")
        write(Path(temp)/"editions.json", {"checked_at":checked, "editions":entries})
        context = data/"context.json"
        # Refresh every matching public file as a unit. Never mix a partial
        # context with an otherwise successful employer publication.
        replace_context = args.context_dir or not (args.zip or args.catalogue)
        if replace_context:
            from context_data import collect
            def read_pair(pid):
                if args.context_dir:
                    return (args.context_dir/(pid+".zip")).read_bytes()
                return fetch(f"https://www150.statcan.gc.ca/n1/tbl/csv/{pid}-eng.zip",55_000_000)
            old=json.loads(context.read_text()) if context.exists() else None
            incoming=collect(json.loads(catalogue),entries,read_pair,old)
            write(Path(temp)/"context.json",incoming)
        elif context.exists() and set(json.loads(context.read_text())["province"]) != {e["id"] for e in entries}:
            raise ValueError("A new replay edition also requires --context-dir")
        dest = data/entry["id"]
        if index.exists():
            shutil.copyfile(index,Path(temp)/"previous-index")
        if dest.exists():
            dest.rename(Path(temp)/"previous")
        try:
            stage.rename(dest)
            (Path(temp)/"editions.json").replace(index)
            if replace_context:
                (Path(temp)/"context.json").replace(context)
        except Exception:
            if (Path(temp)/"previous-index").exists():
                (Path(temp)/"previous-index").replace(index)
            else:
                index.unlink(missing_ok=True)
            if dest.exists():
                shutil.rmtree(dest)
            if (Path(temp)/"previous").exists():
                (Path(temp)/"previous").rename(dest)
            raise
    print(f"{entry['label']}: {entry['geographies']} areas and {len(entry['industries'])} industry groups")


if __name__ == "__main__":
    main()
