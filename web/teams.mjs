// The numerator is a published size band, never a residual of other bands.
export function teamView(areas, limit) {
  const rows = areas.map(({name, code, values:[total, small]}) => ({
    name, code, total, small,
    share: total > 0 && small != null ? small / total : null
  }));
  const windows = rows.every(r => r.share != null && r.total <= limit);
  const tie = rows[0].code !== rows[1].code && rows[0].total > 0 && rows[0].total === rows[1].total;
  let insight = "";
  if (tie && rows.every(r => r.small != null) && rows[0].small !== rows[1].small) {
    const [low, high] = [...rows].sort((a,b) => a.small - b.small);
    const region = /, [A-Z]{2}$/;
    const name = low.name.replace(region,"") === high.name.replace(region,"") ? high.name : high.name.replace(region,"");
    const ratio = low.small ? high.small / low.small : null;
    const difference = Number.isInteger(ratio) ? count(ratio)+"× as many" : count(high.small-low.small)+" more";
    insight = name+" has "+difference+" in this size range.";
  }
  return {rows, windows, tie, insight};
}

export function nextTie(examples, {a,b,industry}) {
  const index = examples.findIndex(pair => pair.industry === industry &&
    ((pair.a === a && pair.b === b) || (pair.a === b && pair.b === a)));
  if (!examples.length || (examples.length === 1 && index === 0)) return null;
  return examples[(index + 1) % examples.length];
}

const one = id => document.getElementById(id);
const fmt = new Intl.NumberFormat("en-CA");
const count = n => n == null ? "—" : fmt.format(n);
const item = (tag, text, cls) => {
  const el = document.createElement(tag);
  if (text) el.textContent = text;
  if (cls) el.className = cls;
  return el;
};

function teamRow(row, windows) {
  const line = item("a", null, "team-row");
  line.href = "#team-sizes";
  line.title = "All employee sizes · " + row.code;
  line.append(item("span", row.name), item("strong", count(row.small)+" of "+count(row.total)));
  if (row.share != null) {
    const graphic = item("span", null, windows ? "windows" : "track");
    graphic.setAttribute("aria-hidden","true");
    if (windows) {
      for (let i = 0; i < row.total; i++) graphic.append(item("i", null, i < row.small ? "lit" : ""));
    } else {
      const fill = item("span", null, "bar");
      fill.style.width = row.share * 100 + "%";
      graphic.append(fill);
    }
    line.append(graphic);
  }
  return line;
}

export function paintTeams({record, query}, edition, source, select) {
  const box = one("teams");
  const {rows, windows, tie, insight} = teamView(record.areas, Number(box.dataset.limit));
  one("team-date").textContent = record.label;
  one("team-source").href = source;
  one("team-title").textContent = record.code === "7225" ? "Restaurants & takeout" : record.industry;
  one("team-pair").replaceChildren(...rows.map(r => teamRow(r, windows)));
  one("team-insight").textContent = insight;
  one("team-key").textContent = windows ? "Each window is one location with employees." :
    rows.some(r => r.small == null || r.total == null) ? "A dash means the count is unavailable." :
    "Bars show the share of locations with employees.";
  const permalink = pair => location.pathname + "?" + new URLSearchParams({...pair,edition:edition.id}) + "#teams";
  const next = nextTie(edition.team_examples || [], query);
  const more = one("next-tie");
  more.hidden = !next;
  if (next) {
    more.href = permalink(next);
    more.textContent = tie ? "Another tie →" : "Find a tie →";
    more.onclick = event => {
      if (event.metaKey || event.altKey || event.ctrlKey || event.shiftKey || event.button) return;
      event.preventDefault();
      select(edition, next);
    };
  }
  const message = one("team-clipboard");
  message.replaceChildren();
  const link = one("team-link");
  link.href = permalink(query);
  link.hidden = false;
  link.onclick = async event => {
    if (event.metaKey || event.altKey || event.ctrlKey || event.shiftKey || event.button) return;
    event.preventDefault();
    const value = link.href;
    try {
      await navigator.clipboard.writeText(value);
      if (link.href === value) message.textContent = "Link copied";
    } catch {
      const input = item("input");
      input.readOnly = true;
      input.value = value;
      input.setAttribute("aria-label","Workplace size link");
      message.replaceChildren(input);
      input.select();
    }
  };
  for (const link of box.querySelectorAll('a[href="#team-sizes"]')) {
    link.onclick = () => { one("team-sizes").open = true; };
  }
}
