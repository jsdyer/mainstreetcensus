"""Peer denominators and separate provincial counts. No approximate joins."""
import csv
import hashlib
import io
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
NAICS = "North American Industry Classification System (NAICS)"
PROVINCES = dict(zip("10 11 12 13 24 35 46 47 48 59 60 61 62".split(),
                     ("Newfoundland and Labrador","Prince Edward Island","Nova Scotia",
                      "New Brunswick","Quebec","Ontario","Manitoba","Saskatchewan",
                      "Alberta","British Columbia","Yukon","Northwest Territories","Nunavut")))
# Fixed publisher tables for the two census geographies used by the employer cubes.
POPULATION = {"17100142": ("2016","A0005"), "17100135": ("2016","S0503"),
              "17100155": ("2021","A0005"), "17100148": ("2021","S0503")}


def ensure(condition, message):
    if not condition:
        raise ValueError("Context tables: "+message)


def rows(raw, source):
    pid=source["id"]
    with ZipFile(io.BytesIO(raw)) as z:
        ensure(sum(f.file_size for f in z.infolist()) < 430_000_000, "unexpected archive size")
        with z.open(pid+"_MetaData.csv") as f:
            meta=csv.reader(io.TextIOWrapper(f,encoding="utf-8-sig"))
            next(meta)
            identity=next(meta)
            ensure(identity[:2]==[source["title"],pid],"publisher product changed")
        with z.open(pid+".csv") as f:
            stream=csv.reader(io.TextIOWrapper(f,encoding="utf-8-sig",newline=""),strict=True)
            fields=next(stream)
            ensure(len(set(fields))==len(fields),"duplicate heading")
            yield fields
            for r in stream:
                ensure(len(r)==len(fields),"malformed CSV row")
                yield r


def integer(r, at, uom):
    ensure(r[at["UOM"]]==uom and r[at["SCALAR_FACTOR"]]=="units" and
           r[at["DECIMALS"]]=="0", "units or precision changed")
    if r[at["VALUE"]]=="" and r[at["STATUS"]] in ("..","x","..."):
        return None
    ensure(not r[at["STATUS"]] and re.fullmatch("[0-9]+",r[at["VALUE"]]),"invalid observation")
    return int(r[at["VALUE"]])


def population(raw, source, years):
    version,kind=POPULATION[source["id"]]
    stream=rows(raw,source)
    at={name:i for i,name in enumerate(next(stream))}
    years=set(years)
    pattern=re.compile(version+kind+("[0-9]{7}" if kind=="A0005" else "[0-9]{3}"))
    result, seen={},set()
    for r in stream:
        year=r[at["REF_DATE"]]
        if year not in years:
            continue
        dguid=r[at["DGUID"]]
        if not pattern.fullmatch(dguid):
            continue
        if kind=="S0503":
            if r[at["Age group"]]!="All ages":
                continue
            if (r[at["Sex"]]!="Both sexes" if version=="2016" else r[at["Gender"]]!="Total - gender"):
                continue
        ensure((year,dguid) not in seen,"duplicate July population")
        seen.add((year,dguid))
        val=integer(r,at,"Persons")
        if val is not None:
            result.setdefault(year,{})[dguid]=val
    # Compare full annual coverage in each class, including small municipalities.
    required={y for y in years if int(y)<=int(source["release"][:4])-1}
    ensure(required<=set(result),"missing population year")
    for annual in result.values():
        ensure(len(annual)>=(4900 if kind=="A0005" else 35),f"partial population file {source['id']} {len(annual)}")
    return result


def provincial(raw, source, ed):
    stream=rows(raw,source)
    at={name:i for i,name in enumerate(next(stream))}
    result={k:{} for k in PROVINCES}
    expected=ed["period"][:4]+("-01" if ed["period"].endswith("-06") else "-07")
    seen=set()
    for r in stream:
        if r[at["GEO"]]=="Canada":
            continue
        dguid=r[at["DGUID"]]
        province=dguid[-2:]
        ensure(re.fullmatch(r"(2016|2021)A0002[0-9]{2}",dguid)
               and PROVINCES.get(province)==r[at["GEO"]],"unknown province")
        ensure(r[at["REF_DATE"]]==expected,"period differs from publication")
        label,_,code=r[at[NAICS]].rpartition(" [")
        code=code.removesuffix("]")
        if code!="1" and not re.fullmatch("[0-9]{4}",code):
            continue
        ensure((province,code) not in seen,"duplicate provincial reading")
        seen.add((province,code))
        if label!=("Total, all industries" if code=="1" else ed["industries"].get(code)):
            continue
        value=integer(r,at,"Number")
        if value is not None:
            result[province][code]=value
    return {"product":source["id"],"period":ed["period"],"areas":result}


