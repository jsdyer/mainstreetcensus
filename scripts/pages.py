"""Make dated area, industry and comparison pages from one saved official edition."""
import csv
import gzip
import hashlib
from html import escape
import json
from urllib.parse import urlencode
from xml.etree import ElementTree as ET

from refresh import TITLE, BANDS
from search_metadata import add_search_metadata
from benchmark_links import BASE as BENCH, matches as benchmark_matches


def e(value):
    return escape(str(value), quote=True)


def area_name(area, geo, edition):
    name = geo[area][0]
    return f"{name} metro area" if len(area)==3 else f"{name}, {edition['provinces'].get(area[:2],area[:2])}"


def place_tag(area):
    return "Metro area" if len(area)==3 else "Census subdivision"


def amount(value):
    return "—" if value is None else f"{value:,}"


def series(rows, area, entry):
    return rows.get(area, [None]*len(entry["bands"]))


def anchor(url, label):
    return f'<a href="{e(url)}">{e(label)}</a>'


def compare_url(prefix, entry, code, a, b):
    return prefix+"?"+urlencode({"industry":code,"a":a,"b":b,"edition":entry["id"]})


# Order of the opening tour. Other industries remain available in the picker.
TEAM_INDUSTRIES = ("7225", "4451", "8111", "7211", "1141", "6244", "6212", "5415", "8121")
TEAM_MINIMUM = 30
WINDOW_LIMIT = 100


def matched_teams(rows, minimum=TEAM_MINIMUM):
    """Within each exact total, only the lowest and highest counts can win."""
    by_total = {}
    for area, (total, small, *_) in rows.items():
        if (len(area) != 7 or total is None or total < minimum or
                small is None or not 0 <= small <= total):
            continue
        by_total.setdefault(total, []).append((small, area))
    choices = []
    for total, matches in by_total.items():
        low, a = min(matches)
        high, b = max(matches)
        if high > low:
            choices.append(((high-low)/total, total, a, b))
    if choices:
        return max(choices)[2:]
    return None


def team_label(entry, code):
    return "Restaurants & takeout" if code == "7225" else entry["industries"][code]


def team_card(entry, geo, rows, example, source):
    """The very first paint already shows the saved locations, even offline."""
    code = example["industry"]
    places = [example["a"], example["b"]]
    pairs = [series(rows, area, entry)[:2] for area in places]
    windows = all(t and t <= WINDOW_LIMIT and n is not None for t,n in pairs)
    output = []
    for area,(total,small) in zip(places,pairs):
        if windows:
            graphic = '<span class="windows" aria-hidden="true">' + '<i class="lit"></i>'*small + '<i></i>'*(total-small) + '</span>'
        elif total and small is not None:
            graphic = f'<span class="track" aria-hidden="true"><span class="bar" style="width:{100*small/total}%"></span></span>'
        else:
            graphic = ''
        output.append(f'<a class="team-row" href="#team-sizes"><span>{e(area_name(area,geo,entry))}</span>'
                      f'<strong>{amount(small)} of {amount(total)}</strong>{graphic}</a>')
    return (f'<section id="teams" data-limit="{WINDOW_LIMIT}" aria-labelledby="team-title" tabindex="-1">'
            '<div class="team-meta"><span id="team-date">' + e(entry["label"]) + '</span>'
            f'<a id="team-source" href="{e(source)}">Statistics Canada ↗</a></div>'
            f'<h2 id="team-title">{e(team_label(entry, code))}</h2>'
            '<p id="team-question">How many locations have <b>1–4 employees?</b></p>'
            '<div id="team-bands" hidden><label for="team-band">Employees per location</label>'
            '<div><select id="team-band"></select><button type="button" id="try-band" hidden></button></div></div>'
            '<div aria-live="polite" aria-atomic="true"><span class="sr" id="team-range"></span><p id="team-insight"></p>'
            '<div id="team-pair">' + ''.join(output) + '</div></div>'
            '<p id="team-key">' + ('Each window is one location with employees.' if windows else 'All locations shown have employees.') + '</p>'
            '<div class="team-actions"><a href="#team-sizes">All sizes ↓</a>'
            '<a id="team-link" hidden>Copy link</a><a id="next-tie" hidden>Another tie →</a></div>'
            '<div id="team-clipboard" role="status"></div></section>')


