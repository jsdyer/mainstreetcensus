// Use published values, before any rounding for display. Missing shares do
// not prevent a count comparison, but never determine a share leader.
export function boundaryLabels(areas) {
  const duplicate=areas[0].name===areas[1].name && areas[0].code!==areas[1].code;
  return areas.map(a => duplicate ? {...a,name:a.name+" ("+a.code+")"} : a);
}

export function summaryLine(areas, counts, shares) {
  if (areas[0].code === areas[1].code) return "";
  const names = boundaryLabels(areas).map(area=>area.name);
  const region = names[0].match(/, [A-Z]{2}$/);
  if(region && names[1].endsWith(region[0])) {
    for(const i of [0,1]) names[i]=names[i].slice(0,-region[0].length);
  }
  if (!counts.every(Number.isFinite)) return "A dash marks an unpublished count. It cannot be treated as zero.";
  if (counts.every(n => !n)) return "Both places report zero locations in this industry.";
  const countGap = counts[0] - counts[1], most = countGap > 0 ? 0 : 1;
  const where = i => (/^(City|Township|Town|District|Municipality|Village) of /i.test(names[i]) ? "the " : "")+names[i];
  const delta=Math.abs(countGap);
  const first = countGap === 0 ? "Both places have the same number of locations" :
    (delta===1 ? "There is one more location in " :
      "There are "+delta.toLocaleString("en-CA")+" more locations in ")+where(most);
  if (!shares.every(Number.isFinite)) return first+". A local share needs the total for all industries.";
  const shareGap = shares[0] - shares[1], common = shareGap > 0 ? 0 : 1;
  if (!shareGap) return first+" and the industry makes up the same share of employer locations in each place.";
  if (countGap && most === common) return "This industry has more locations and a larger share of all employer locations in "+where(most)+".";
  return first+", but the industry accounts for a larger share of employer locations in "+where(common)+".";
}

export function nextReversal(flips, code) {
  if (!flips.length) return null;
  const position = flips.findIndex(row => row.code === code);
  const next = flips[(position+1)%flips.length];
  return next.code===code ? null : next;
}
