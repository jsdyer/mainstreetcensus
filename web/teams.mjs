// The numerator is a published size band, never a residual of other bands.
export function teamView(areas, limit, band = 0) {
  const rows = areas.map(({name, code, values}) => {
    const total = values[0], selected = values[band + 1];
    return {name, code, total, selected, share:total > 0 && selected != null ? selected / total : null};
  });
  const windows = rows.every(r => r.share != null && r.total <= limit);
  const tie = rows[0].code !== rows[1].code && rows[0].total > 0 && rows[0].total === rows[1].total;
  let insight = "", reversal = null;
  if (tie && rows.every(r => r.selected != null) && rows[0].selected !== rows[1].selected) {
    const [low, high] = [...rows].sort((a,b) => a.selected - b.selected);
    const region = /, [A-Z]{2}$/;
    const name = low.name.replace(region,"") === high.name.replace(region,"") ? high.name : high.name.replace(region,"");
    const ratio = low.selected ? high.selected / low.selected : null;
    const difference = Number.isInteger(ratio) ? count(ratio)+"× as many" : count(high.selected-low.selected)+" more";
    insight = name+" has "+difference+" in this size range.";
    // Suggest the largest gap going the other way. Skip unavailable pairs.
    // The smaller employee range breaks ties.
    const direction = Math.sign(rows[1].selected - rows[0].selected);
    const [a,b] = areas.map(area => area.values);
    let best = 0;
    for (let i = 1; i < a.length; i++) {
      if (a[i] == null || b[i] == null) continue;
      const gap = direction * (a[i] - b[i]);
      if (gap > best) {
        best = gap;
        reversal = i - 1;
      }
    }
  }
  return {rows, windows, tie, insight, reversal};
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
  line.append(item("span", row.name), item("strong", count(row.selected)+" of "+count(row.total)));
  if (row.share != null) {
    const graphic = item("span", null, windows ? "windows" : "track");
    graphic.setAttribute("aria-hidden","true");
    if (windows) {
      for (let i = 0; i < row.total; i++) graphic.append(item("i", null, i < row.selected ? "lit" : ""));
    } else {
      const fill = item("span", null, "bar");
      fill.style.width = row.share * 100 + "%";
      graphic.append(fill);
    }
    line.append(graphic);
  }
  return line;
}

export function paintTeams({record, query}, edition, source, select, changeBand) {
  const box = one("teams"), picker = one("team-band"), shortcut = one("try-band");
  const message = one("team-clipboard"), link = one("team-link"), more = one("next-tie");
  const permalink = pair => location.pathname + "?" + new URLSearchParams({...pair,edition:edition.id}) + "#teams";
  one("team-date").textContent = record.label;
  one("team-source").href = source;
  one("team-title").textContent = record.code === "7225" ? "Restaurants & takeout" : record.industry;
  const sizes = record.bands.map(label => label.replace(" employees","").replace(" to ","–").replace(" plus","+"));
  picker.replaceChildren(...sizes.map((size,i) => new Option(size, record.bands[i].split(" ")[0])));
  function draw(index) {
    picker.selectedIndex = index;
    const {rows, windows, tie, insight, reversal} = teamView(record.areas, Number(box.dataset.limit), index);
    one("team-pair").replaceChildren(...rows.map(r => teamRow(r, windows)));
    one("team-range").textContent = record.bands[index] + " per location.";
    one("team-insight").textContent = insight;
    one("team-key").textContent = windows ? "Each window is one location with employees." :
      rows.some(r => r.selected == null || r.total == null) ? "A dash means the count is unavailable." :
      "Bars show the share of locations with employees.";
    one("team-evidence").textContent = record.bands[index];
    const table = one("team-sizes");
    table.querySelectorAll("tbody tr").forEach((row,i) => {
      if (i === index) row.setAttribute("aria-current","true");
      else row.removeAttribute("aria-current");
    });
    for (const anchor of box.querySelectorAll('a[href="#team-sizes"]')) {
      anchor.onclick = () => { table.open = true; };
    }
    shortcut.hidden = reversal === null;
    if (reversal !== null) {
      shortcut.textContent = "Try " + sizes[reversal] + " →";
      shortcut.onclick = () => choose(reversal);
    }
    more.textContent = tie ? "Another tie →" : "Find a tie →";
    message.replaceChildren();
    link.href = permalink(query);
  }
  function choose(index) {
    if (index === 0) delete query.band;
    else query.band = picker.options[index].value;
    draw(index);
    changeBand();
  }
  picker.onchange = () => choose(picker.selectedIndex);
  picker.value = query.band || "1";
  draw(Math.max(0, picker.selectedIndex));
  one("team-question").hidden = true;
  one("team-bands").hidden = false;
  const next = nextTie(edition.team_examples || [], query);
  more.hidden = !next;
  if (next) {
    more.href = permalink(next);
    more.onclick = event => {
      if (event.metaKey || event.altKey || event.ctrlKey || event.shiftKey || event.button) return;
      event.preventDefault();
      select(edition, next);
    };
  }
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
}