def validate(doc, editions, prior=None):
    ensure(doc["schema"]==1 and datetime.fromisoformat(doc["checked"]).tzinfo is not None,"invalid check time")
    ensure(set(doc["province"])=={e["id"] for e in editions},"edition set changed")
    expected_sources=set(POPULATION)
    total=0
    for ed in editions:
        pack=doc["province"][ed["id"]]
        expected_sources.add(pack["product"])
        ensure(pack["period"]==ed["period"] and set(pack["areas"])==set(PROVINCES),"wrong coverage")
        ensure(doc["sources"][pack["product"]]["title"]=="Canadian Business Counts, without employees, "+ed["label"],
               "wrong provincial publication")
        for cells in pack["areas"].values():
            ensure("1" in cells and cells["1"]>0 and len(cells)>=35 and
                   all(type(v) is int and 0<=v<=cells["1"] and (c=="1" or c in ed["industries"]) for c,v in cells.items()),
                   "invalid provincial industry or count")
            total+=len(cells)-1
        prov=pack["areas"]
        ensure(len(set().union(*(set(v) for v in prov.values())))>=len(ed["industries"])-2,"missing industries")
    ensure(set(doc["sources"])==expected_sources,"unexpected source list")
    for pid,r in doc["sources"].items():
        ensure(r["id"]==pid and re.fullmatch("[a-f0-9]{64}",r["sha256"]),"damaged source identity")
    for year,items in doc["population"].items():
        ensure(re.fullmatch(r"20[0-9]{2}",year) and all(
            type(v) is int and v>=0 and re.fullmatch(r"(2016|2021)(A0005[0-9]{7}|S0503[0-9]{3})",k)
            for k,v in items.items()),"invalid population denominator")
        ensure(len(items)>=4935,"incomplete population")
        total+=len(items)
    ensure(set(doc["population"])>={str(y) for y in range(2020,2026)},"missing population coverage")
    ensure(doc["count"]==total,"incorrect number of observations")
    if prior:
        for key,s in prior["sources"].items():
            ensure(key in doc["sources"] and doc["sources"][key]["release"]>=s["release"],"source regression")
        for year,items in prior["population"].items():
            ensure(set(items)<=set(doc["population"].get(year,{})),"population loss requires review")
        for edition,pack in prior["province"].items():
            for area,cells in pack["areas"].items():
                ensure(set(cells)<=set(doc["province"][edition]["areas"][area]),"provincial coverage loss")
    return doc


def collect(catalogue, entries, download, prior=None):
    sources={}
    by_id={str(r["productId"]):r for r in catalogue}
    def load(pid):
        row=by_id[pid]
        raw=download(pid)
        source=dict(id=pid,title=row["cubeTitleEn"], release=row["releaseTime"][:10],
                    sha256=hashlib.sha256(raw).hexdigest())
        sources[pid]=source
        return raw,source
    province={}
    for e in entries:
        products=[str(r["productId"]) for r in catalogue if r["cubeTitleEn"]=="Canadian Business Counts, without employees, "+e["label"]]
        ensure(len(products)==1 and re.fullmatch("33[0-9]{6}",products[0]),"missing paired provincial table")
        province[e["id"]]=provincial(*load(products[0]),e)
    pop={}
    for pid,(version,kind) in POPULATION.items():
        years={e["period"][:4] for e in entries if ("2016" if e["period"]<"2022-06" else "2021")==version}
        raw,source=load(pid)
        ensure("Population estimates, July 1" in source["title"] and version+" boundaries" in source["title"],"population unit changed")
        for y,table in population(raw,source,years).items():
            annual=pop.setdefault(y,{})
            ensure(not annual.keys() & table.keys(),"ambiguous population key")
            annual.update(table)
    count=sum(len(values) for values in pop.values())+sum(len(v)-1 for ed in province.values() for v in ed["areas"].values())
    stamp=datetime.now(timezone.utc).isoformat(timespec="seconds")
    return validate(dict(schema=1,checked=stamp,count=count,population=pop,province=province,sources=sources),entries,prior)


if __name__=="__main__":
    import argparse
    from refresh import fetch, CATALOGUE, write
    parser=argparse.ArgumentParser()
    parser.add_argument("--replay",type=Path)
    replay=parser.parse_args().replay
    folder=ROOT/"web/data"
    path=folder/"context.json"
    entries=json.loads((folder/"editions.json").read_text())["editions"]
    cubes=json.loads((replay/"wds.json").read_bytes() if replay else fetch(CATALOGUE,32_000_000))
    def get(pid):
        return (replay/(pid+".zip")).read_bytes() if replay else fetch(
            f"https://www150.statcan.gc.ca/n1/tbl/csv/{pid}-eng.zip",55_000_000)
    context=collect(cubes,entries,get,json.loads(path.read_text()) if path.exists() else None)
    write(path.with_suffix(".tmp"),context)
    path.with_suffix(".tmp").replace(path)
    print("Validated population and provincial observations",context["count"])