def prepare_edition(base, entry):
    """Expand the compact source files and publish small independent place lookups."""
    snapshot = base/"snapshot.json.gz"
    if snapshot.exists():
        saved = json.loads(gzip.decompress(snapshot.read_bytes()))
        if set(saved) != set(entry["industries"]) | {"geographies", "totals"}:
            raise ValueError("Historical snapshot differs from its edition index")
        for name, rows in saved.items():
            if name not in ("geographies", "totals") and not (name.isdigit() and len(name)==4):
                raise ValueError("Invalid historical industry code")
            (base/(name+".json")).write_text(json.dumps(rows, separators=(",", ":"), ensure_ascii=False))
        snapshot.unlink()
    for bundle in base.glob("groups-*.json.gz"):
        for code, records in json.loads(gzip.decompress(bundle.read_bytes())).items():
            if code not in entry["industries"] or (base/(code+".json")).exists():
                raise ValueError("Unknown or duplicate industry "+code)
            (base/(code+".json")).write_text(json.dumps(records, separators=(",", ":")))
        bundle.unlink()
    totals = json.loads((base/"totals.json").read_text()) if (base/"totals.json").exists() else {}
    places = {k:{} for k in json.loads((base/"geographies.json").read_text())}
    folder = base/"mix"
    folder.mkdir()
    ties = {}
    for code in entry["industries"]:
        rows = json.loads((base/(code+".json")).read_text())
        if code in TEAM_INDUSTRIES and entry["bands"][:2] == BANDS[:2]:
            pair = matched_teams(rows)
            if pair:
                ties[code] = {"industry":code, "a":pair[0], "b":pair[1]}
        for area, row in rows.items():
            total = totals.get(area, [None])[0]
            if total is not None and row[0] is not None and row[0] > total:
                raise ValueError("Industry count exceeds the all-industry total")
            places[area][code] = row[0]
    entry["team_examples"] = [ties[code] for code in TEAM_INDUSTRIES if code in ties]
    for area, counts in places.items():
        (folder/(area+".json")).write_text(json.dumps(
            {"total": totals.get(area, [None])[0], "counts": counts}, separators=(",", ":")))
    (base/"bases.json").write_text(json.dumps({k:v[0] for k,v in totals.items()}, separators=(",", ":")))
    return totals


def chart(entry, code, geo, rows, a, b, totals):
    names = [area_name(k,geo,entry) for k in (a,b)]
    values = [series(rows,k,entry) for k in (a,b)]
    maximum = max((v[0] or 0 for v in values),default=0)
    bars = ""
    for pos,(area,name,vals) in enumerate(zip((a,b),names,values)):
        count = vals[0]
        width = round(100*(count or 0)/maximum,2) if maximum else 0
        bars += (f'<div class="bar-row"><div class="bar-meta"><span>{e(name)}</span><strong>{amount(count)}</strong></div>'
                 f'<div class="track"><span class="bar b{pos}" style="width:{width}%"></span></div>'
                 f'<small>{place_tag(area)} · {area}</small></div>')
    shares = []
    for area, name, cells in zip((a,b), names, values):
        total = totals.get(area,[None])[0]
        if total and cells[0] is not None:
            shares.append(f'<li>{e(name)} · {amount(cells[0])} of {amount(total)} employer locations '
                          f'(<b>{1000*cells[0]/total:,.1f} per 1,000</b>)</li>')
    if shares:
        bars += '<h3>How common is this industry?</h3><ul>'+''.join(shares)+'</ul>'
    if a != b and len(shares) == 2 and values[1][0] > 0:
        ratio = values[0][0] * totals[b][0] / (values[1][0] * totals[a][0])
        label = f"{ratio:,.2f}".rstrip("0").rstrip(".")
        if 0 < ratio < .01:
            label = "&lt;0.01"
        elif ratio != 1 and label == "1":
            label = "≈1"
        bars += (f'<p>This industry’s share of employer locations in {e(names[0])} is '
                 f'<strong>{label}×</strong> its share in {e(names[1])}.</p>')
    body = "".join(f'<tr><th scope="row">{e(band.replace(" employees",""))}</th><td>{amount(values[0][i])}</td><td>{amount(values[1][i])}</td></tr>'
                   for i,band in enumerate(entry["bands"][1:],1))
    return (f'<p class="eyebrow">{e(entry["label"])} · NAICS {code}</p><h2>{e(entry["industries"][code])}</h2>'
            '<p class="unit">Statistical locations with employees. One establishment can cover several locations.</p>'+bars+
            '<details id="team-sizes"><summary>See counts by employee-size band</summary><table><thead><tr><th>Employees per location</th>'
            +''.join('<th scope="col">'+e(n)+'</th>' for n in names)+'</tr></thead><tbody>'+body+
            '</tbody></table><p class="small">A dash means no published cell. Size bands count locations.</p></details>')


def employer_unit(entry):
    # Only the standard employer-location series feeds comparisons. A matching
    # reference month or set of size bands alone cannot identify the unit.
    unit = "Statistical locations with employees"
    if entry.get("count_unit", unit) != unit or not TITLE.fullmatch(entry["title"]) or entry["bands"] != BANDS:
        raise ValueError("Check the counting unit before adding this source")
    return unit


