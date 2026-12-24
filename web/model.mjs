export function areaName(code, geography, edition) {
  const name = geography[code][0];
  return code.length === 3 ? name + " metro area" : name + ", " + (edition.provinces[code.slice(0, 2)] || code.slice(0, 2));
}

export function options(geography, edition) {
  return Object.keys(geography).map(code => ({
    code, label: areaName(code, geography, edition) + " · " + code
  })).sort((a, b) => a.label.localeCompare(b.label, "en-CA"));
}

export function selection(params, edition, geography) {
  const preset = edition.comparisons[0];
  const group = params.get("industry");
  const a = params.get("a"), b = params.get("b");
  return {industry: Object.hasOwn(edition.industries, group) ? group : preset.industry,
    a: Object.hasOwn(geography, a) ? a : preset.a, b: Object.hasOwn(geography, b) ? b : preset.b};
}

export function compare(edition, geography, rows, industry, a, b) {
  return {label: edition.label, industry: edition.industries[industry], code: industry, bands: edition.bands.slice(1),
    areas: [a, b].map(code => ({code, name: areaName(code, geography, edition),
      boundary: code.length === 3 ? "Metro area" : "Census subdivision",
      values: rows[code] || Array(edition.bands.length).fill(null)}))};
}

export const perThousand = (value, total) => value == null || !(total > 0) ? null : 1000 * value / total;
// Both shares use employer locations from the same edition and include
// unclassified locations in their denominators. Never divide rounded labels.
export function concentration(first, reference) {
  return Number.isFinite(first) && first >= 0 && Number.isFinite(reference) && reference > 0
    ? first / reference : null;
}

export function ratioLabel(ratio) {
  if (ratio == null) return "—";
  if (ratio === 0) return "0×";
  if (ratio < 0.01) return "<0.01×";
  const label=ratio.toLocaleString("en-CA", {maximumFractionDigits:2});
  return (label === "1" && ratio !== 1 ? "≈" : "") + label + "×";
}

const fold = text => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
const match = (needle, haystack) => fold(needle).trim().split(/\s+/).every(word => fold(haystack).includes(word));

export function industryMix(edition, places, query, order) {
  return Object.entries(edition.industries).flatMap(([code, name]) => {
    if (!match(query, [name, code, edition.aliases?.[code]].join(" "))) return [];
    const values = places.map(p => p.counts[code] ?? null);
    const shares = values.map((v,i) => perThousand(v,places[i].total));
    const [a,b] = shares;
    const relative = concentration(a,b);
    if (order==="relative" && relative===null) return [];
    const gap = a == null || b == null ? null : Math.abs(a-b);
    if (order==="flip" && (gap===null || (values[0]-values[1])*(a-b)>=0)) return [];
    return [{code,name,values,shares,relative,score:({a,b,gap,relative,flip:gap,countA:values[0],countB:values[1]})[order]}];
  }).sort((a,b) => (b.score ?? -1)-(a.score ?? -1) || a.name.localeCompare(b.name));
}

export function rankPlaces(edition, geo, rows, totals, {scope, minimum, rank, town}) {
  const sorted = Object.entries(rows).flatMap(([code, cells]) => {
    if (scope === "metro" ? code.length !== 3 : code.length !== 7 || (scope !== "local" && !code.startsWith(scope))) return [];
    const total = totals[code], count = cells[0], share = perThousand(count,total);
    const score = rank === "count" ? count : share;
    if (score == null || (minimum > 0 && !(total >= minimum))) return [];
    return [{code,name:areaName(code,geo,edition),count,total,share,score}];
  }).sort((a,b) => b.score-a.score || a.name.localeCompare(b.name) || a.code.localeCompare(b.code));
  let position;
  return sorted.map((r,i) => {
    if (r.score !== sorted[i-1]?.score) position=i+1;
    return {...r,position};
  }).filter(r=>match(town,r.name+" "+r.code));
}

export function comparisonCSV(edition, geo, codes, places) {
  const cell = v => '"' + String(v ?? "").replace(/"/g,'""') + '"';
  const rows = [["Edition","Table","Count unit","Place","DGUID","NAICS","Industry","Locations","All employer locations","Per 1,000",
    "Reference place","Reference DGUID","Share relative to reference (x)"]];
  const reference=areaName(codes[1],geo,edition);
  for (const row of industryMix(edition,places,"","gap")) {
    codes.forEach((code,i) => rows.push([edition.label,edition.id+"01",edition.count_unit,areaName(code,geo,edition),
      geo[code][1],row.code,row.name,row.values[i],places[i].total,row.shares[i],reference,geo[codes[1]][1],
      row.relative===null || codes[0]===codes[1] ? null : i===0 ? row.relative : 1]));
  }
  return rows.map(r=>r.map(cell).join(",")).join("\r\n")+"\r\n";
}
