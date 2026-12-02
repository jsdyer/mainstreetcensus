const select = document.getElementById("regional-industry");
const search = document.getElementById("regional-search");
const body = document.getElementById("regional-rows");
const status = document.getElementById("regional-status");
const more = document.getElementById("regional-more");
const edition = document.getElementById("regional-view").dataset.edition;
const format = new Intl.NumberFormat("en-CA");
const initialIndustry = select.value;
const fold = text => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

async function start() {
  const response = await fetch("./rankings.json");
  if (!response.ok) throw new Error("Regional data unavailable");
  const {areas, industries} = await response.json();
  const params = new URLSearchParams(location.search);
  if (Object.hasOwn(industries, params.get("industry"))) select.value = params.get("industry");
  search.value = params.get("q") || "";

  function render(showAll = false) {
    const industry = select.value;
    const rankings = industries[industry];
    const query = fold(search.value.trim());
    const matches = query ? rankings.filter(([code]) => fold(areas[code]).includes(query) || code.includes(query)) : rankings;
    const shown = showAll ? matches : matches.slice(0, 20);
    const fragment = document.createDocumentFragment();
    for (const [code, count] of shown) {
      const row = document.createElement("tr");
      const name = document.createElement("th");
      name.scope = "row";
      const id = document.createElement("small");
      id.className = "geo-code";
      id.textContent = code;
      name.append(areas[code], id);
      row.append(name);
      row.insertCell().textContent = format.format(count);
      const action = row.insertCell();
      const peer = rankings[0][0] === code ? rankings[1] : rankings[0];
      if (peer) {
        const link = document.createElement("a");
        link.href = "../../?" + new URLSearchParams({edition, industry, a: code, b: peer[0]});
        link.textContent = "Compare";
        link.setAttribute("aria-label", "Compare " + areas[code] + " with " + areas[peer[0]]);
        action.append(link);
      } else {
        action.textContent = "—";
      }
      fragment.append(row);
    }
    body.replaceChildren(fragment);
    document.getElementById("regional-heading").textContent = select.selectedOptions[0].textContent;
    status.textContent = matches.length
      ? "Showing " + format.format(shown.length) + " of " + format.format(matches.length) + " matching communities with a published count."
      : "No communities match this selection.";
    more.hidden = shown.length === matches.length;
  }
  function change() {
    const url = new URL(location.href);
    if (select.value === initialIndustry) url.searchParams.delete("industry");
    else url.searchParams.set("industry", select.value);
    if (search.value) url.searchParams.set("q", search.value);
    else url.searchParams.delete("q");
    history.replaceState(null, "", url);
    render();
  }
  select.addEventListener("change", change);
  search.addEventListener("input", change);
  more.addEventListener("click", () => render(true));
  render();
  document.getElementById("regional-controls").hidden = false;
}
start().catch(() => {
  status.append(" The interactive filters could not load. The CSV below covers every selected industry.");
});