def unit_guide():
    return (
        '<section class="notes" id="counting-units" tabindex="-1" aria-labelledby="units-heading">'
        '<h2 id="units-heading">Why two counts for the same month can differ</h2>'
        '<p>A retailer might report costs and sales for three stores together. If the register groups them as one '
        'statistical establishment but records each store as its own statistical location, the two counts are one and three. '
        'Even with the same industry and date, you cannot compare those totals directly.</p>'
        '<h3>These standard tables count statistical locations</h3>'
        '<p>For June 2020, the comparison uses '
        +anchor("https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3310026901", "table 33-10-0269-01")+
        ' for metro areas and census subdivisions. The December 2011 national, provincial and territorial '
        +anchor("https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=3310002501", "table 33-10-0025-01")+
        ' also counts locations. It falls outside this archive.</p>'
        '<h3>Two custom files count statistical establishments</h3>'
        '<p>Statistics Canada confirmed on December 23, 2026 that the '
        +anchor("https://doi.org/10.5683/SP/FLLHOV", "June 2020 dissemination area file")+
        ' and the '+anchor("https://doi.org/10.5683/SP3/WH3WPN", "December 2011 census subdivision file")+
        ' (<code>Req3756.ivt</code>) count establishments. In the 2011 file, add the size '
        'bands from 1–4 through 500+ employees to reproduce <strong>Total, with employees</strong>. '
        'Exclude the indeterminate category. This sum still counts establishments.</p>'
        '<p>Neither custom file contributes to the charts or downloads. '
        +anchor("https://www.statcan.gc.ca/en/statistical-programs/document/1105_D16_V4", "Statistics Canada’s Business Register definitions")+
        ' · <a href="#result">Back to the comparison</a></p></section>'
    )


def source_note(entry):
    url="https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid="+entry["id"]+"01"
    return ('<section class="notes"><h2>Reading this edition</h2><p>This edition counts statistical locations with employees. One establishment can span several locations. '
            'Businesses without employees are outside this table. Metro areas include their constituent municipalities, so the two boundaries can overlap. '
            'A dash marks a missing published cell. Employee ranges describe workplace size and cannot give an exact job count.</p>'
            '<p>For each place, divide the industry count by the published total for all industries (including unclassified locations) '
            'and multiply by 1,000. This compares the local business mix. It does not measure businesses per resident, jobs or sales. '
            'Small totals can make a handful of locations stand out.</p><p>Statistics Canada advises against treating successive editions as a time series. '
            'Classification and register changes can affect the counts.</p><p>'
            +anchor(url,"Statistics Canada · "+entry["title"])+' · Released '+e(entry["release"])+'</p></section>')


REGION_NAMES = {
    "NL": "Newfoundland and Labrador", "PE": "Prince Edward Island", "NS": "Nova Scotia",
    "NB": "New Brunswick", "QC": "Quebec", "ON": "Ontario", "MB": "Manitoba",
    "SK": "Saskatchewan", "AB": "Alberta", "BC": "British Columbia", "YT": "Yukon",
    "NT": "Northwest Territories", "NU": "Nunavut",
}


def region_route(name):
    return "region-" + name.lower().replace(" ", "-") + "/"


def write_region(stage, save, name, areas, entry, groups):
    route = "records/" + region_route(name)
    folder = stage / route
    folder.mkdir(parents=True, exist_ok=True)
    rankings = {}
    csv_name = "employer-locations-" + entry["period"] + ".csv"
    with (folder / csv_name).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["edition", "table_id", "province_or_territory", "csd_code", "community",
                         "naics", "industry", *entry["bands"], "count_unit"])
        for industry, records in groups.items():
            ranked = [(code, records[code][0]) for code in areas
                      if code in records and records[code][0] is not None]
            ranked.sort(key=lambda row: (-row[1], areas[row[0]].casefold(), row[0]))
            rankings[industry] = ranked
            for code, _ in ranked:
                writer.writerow([entry["label"], entry["id"], name, code, areas[code],
                                 industry, entry["industries"][industry], *records[code], entry["count_unit"]])

    (folder / "rankings.json").write_text(json.dumps(
        {"areas": areas, "industries": rankings}, ensure_ascii=False, separators=(",", ":")))
    default = entry["comparisons"][0]["industry"]
    ranked = rankings[default]
    sector = entry["industries"][default]
    title = f"{name} business locations by community and industry"
    desc = (f"Compare employer locations across {len(areas):,} census subdivisions in {name} "
            f"in {entry['label']}. Browse {len(groups)} industries or download local employee-size counts.")
    options = "".join(f'<option value="{e(code)}"'+(" selected" if code == default else "")+
                      f'>{e(label)} ({e(code)})</option>'
                      for code, label in sorted(entry["industries"].items(), key=lambda item: item[1]))
    rows = []
    for position, (code, count) in enumerate(ranked[:20]):
        peer = ranked[0 if position else 1][0] if len(ranked) > 1 else None
        change = (anchor(compare_url("../../", entry, default, code, peer), "Compare")
                  if peer else "—")
        rows.append(f'<tr><th scope="row">{e(areas[code])}<small class="geo-code">{code}</small>'
                    f'</th><td>{amount(count)}</td><td>{change}</td></tr>')
    summary = f"Showing {len(rows):,} of {len(ranked):,} communities with a published count."
    body = (f'<p class="eyebrow">{e(entry["label"])} · Canadian Business Counts</p><h1>{e(title)}</h1>'
            f'<p>{e(desc)} Each row is a single census subdivision. A chain with several workplaces '
            'can contribute several locations.</p>'
            f'<div id="regional-view" data-edition="{e(entry["id"])}">'
            '<div class="fields" id="regional-controls" hidden><label>Industry'
            f'<select id="regional-industry">{options}</select></label><label>Find a community'
            '<input id="regional-search" type="search" placeholder="Name or subdivision code"></label></div>'
            f'<h2 id="regional-heading">{e(sector)}</h2><p id="regional-status" role="status">{summary}</p>'
            '<table><thead><tr><th>Community</th><th>Employer locations</th><th>Size bands</th></tr></thead>'
            f'<tbody id="regional-rows">{"".join(rows)}</tbody></table>'
            '<button id="regional-more" type="button" hidden>Show all matching communities</button></div>'
            '<p class="small">Counts are ordered from highest to lowest. Only communities with a '
            'published industry total appear. Compare opens employee-size bands alongside another '
            'community in the same region. Metro areas are excluded to avoid overlapping boundaries.</p>'
            '<p>'+anchor(csv_name, "Download all regional industries and size bands (CSV)")+
            '. Blank size-band cells have no published count.</p><p>'+
            anchor("../#regions", "Browse other provinces and territories")+'</p>'+source_note(entry))
    save(route, title, desc, body, script="region.mjs")


# Editorial choices of industries only. Places and values follow the newest edition.
FEATURED_INDUSTRIES = [
    ("1141", "Fishing"), ("5121", "Film and video"), ("7225", "Restaurants and takeout"),
    ("7211", "Traveller accommodation"), ("8111", "Auto repair"), ("1113", "Fruit and tree nuts"),
    ("5132", "Software publishers"), ("6244", "Child care"), ("4411", "Auto dealers"),
    ("6212", "Dentists"), ("1114", "Greenhouses and nurseries"), ("4853", "Taxis and limousines"),
]


def highlights(entry, geo, groups, totals):
    """Compare the share leader with the count leader, or the next share if they coincide."""
    cards = []
    for code, label in FEATURED_INDUSTRIES:
        rows = [(key, cells[0], totals[key][0]) for key, cells in groups.get(code, {}).items()
                if len(key) == 7 and (totals.get(key, [0])[0] or 0) >= 500 and cells[0] is not None]
        if len(rows) < 2:
            continue
        rows.sort(key=lambda r: (-r[1]/r[2], area_name(r[0], geo, entry), r[0]))
        a, n, total = rows[0]
        if not n:
            continue
        largest = max(rows, key=lambda r:r[1])
        b = (rows[1] if largest[0] == a else largest)[0]
        href = compare_url("./", entry, code, a, b) + "#result"
        share = n / total * 100
        cards.append(f'<a class="finding" title="{e(entry["industries"][code])}" href="{e(href)}"><span>{e(label)}</span>'
                     f'<strong>{e(area_name(a, geo, entry))}</strong><b>{share:.1f}%</b>'
                     f'<small>{amount(n)} of {amount(total)} employer locations</small>'
                     f'<span class="fraction" aria-hidden="true"><i style="width:{share:.5f}%"></i></span>'
                     f'<u>Compare with {e(area_name(b, geo, entry))} →</u></a>')
    if not cards:
        return ""
    return ('<section id="highlights" aria-labelledby="standouts"><div class="form-head">'
            '<h2 id="standouts">Where does each industry have its biggest share?</h2>'
            '<button id="next-findings" type="button" hidden>More industries ↻</button></div>'
            f'<p class="small">{e(entry["label"])} · Among census subdivisions with at least 500 employer '
            'locations and a published count for that industry. Each percentage is the industry’s share of local employer locations. '
            'Ties show one place.</p><div id="findings">' + ''.join(cards) +
            '</div><span class="sr" id="finding-status" role="status"></span></section>')


def write_pages(stage, tool, template):
    data=stage/"data"
    archive=json.loads((data/"editions.json").read_text())
    entry=archive["editions"][0]
    from context_data import validate
    context=validate(json.loads((data/"context.json").read_text()),archive["editions"])
    archive["context_checked"]=context["checked"]
    # The browser and static profiles use the same checked routes. Only the
    # staged index gets navigation metadata. The archived tables stay intact.
    directory=json.loads((stage/"benchmarks.json").read_text(encoding="utf-8"))
    (stage/"benchmarks.json").unlink()
    routes=benchmark_matches(entry,directory)
    archive["benchmark_urls"]=routes
    for saved in archive["editions"]:
        saved["count_unit"]=employer_unit(saved)
        saved["benchmark_codes"]=[k for k in benchmark_matches(saved,directory) if k in routes]
        prepared = prepare_edition(data/saved["id"],saved)
        year=saved["period"][:4]
        areas=json.loads((data/saved["id"]/"geographies.json").read_text())
        if year in context["population"]:
            matches=sum(context["population"][year].get(v[1],0)>0 for v in areas.values())
            # June 2022 omitted the A in some source DGUIDs. These records
            # retain their employer counts but never receive a population join.
            unmatched=sum(1 for code,(_,d) in areas.items() if saved["id"]=="33100576" and d=="20210005"+code)
            if matches<max(1,(len(areas)-unmatched)*0.98):
                raise ValueError(f"Population coverage requires review for {saved['id']}: {matches}/{len(areas)}")
            saved["population_matches"]=matches
        if saved is entry: totals = prepared
    (data/"editions.json").write_text(json.dumps(archive,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
    base=data/entry["id"]
    geo=json.loads((base/"geographies.json").read_text())
    groups={code:json.loads((base/(code+".json")).read_text()) for code in entry["industries"]}
    featured=sorted({k for k in geo if len(k)==3} | (set(entry["featured_areas"]) & geo.keys()),key=lambda a:area_name(a,geo,entry))
    comp=entry["comparisons"]; default=comp[0]
    canonical="https://coolcode.ca"+tool["url"]
    source_url="https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid="+entry["id"]+"01"
    dataset={"@type":"Dataset","@id":source_url+"#dataset","name":entry["title"],"url":source_url,
             "description":(
                 f"Statistics Canada counts statistical locations with employees in {entry['label']} by industry, "
                 "employee size, census metropolitan area and census subdivision. "
                 "A business with several workplaces can contribute more than one location. "
                 "Main Street Census shows selected industries from the table."
             ),
             "temporalCoverage":entry["period"],
             "creator":{"@type":"Organization","name":"Statistics Canada"},"datePublished":entry["release"],
             "license":"https://www.statcan.gc.ca/en/reference/licence"}
    site_root=tool["id"]!="coolcode-tool-template" and tool["source"]=="https://github.com/jsdyer/"+tool["id"]
    paths=[]
    # Keep the new controls, markup and their scripts on one release across caching proxies.
    assets = ["style.css", "app.mjs", "picker.mjs", "picker.css", "street.css", "print.css", "story.mjs", "teams.mjs"]
    version = "?v=" + hashlib.sha256(b"".join((stage/name).read_bytes() for name in assets)).hexdigest()[:12]
    home_head = (f'<link rel="stylesheet" href="./street.css{version}">'
                 f'<link rel="stylesheet" href="./picker.css{version}">'
                 f'<link rel="stylesheet" href="./print.css{version}" media="print">'
                 '<link rel="preload" href="./shops.webp" as="image">'
                 '<link rel="preload" href="./fonts/Bitter_800.woff2" as="font" type="font/woff2" crossorigin>'
                 '<meta name="theme-color" content="#103b3d">')
    def save(route,title,desc,body,script=None):
        prefix="../"*route.count("/") or "./"
        p=stage/route
        p.mkdir(parents=True,exist_ok=True)
        text=template
        values={"PREFIX":prefix, "TITLE":e(title), "TOOL":e(tool["title"]), "DESCRIPTION":e(desc), "BODY":body,
                "VERSION":version, "HOME_HEAD":"" if route else home_head,
                "HOME_ATTR":"" if route else " data-no-coolcode-discovery",
                "SCRIPT":f'<script type="module" src="{prefix}{script}{version}"></script>' if script else "",
                "SOURCE":e(tool["source"]), "ID":e(tool["id"]), "METRICS":'<script defer src="/assets/tool-metrics.js" referrerpolicy="no-referrer"></script>' if site_root else "",
                "ISSUE":anchor("https://coolcode.ca/report/?tool="+tool["id"],"Report an issue") if site_root else ""}
        for key,value in values.items():
            text=text.replace("{{"+key+"}}",value)
        if "{{" in text: raise ValueError("Unresolved build token")
        text=add_search_metadata(text,dict(tool,title=title,description=desc,url=tool["url"]+route),
                                 category="BusinessApplication",datasets=[dataset])
        (p/"index.html").write_text(text,encoding="utf-8")
        if route: paths.append(canonical+route)
    def links(items):
        return '<ul class="directory">'+''.join('<li>'+anchor(href,name)+'</li>' for href,name in items)+'</ul>'
    regions = {}
    for code, (name, _) in geo.items():
        if len(code) == 7:
            region = REGION_NAMES[entry["provinces"][code[:2]]]
            regions.setdefault(region, {})[code] = name
    region_links = [(region_route(name), name) for name in sorted(regions)]
    editions = archive["editions"]
    catalogue = '<details id="edition-list"><summary>Which places and industries does each edition cover?</summary>'
    catalogue += ('<p>Each row links to the original Statistics Canada table. The earliest tables cover fewer communities. '
                  'The census boundaries changed in June 2022. The tables switched from NAICS 2017 to NAICS 2022 in December 2022.</p>'
                  '<table><thead><tr><th scope="col">Source table</th><th scope="col">Places</th><th scope="col">Industries</th></tr></thead><tbody>')
    for saved in editions:
        source = "https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid="+saved["id"]+"01"
        catalogue += ('<tr><th scope="row">'+anchor(source, saved["label"])+'</th>'
                      f'<td>{saved["geographies"]:,}</td><td>{len(saved["industries"]):,}</td></tr>')
    catalogue += '</tbody></table></details>'
    controls = """
<form id="compare" hidden>
  <div class="form-head">
    <h2>Compare two places</h2>
    <div class="edition-field"><label for="edition">Edition</label><select id="edition"></select></div>
  </div>
  <div class="compare-fields">
    <div class="place-field"><label for="area-a">First place</label>
      <input id="area-a" aria-describedby="hint" required autocomplete="off" placeholder="City, town or metro"></div>
    <div class="place-field"><label for="area-b">Second place</label>
      <input id="area-b" aria-describedby="hint" required autocomplete="off" placeholder="City, town or metro"></div>
    <div class="industry-field"><label for="industry">Industry</label><select id="industry"></select></div>
    <button class="submit" type="submit">Compare locations <span aria-hidden="true">→</span></button>
  </div>
  <div class="form-foot">
    <p id="hint">Search by place name or code. Try an industry like coffee, film or daycare.</p>
    <button type="reset" class="quiet">Use Langley example</button>
  </div>
  <span id="feedback" role="status"></span>
</form>"""
    examples = "".join(anchor(compare_url("./",entry,c["industry"],c["a"],c["b"])+"#result",c["short"])
                       for c in comp if c.get("short"))
    explore = """<div id="explore" hidden>
<section id="peers" class="panel" aria-labelledby="peer-title">
<p class="eyebrow" id="peer-edition"></p>
<h2 id="peer-title">How does this place compare?</h2>
<div class="peer-controls">
<label>Focus on<select id="peer-place"></select></label>
<label>Match places by<select id="peer-size"><option value="employers">Employer locations</option><option value="residents">July population</option></select></label>
<label>Look in<select id="peer-region"><option value="all">All of Canada</option><option value="province">Same province or territory</option></select></label>
</div>
<div id="peer-output" role="status">Loading similar places…</div>
</section>
<section id="mix" class="panel"><p class="eyebrow" id="mix-date"></p><h2>What sets these places apart?</h2>
<p>Start with the biggest differences in the local business mix. Pick any industry to see its counts and workplace sizes above.</p>
<div class="fields"><label>Find an industry<input type="search" id="find" placeholder="Try coffee, film, dentists or a code"></label>
<label>Order industries by<select id="order"><option value="gap">Biggest gap per 1,000</option><option value="relative">Share ratio (first ÷ second)</option><option value="flip">Only where count and share disagree</option><option value="a">Highest share in first place</option><option value="b">Highest share in second place</option><option value="countA">Most locations in first place</option><option value="countB">Most locations in second place</option></select></label></div>
<div id="legend" class="legend"></div><p class="small" id="mix-status" role="status"></p>
<div id="industries"></div><button id="more-mix">Show more industries</button> <a id="csv">Download both places (CSV)</a>
</section>
<section id="leaders" class="panel"><p class="eyebrow" id="rank-date"></p><h2>Where is this industry most common?</h2>
<h3 id="rank-title"></h3><p>Choose a place below to compare it with your first selection. Try sorting by raw count to see how the order changes.</p>
<div class="fields"><label>Places to include<select id="scope"><option value="local">Subdivisions across Canada</option><option value="metro">Metro areas only</option></select></label>
<label>Minimum employer locations across all industries<select id="minimum"><option value="0">No minimum</option><option value="100">100</option><option value="500" selected>500</option><option value="1000">1,000</option><option value="5000">5,000</option></select></label>
<label>Rank by<select id="rank"><option value="share">Industry locations per 1,000</option><option value="count">Industry location count</option></select></label>
<label>Filter places<input type="search" id="town" placeholder="Place name or boundary code"></label></div>
<p class="small" id="rank-status" role="status"></p><div id="ranking"></div><button id="more-places">Show more places</button>
<p class="small">Only published values qualify. The minimum helps keep very small places from dominating the list. Remove it to explore smaller communities. Ties share a rank.</p></section></div>"""
    # Each shop selects a real classification from the edition in view.
    shops = (("7225", "Restaurants"), ("4451", "Groceries"), ("4593 4531", "Florists"), ("8111", "Auto repair"))
    street = ('<div class="street" role="group" aria-label="Pick an industry by storefront">'
              + ''.join(f'<button type="button" disabled data-shop="{codes}" aria-controls="teams result">'
                        f'<span>{label}</span></button>' for codes,label in shops) + '</div>')
    opening = (entry["team_examples"] or [default])[0]
    teams = team_card(entry, geo, groups[opening["industry"]], opening, source_url)
    body=('<div class="main-street"><div class="copy">'
          '<p class="eyebrow">Canadian Business Counts</p>'
          '<h1>Main Street <em>Census</em></h1>'
          '<p>Compare business locations with employees in two Canadian communities.</p>'
          f'<p class="reach"><span id="area-count">{len(geo):,} places</span><span id="industry-count">{len(groups):,} industries</span><span>{len(editions)} editions</span></p>'
          '</div>'+teams+controls+street+'</div>'+
          '<nav id="jumps" aria-label="Explore your comparison" hidden>'
          '<a href="#compare" aria-label="Edit places">Edit places</a><a href="#result">Comparison</a><a href="#peers">Similar places</a>'
          '<a href="#mix">All industries</a><a href="#leaders">Rank places</a><a href="#highlights">Highlights</a>'
          '<a href="records/">Browse profiles ↗</a></nav>'
          '<div class="answer"><div class="print-mast">Main Street Census</div>'
          '<p id="changed-selection" role="status" hidden></p>'
          '<section class="comparison" id="result" aria-label="Comparison result" tabindex="-1">'
          '<noscript><p>Changing a comparison requires JavaScript. The chart below always shows the opening example. '
          '<a href="records/">Browse saved profiles</a> or <a href="#counting-units">check the counting units</a> without JavaScript.</p></noscript>'+
          chart(entry,opening["industry"],geo,groups[opening["industry"]],opening["a"],opening["b"],totals)+
          '</section><p id="edition-source" class="small">'+anchor(source_url,"View the "+entry["label"]+" source table")+'</p></div>'
          '<section class="suggestions"><h2>Try a comparison</h2>'
          '<nav class="examples" aria-label="Try a comparison">'+examples+'</nav></section>'
          '<details id="i5"><summary>Washington State · Population and housing along I-5, 1970–2020</summary>'
          '<p>From the Canadian border to Tacoma, compare five counties across six U.S. censuses. '
          'Housing counts include vacant units. These U.S. Census Bureau figures are separate from the Canadian business counts.</p>'
          '<p class="small" id="i5-status" role="status"></p><div id="i5-chart"></div>'
          '<p class="small"><a href="/datadrawer/international/#i5">Open the I-5 chart in Data Drawer</a></p></details>'
          '<div class="edition-info"><details id="scope-info"><summary>About the counts and boundaries</summary>'
          '<p id="coverage" class="small"></p>'
          f'<p>Choose from {len(editions)} editions going back to {e(editions[-1]["label"])}. '
          'Read each edition separately. Changes in coverage and definitions can affect counts.</p>'
          '<p>Place and industry choices appear in your comparison link. Searches use saved Statistics Canada data. '
          '</p></details>'
          +catalogue+'</div>'
          '<div class="policy"><small data-coolcode-commitments>No CoolCode account · No ads · <a href="/about/#our-commitments">How CoolCode works</a></small></div>'
          +explore+highlights(entry,geo,groups,totals)+
          f'<section><h2>Explore local results · {e(entry["label"])}</h2>'+links([("records/"+c["slug"]+"/",c["name"]) for c in comp]+[("records/","All industry and place profiles")])+'</section>'
          +f'<section><h2>Browse communities by province or territory · {e(entry["label"])}</h2>'
          +links([("records/"+path, name) for path, name in region_links])+'</section><div id="edition-note">'+source_note(entry)+'</div>'+unit_guide())
    save("", "Compare Canadian business locations by industry and place",tool["description"],body,script="app.mjs")
    for name, areas in regions.items():
        write_region(stage, save, name, areas, entry, groups)
    for c in comp:
        a,b,code=c["a"],c["b"],c["industry"]
        counts=groups[code]
        desc=(f'{entry["label"]} employer-location counts: {area_name(a,geo,entry)} had {amount(counts[a][0])} '
              f'and {area_name(b,geo,entry)} had {amount(counts[b][0])} in {entry["industries"][code].lower()}.')
        body=(f'<p class="eyebrow">Boundary comparison</p><h1>{e(c["name"])}</h1><p>{e(c["context"])}</p>'
              '<section class="comparison">'+chart(entry,code,geo,counts,a,b,totals)+'</section><p>'
              +anchor(compare_url("../../",entry,code,a,b)+"#result","Explore this comparison and rank places")+' · '
              +anchor("../industry-"+code+"/","Explore this industry across Canada")+'</p>')
        if c["slug"]=="langley-restaurant-locations":
            body+='<p>'+anchor("https://coolcode.ca/field-notes/counting-restaurant-locations-in-langley/", "Field note: counting restaurant locations in the two Langleys")+'</p>'
        if a.startswith("59"):
            body+='<p>'+anchor("https://coolcode.ca/langleytrades/","Look up named Township of Langley business licences")+'</p>'
        if a=="1209034":
            body+='<p>'+anchor("https://coolcode.ca/metroeconomy/cities/205/","Explore Halifax metro employment estimates")+'</p>'
        save("records/"+c["slug"]+"/",c["name"],desc,body+source_note(entry))
    for code,records in groups.items():
        title=entry["industries"][code]+" in Canadian communities"
        desc=f'Compare {entry["label"]} employer-location counts for {entry["industries"][code].lower()} across Canadian metro areas and selected municipalities.'
        lines=[]
        for a in featured:
            value=series(records,a,entry)[0]
            lines.append('<tr><th scope="row">'+anchor("../area-"+a+"/",area_name(a,geo,entry))+'</th><td>'+amount(value)+'</td><td>'+
                         anchor(compare_url("../../",entry,code,a,default["a"] if a!=default["a"] else default["b"]),"Compare")+'</td></tr>')
        benchmark = (anchor(routes[code], "Compare Canadian profit margins by business size in Business Bench")
                     + " · NAICS " + e(code) + ". The financial data have their own reference year."
                     if code in routes else anchor(BENCH,"Search other industries in Business Bench"))
        body=(f'<p class="eyebrow">Industry profile · NAICS {code}</p><h1>{e(title)}</h1><p>{e(desc)} '
              'Use Compare beside any location to change either boundary.</p><table><thead><tr><th>Boundary</th><th>Locations</th><th>Explore</th></tr></thead><tbody>'
              +''.join(lines)+'</tbody></table><p>'+benchmark+'</p>'+source_note(entry))
        save(f"records/industry-{code}/",title,desc,body)
    for path in tool.get("use_cases",[]):
        if canonical+path["path"] not in paths:
            raise ValueError("Missing linked comparison "+path["path"])
    for a in featured:
        name=area_name(a,geo,entry); title=f"Business locations in {name}"
        desc=f'See how many locations with employees Statistics Canada counted in {name} in {entry["label"]} across {len(groups)} selected industries.'
        lines=[]
        for code in sorted(groups,key=lambda k:entry["industries"][k]):
            lines.append('<tr><th scope="row">'+anchor("../industry-"+code+"/",entry["industries"][code])+'</th><td>'+amount(series(groups[code],a,entry)[0])+'</td><td>'+
                         anchor(compare_url("../../",entry,code,a,default["a"] if a!=default["a"] else default["b"]),"Compare")+'</td></tr>')
        body=(f'<p class="eyebrow">{place_tag(a)} · {a}</p><h1>{e(title)}</h1><p>{e(desc)} '
              'This list covers selected industries only.</p><table><thead><tr><th>Industry</th><th>Locations</th><th>Explore</th></tr></thead><tbody>'
              +''.join(lines)+'</tbody></table>')
        if len(a)==7:
            region = REGION_NAMES[entry["provinces"][a[:2]]]
            body += "<p>"+anchor("../"+region_route(region), "Compare communities in "+region)+"</p>"
        if len(a)==3:
            body+='<p>'+anchor("https://coolcode.ca/metroeconomy/","Explore Canadian metro employment estimates")+'</p>'
        save("records/area-"+a+"/",title,desc,body+source_note(entry))
    desc=f'Browse Canadian employer counts for {entry["label"]}, with linked municipality, metro area and industry comparisons.'
    body=('<p class="eyebrow">Result directory</p><h1>Canadian employer locations by place and industry</h1><p>'+e(desc)+
          '</p><h2>Boundary comparisons</h2>'+links([(c["slug"]+"/",c["name"]) for c in comp])+
          '<h2 id="regions">Provinces and territories</h2>'+links(region_links)+
          '<h2>Industries</h2>'+links([("industry-"+k+"/",f'{v} · {k}') for k,v in sorted(entry["industries"].items(),key=lambda kv:kv[1])])+
          f'<h2>Places</h2><p>These profiles cover every published metro area and selected municipalities. The '
          +anchor("../","interactive comparison")+f' includes all {len(geo):,} areas in this edition.</p>'+
          links([("area-"+a+"/",area_name(a,geo,entry)) for a in featured])+source_note(entry))
    save("records/","Canadian employer locations by place and industry",desc,body)
    xml=ET.Element("urlset",xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for path in sorted(paths):
        ET.SubElement(ET.SubElement(xml,"url"),"loc").text=path
    (stage/"sitemap.xml").write_bytes(ET.tostring(xml,encoding="utf-8",xml_declaration=True))
    status={"checked_at":archive["checked_at"],"edition":entry["label"],"source_release":entry["release"],"geographies":len(geo),
            "industry_groups":len(groups),"result_pages":len(paths),"table":source_url}
    (stage/"data/status.json").write_text(json.dumps(status,ensure_ascii=False,indent=2)+"\n")
