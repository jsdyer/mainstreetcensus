import {paintTeams} from "./teams.mjs?v=employee-ranges";
import {setupPickers} from "./picker.mjs";
import {summaryLine, nextReversal, boundaryLabels} from "./story.mjs";
import {bindPeers, peerParams} from "./peers.mjs";
import {options, selection, compare, perThousand, concentration, ratioLabel, industryMix, rankPlaces, comparisonCSV} from "./model.mjs";

const one = id => document.getElementById(id);
const form = one("compare"), groups = one("industry"), periods = one("edition");
const stamp = one("feedback"), result = one("result"), aInput = one("area-a"), bInput = one("area-b");
const fmt = new Intl.NumberFormat("en-CA");
const loc = location.pathname;
const cache = new Map();
const pickers = setupPickers();
let archive, active, geo, params = new URLSearchParams(location.search), request = 0;

function read(path) {
  if (!cache.has(path)) {
    cache.set(path, fetch("./data/" + path).then(res => {
      if (!res.ok) throw new Error("The saved table could not be loaded.");
      return res.json();
    }).catch(error => { cache.delete(path); throw error; }));
  }
  return cache.get(path);
}
function node(tag, text, cls) {
  const n = document.createElement(tag);
  if (text != null) n.textContent = text;
  if (cls) n.className = cls;
  return n;
}
function count(v) { return v == null ? "—" : fmt.format(v); }

const decimal = new Intl.NumberFormat("en-CA",{maximumFractionDigits:1,minimumFractionDigits:1});
const rate = v => v == null ? "—" : v > 0 && v < .05 ? "<0.1" : decimal.format(v);
const inputs = ["find","order","scope","minimum","rank","town"];
const defaults = {find:"",order:"gap",scope:"local",minimum:"500",rank:"share",town:""};
let current, download, mixLimit = 8, placeLimit = 10;

function link(text,href,cls) {
  const a=node("a",text,cls); a.href=href; return a;
}
function url(changes={},hash=location.hash) {
  const query=new URLSearchParams({...current.query,...peerParams(),...changes});
  for (const id of inputs) if (one(id).value!==defaults[id]) query.set(id,one(id).value);
  return loc+"?"+query+hash;
}
function track(value,max,i) {
  const t=node("span",null,"track"), bar=node("span",null,"bar b"+i);
  t.setAttribute("aria-hidden","true");
  bar.style.width=(max && value ? 100*value/max : 0)+"%";
  t.append(bar);return t;
}
function key(area,i) {
  const n=node("span",area.name,"key k"+i);
  n.title=area.boundary+" · "+area.code;return n;
}
function showConcentration(record, places, counts, shares) {
  const [a,b]=record.areas, [first,reference]=shares;
  const ratio=concentration(first,reference);
  const box=node("div",null,"concentration"), text=node("p",null,"insight");
  const reverse=link("Swap places",url({a:b.code,b:a.code},"#result"),"reverse");
  reverse.title="Use "+a.name+" as the reference";
  box.append(text);
  if (a.code===b.code) {
    text.textContent="Both selections refer to the same place. Choose another place to compare shares.";
    return box;
  }
  box.append(reverse);
  if (ratio===null) {
    text.textContent=reference===0
      ? "A ratio needs a nonzero reference. "+b.name+" reports zero locations in this industry."
      : "A comparison needs a published industry count and a positive total for each place. Missing counts stay unknown.";
  } else {
    if (ratio===0) text.textContent=a.name+" reports zero locations in this industry. Its share is zero.";
    else text.append("This industry’s share of employer locations in ",node("b",a.name)," is ",
      node("strong",ratioLabel(ratio)), " its share in ",node("b",b.name),".");
    const flip=(counts[0]-counts[1])*(first-reference)<0;
    const note=flip
      ? "The order flips when you compare local shares instead of counts."
      : first===reference ? "Both places have the same share."
      : "The gap is "+rate(Math.abs(first-reference))+" per 1,000 employer locations.";
    box.append(node("p",note,"ratio-note"));
    const steps=node("details"), list=node("ul");
    record.areas.forEach((area,i)=>{
      list.append(node("li",area.name+" · "+count(counts[i])+" of "+count(places[i].total)+
        " employer locations ("+rate(shares[i])+" per 1,000)."));
    });
    const fractions=places.map((place,i)=> "("+count(counts[i])+" ÷ "+count(place.total)+")");
    steps.append(node("summary","How is the comparison calculated?"),list,
      node("p",fractions.join(" ÷ ")+" → "+ratioLabel(ratio)),
      node("p","Divide the first share by the second before rounding. 2× means twice the share, 1× means equal shares and 0.5× means half the share. This location quotient measures the local business mix. It cannot tell you how many people work there or whether there is unmet demand."));
    box.append(steps);
  }
  if (a.boundary!==b.boundary) box.append(node("p","These boundaries may overlap. A metro area can include the selected community. Avoid adding their counts.","boundary-warning"));
  return box;
}
function showTeams() {
  history.replaceState(null,"",url({},"#teams"));
  one("teams").focus({preventScroll:true});
  one("teams").scrollIntoView({block:"nearest"});
}
const shops = document.querySelectorAll("[data-shop]");
for (const shop of shops) {
  shop.addEventListener("click", () => {
    groups.value = shop.value;
    pickers.syncIndustry();
    one("changed-selection").hidden=true;
    update(false).then(done=>{if (done) showTeams();});
  });
}

function paint(record,places) {
  for (const shop of shops) {
    shop.setAttribute("aria-pressed", String(shop.value === record.code));
  }
  const heading=node("p",record.label+" · NAICS "+record.code,"eyebrow");
  const counts=record.areas.map(a=>a.values[0]);
  const shares=counts.map((v,i)=>perThousand(v,places[i].total));
  const els=[heading,node("h2",record.industry)];
  const unit=node("p",active.count_unit+". One establishment can cover several locations. ","unit");
  unit.append(link("Locations and establishments explained","#counting-units"));
  els.push(unit);
  const headline=summaryLine(record.areas,counts,shares);
  if (headline) els.push(node("p",headline,"verdict"));
  const concentrationBox=showConcentration(record,places,counts,shares);
  const rankLinks=[];
  const ranked=rankPlaces(active,geo,current.rows,current.bases,{scope:"local",minimum:500,rank:"share",town:""});
  for (const area of new Set(record.areas.map(a=>a.code))) {
    const hit=ranked.find(r=>r.code===area);
    if (!hit || hit.position>10) continue;
    const params=new URLSearchParams({...current.query,minimum:"500",scope:"local",rank:"share"});
    rankLinks.push(link(hit.name+" ranks #"+hit.position+" by share among "+ranked.length+" subdivisions with at least 500 employer locations and a published industry count →",loc+"?"+params+"#leaders","rank-tip"));
  }
  const columns=node("div",null,"pair");
  record.areas.forEach((area,i)=>{
    const card=node("div",null,"place");
    card.append(key(area,i),node("small",area.boundary+" · "+area.code),
      node("strong",count(counts[i])),node("span",counts[i]===1?"industry location":"industry locations"),track(counts[i],Math.max(...counts),i),
      node("strong",rate(shares[i])),node("span","per 1,000 employer locations"),track(shares[i],Math.max(...shares),i),
      node("small",count(places[i].total)+" employer locations across all industries"));
    columns.append(card);
  });
  els.push(columns,node("p","Top bars compare counts. Bottom bars compare shares. Each pair uses its own scale. A dash means unavailable.","small legend-note"),concentrationBox,...rankLinks);
  const flips=industryMix(active,places,"","flip");
  if (flips.length) {
    const params=new URLSearchParams({...current.query,order:"flip"});
    const turn=node("div",null,"turnover");
    const countLabel=flips.length===1?"See 1 industry":"See all "+flips.length+" industries";
    turn.append(node("b","When counts and shares disagree"),
      link(countLabel+" →",loc+"?"+params+"#mix","flip-link"));
    const next=nextReversal(flips,record.code);
    if(next) {
      const another=node("button","Next example →","next-example");
      another.title=next.name;
      another.type="button";
      another.addEventListener("click",()=>{
        // A tour always uses the boundaries on the current result, including
        // when there are unrelated unfinished edits in the form above.
        location.assign(url({industry:next.code},"#result"));
      });
      turn.append(another);
    }
    els.push(turn);
  }
  const detail=node("details"), table=node("table"), head=table.createTHead().insertRow(), body=table.createTBody();
  for (const label of ["Employees per location", ...record.areas.map(a=>a.name)]) {
    const cell=node("th",label);cell.scope="col";head.append(cell);
  }
  const max=Math.max(0,...record.areas.flatMap(a=>a.values.slice(1)));
  record.bands.forEach((label,i)=>{
    const row=body.insertRow(),th=node("th",label.replace(" employees",""));
    th.scope="row";row.append(th);
    record.areas.forEach((area,j)=>{
      const v=area.values[i+1];row.insertCell().append(count(v),track(v,max,j));
    });
  });
  detail.append(node("summary","See counts by employee-size band"),table,node("p","Each number counts workplaces in that size range. Missing cells stay blank in downloads. The ranges cannot give an exact job count.","small"));
  const evidence = node("p",record.label+" · NAICS "+record.code+" · "+record.areas.map(a=>a.code).join(" and ")+
    ". Compare “", "small");
  const selectedBand = node("strong");
  selectedBand.id = "team-evidence";
  evidence.append(selectedBand, "” with “Total, with employees” for each place in the ");
  evidence.append(link("Statistics Canada table ↗","https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid="+active.id+"01"));
  detail.append(evidence);
  detail.className="size-bands";
  detail.id="team-sizes";
  const actions=node("nav",null,"result-actions");
  actions.setAttribute("aria-label","Use this comparison");
  const copy=node("button","Copy link","copy");
  const print=node("button","Print / PDF","print");
  const message=node("span",null,"copy-status");
  message.setAttribute("role","status");
  const permalink=link("Open link",url({},"#result"),"share");
  permalink.hidden=true;
  copy.addEventListener("click",async()=>{
    permalink.href=url({},"#result");
    try {
      await navigator.clipboard.writeText(permalink.href);
      message.textContent="Link copied";
      permalink.hidden=true;
      setTimeout(()=>{message.textContent="";},3200);
    } catch {
      // Text selection also works in a private context with Clipboard denied.
      const field=node("input");
      field.readOnly=true;
      field.setAttribute("aria-label","Comparison link");
      field.value=permalink.href;
      message.replaceChildren(field);
      permalink.hidden=false;
      field.focus();
      field.select();
    }
  });
  print.addEventListener("click",()=>window.print());
  actions.append(link("Team sizes ↑","#teams","return-teams"),copy,print,permalink,message);
  els.splice(1,0,actions);
  els.push(detail);
  const benchmark=archive.benchmark_urls?.[record.code];
  if (benchmark && active.benchmark_codes?.includes(record.code)) {
    const next=node("p",null,"benchmark");
    next.append(link("Compare Canadian profit margins by business size →",benchmark),
      node("small","Business Bench · NAICS "+record.code+" · Canada-wide figures with their own reference year."));
    els.push(next);
  }
  result.replaceChildren(...els);
}
function showMix() {
  const {record,places}=current;
  const order=one("order").value, raw=order.startsWith("count");
  const relative=order==="relative";
  const [a,b]=record.areas;
  const rows=relative && a.code===b.code ? [] : industryMix(active,places,one("find").value,order);
  const shown=rows.slice(0,mixLimit);
  const max=Math.max(0,...rows.flatMap(r=>raw?r.values:r.shares));
  one("mix-date").textContent=record.label+" · "+(raw?"Employer location counts":"Industry locations per 1,000 employer locations");
  one("legend").replaceChildren(...record.areas.map(key));
  one("mix-status").textContent=rows.length ? "Showing "+shown.length+" of "+rows.length+" industries. "+(order==="gap"?"Industries missing either share come after comparable pairs. ":"")+"A dash means unavailable." : order==="flip" ?
    "No matching industries reverse the order. Try another comparison or choose Biggest gap." :
    "No matching industry. Try a broader term or a four-digit code.";
  if (relative) {
    const description=rows.length
      ? "Showing "+shown.length+" of "+rows.length+" comparable industries. The reference is "+b.name+". A few locations can produce a large ratio. Check the counts."
      : a.code===b.code ? "Choose two different places to compare shares." : "No comparable industries. Try a different search or reference place.";
    one("mix-status").textContent=description+" Ratios need both shares and a nonzero second share."+
      (a.boundary!==b.boundary ? " Metro areas can overlap their communities." : "");
  }
  one("industries").replaceChildren(...shown.map(r=>{
    const a=link("",url({industry:r.code},"#result"),"mix-row");
    if (record.code===r.code) a.setAttribute("aria-current","true");
    const name=node("span",r.name,"industry-name");
    name.append(node("small","NAICS "+r.code+(record.code===r.code?" · Selected":"")));
    const bars=node("span",null,"bars");
    (raw?r.values:r.shares).forEach((v,i)=>{
      const line=node("span",null,"line");
      line.append(node("span",record.areas[i].name+" ","sr"),track(v,max,i),node("b",raw?count(v):rate(v)));
      bars.append(line);
    });
    if (relative) {
      name.append(node("strong",ratioLabel(r.relative)+" the reference share","ratio-score"));
      bars.append(node("small",count(r.values[0])+" vs "+count(r.values[1])+" locations","ratio-counts"));
    }
    a.append(name,bars);return a;
  }));
  one("more-mix").hidden=shown.length===rows.length;
}
function showRanks() {
  const {record,rows,bases}=current;
  const filters=Object.fromEntries(inputs.map(id=>[id,one(id).value]));
  const ranked=rankPlaces(active,geo,rows,bases,filters),shown=ranked.slice(0,placeLimit);
  one("rank-title").textContent=record.industry;
  one("rank-date").textContent=record.label+" · NAICS "+record.code;
  one("rank-status").textContent=ranked.length ? "Showing "+shown.length+" of "+fmt.format(ranked.length)+" matching places. Searching keeps each place’s rank within the chosen group. Ranks use unrounded values." : "No places match. Try a smaller minimum or a wider area.";
  one("ranking").replaceChildren(...shown.map(r=>{
    const a=link("",url({b:r.code},"#result"),"rank-row");
    const name=node("span",r.name);
    name.append(node("small",r.code+" · "+count(r.count)+" of "+count(r.total)+" employer locations"));
    const measure=node("span",filters.rank==="share"?rate(r.share)+" per 1,000":count(r.count)+" locations","score");
    measure.append(track(r.score,ranked[0].score,0));
    a.append(node("b","#"+r.position),name,measure);
    const same=r.code===record.areas[0].code;
    if (same) {
      a.href=url({a:record.areas[1].code,b:r.code},"#result");
      name.append(node("small","First selection · compare with "+record.areas[1].name));
    }
    a.setAttribute("aria-label",[a.firstChild.textContent,r.name,name.textContent,measure.textContent,"Compare with "+record.areas[same?1:0].name].join(" · "));
    return a;
  }));
  one("more-places").hidden=shown.length===ranked.length;
}
function explore() {
  const {record,places}=current;
  if (download) URL.revokeObjectURL(download);
  download=URL.createObjectURL(new Blob([comparisonCSV(active,geo,record.areas.map(a=>a.code),places)],{type:"text/csv;charset=utf-8"}));
  one("csv").href=download;one("csv").download="business-mix-"+active.period+".csv";
  mixLimit=8;placeLimit=10;
  showMix();showRanks();one("explore").hidden=false;one("jumps").hidden=false;
}
function refreshResultLinks() {
  result.querySelector(".share").href=url({},"#result");
  const reverse=result.querySelector(".reverse");
  if (reverse) reverse.href=url({a:current.query.b,b:current.query.a},"#result");
}
for (const id of inputs) one(id).addEventListener("input",()=>{
  if (id==="find" || id==="order") mixLimit=8;else placeLimit=10;
  history.replaceState(null,"",url());
  refreshResultLinks();
  showMix();showRanks();
});
one("more-mix").onclick=()=>{mixLimit+=30;showMix();};
one("more-places").onclick=()=>{placeLimit+=30;showRanks();};
function fail(message) {
  stamp.classList.remove("sr");
  stamp.textContent = message;
  const tip = one("hint");
  if (form.hidden) {
    const note = node("p",message + " The saved comparison and profiles are available below.");
    result.before(note);
  } else {
    tip.textContent = "You can also browse the saved profiles below.";
  }
}
function validateFields() {
  stamp.classList.remove("sr");
  if (!pickers.validIndustry()) {
    stamp.textContent="Choose an industry from the matches."; return null;
  }
  const a=pickers.resolve(aInput), b=pickers.resolve(bInput);
  if (!a || !b) {
    stamp.textContent="Choose a matching boundary for the "+(!a?"first":"second")+" place.";
    (!a ? aInput : bInput).focus();
    return null;
  }
  return {a,b};
}

async function update(replaceURL = true, peerValues = new URLSearchParams(location.search)) {
  const version = ++request;
  const resolved = validateFields();
  if (!resolved) return;
  const {a,b} = resolved;
  stamp.textContent="Comparing…";
  try {
    const industry = groups.value, edition = active;
    const [rows,bases,...places] = await Promise.all([industry,"bases","mix/"+a,"mix/"+b].map(file=>read(edition.id+"/"+file+".json")));
    if (version !== request) return;
    const record=compare(edition,geo,rows,industry,a,b);
    record.areas=boundaryLabels(record.areas);
    current={record,places,rows,bases,query:{industry,a,b,edition:edition.id}};
    const band = peerValues.get("band");
    if (record.bands.slice(1).some(label => label.split(" ")[0] === band)) current.query.band = band;
    bindPeers({active,geo,current,archive,read,url,params:peerValues});
    paint(record,places);
    explore();
    if (replaceURL) history.replaceState(null,"",url({},"#result"));
    const note=one("edition-note").querySelector("p:last-child");
    const source = node("a", "View the "+edition.label+" source table");
    source.href = "https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid="+edition.id+"01";
    paintTeams(current,edition,source.href,selectTie,() => {
      history.replaceState(null,"",url({},"#teams"));
      refreshResultLinks();
    });
    note.replaceChildren(link("Statistics Canada · "+edition.title,source.href)," · Released "+edition.release);
    one("edition-source").replaceChildren(source," · Select NAICS "+industry+" and Total, all industries [1]. Use the Total, with employees row for each boundary ("+geo[a][1]+" and "+geo[b][1]+"). Divide the industry count by all employer locations, including unclassified locations, then multiply by 1,000. This measures the business mix. Boundaries can overlap.");
    stamp.textContent = "Showing " + edition.label + ".";
    stamp.classList.add("sr");
    markSection();
    return true;
  } catch { if (version === request) fail("Could not load this industry. Try again."); }
}

async function selectTie(edition, pair) {
  try {
    if (await choosePeriod(edition,new URLSearchParams(pair),false)) showTeams();
  } catch { fail("Could not load this comparison. Try again."); }
}

async function choosePeriod(edition, values, updateURL) {
  const version = ++request;
  stamp.textContent = "Loading "+edition.label+"…";
  const [nextGeo, totals] = await Promise.all([read(edition.id+"/geographies.json"),read(edition.id+"/bases.json")]);
  if (version !== request) return;
  active = edition; geo = nextGeo;
  const opts = options(geo,active);
  const byCode = new Map(opts.map(o=>[o.code,o.label]));
  const state = selection(values,active,geo);
  const changes = [];
  if (values.get("edition") && values.get("edition") !== active.id)
    changes.push("The requested edition is unavailable. Showing "+active.label+".");
  for (const id of ["a","b","industry"]) {
    const requested = values.get(id);
    if (requested && requested !== state[id]) {
      const replacement = id==="industry" ? active.industries[state.industry] : byCode.get(state[id]);
      changes.push((id==="industry" ? "Industry " : "Place ")+requested+" is absent from "+active.label+". Showing "+replacement+" instead.");
    }
  }
  const notice=one("changed-selection");
  notice.textContent=changes.join(" ");
  notice.hidden=!changes.length;
  one("area-count").textContent=count(active.geographies)+" places";
  one("industry-count").textContent=count(Object.keys(active.industries).length)+" industries";
  one("coverage").textContent=active.label+" covers "+count(active.geographies)+" places and "+count(Object.keys(active.industries).length)+" industry groups. The rankings and CSV use this edition.";
  groups.replaceChildren(...Object.entries(active.industries).sort((a,b)=>a[1].localeCompare(b[1])).map(([k,label])=>new Option(label+" ("+k+")",k)));
  for (const shop of shops) {
    const code = shop.dataset.shop.split(" ").find(id => Object.hasOwn(active.industries,id));
    shop.disabled = !code;
    shop.value = code || "";
    shop.title = code ? active.industries[code] + " (" + code + ")" : "Unavailable in this edition";
  }
  const scope=one("scope");
  while(scope.options.length>2) scope.remove(2);
  for (const [prefix,label] of Object.entries(active.provinces)) scope.add(new Option(label+" subdivisions",prefix));
  for (const id of inputs) {
    const value=values.get(id)??defaults[id];
    const field=one(id);
    field.value=field.options && !Array.from(field.options).some(o=>o.value===value)?defaults[id]:value;
  }
  groups.value = state.industry; periods.value = active.id;
  aInput.value = byCode.get(state.a); bInput.value = byCode.get(state.b);
  pickers.refresh(opts,active,totals);
  return update(updateURL || changes.length>0,values);
}
async function start() {
  try {
    archive = await read("editions.json");
    periods.replaceChildren(...archive.editions.map(entry=>new Option(entry.label,entry.id)));
    const entry = archive.editions.find(item=>item.id===params.get("edition")) || archive.editions[0];
    // Keep the old fallback for partial comparisons and the Langley reset.
    const opening = [...params.keys()].every(key => key === "band") && entry.team_examples?.[0];
    const values = new URLSearchParams(params);
    if (opening) for (const [key,value] of Object.entries(opening)) values.set(key,value);
    await choosePeriod(entry,values,false);
    form.hidden = false;
    markSection();
    if (location.hash==="#team-sizes") one("team-sizes").open = true;
    if (["#team-sizes","#teams","#result","#peers","#mix","#leaders","#counting-units","#i5"].includes(location.hash)) one(location.hash.slice(1)).scrollIntoView();
  } catch { fail("The interactive comparison is unavailable."); }
}
periods.addEventListener("change",async() => {
  const places=validateFields();
  if (!places) { periods.value=active.id; return; }
  const values = new URLSearchParams({...peerParams(),...Object.fromEntries(inputs.map(id=>[id,one(id).value])),industry:groups.value,...places});
  try { await choosePeriod(archive.editions.find(e=>e.id===periods.value), values, true); }
  catch { periods.value = active.id; fail("Could not load this edition. Try again."); }
});
form.addEventListener("submit",event => {event.preventDefault();one("changed-selection").hidden=true;update().then(done=>{if(done) {result.focus({preventScroll:true});result.scrollIntoView();}});});
form.addEventListener("reset",event => {
  event.preventDefault();
  choosePeriod(archive.editions[0],new URLSearchParams(),true).catch(()=>fail("Could not load the opening comparison."));
});
groups.addEventListener("change",()=>{one("changed-selection").hidden=true;update();});
// Show all the supporting numbers in print and restore the reader’s view.
let printOpened=[];
window.addEventListener("beforeprint",()=>{
  for(const part of result.querySelectorAll("details:not([open])")) {
    printOpened.push(part);
    part.open=true;
  }
});
window.addEventListener("afterprint",()=>{
  for(const part of printOpened) part.open=false;
  printOpened=[];
});
const jumps=one("jumps");
const sections=["result","peers","mix","leaders","highlights"].map(one).filter(Boolean);
function markSection(){
  if (jumps.hidden) return;
  const active=sections.filter(section=>section.getBoundingClientRect().top<=jumps.offsetHeight+32).at(-1);
  for(const link of jumps.querySelectorAll('a[href^="#"]')) {
    if (active && link.hash==="#"+active.id) link.setAttribute("aria-current","location");
    else link.removeAttribute("aria-current");
  }
}
window.addEventListener("scroll",markSection,{passive:true});
window.addEventListener("resize",markSection);
// The dated examples remain tied to the latest edition even when exploring older comparisons.
const findings=[...document.querySelectorAll(".finding")];
if(findings.length){
  const small=matchMedia("(max-width: 650px)");
  let first=0;
  function reveal(){
    const size=small.matches?1:3;
    const end=Math.min(first+size,findings.length);
    findings.forEach((card,i)=>card.hidden=i<first || i>=end);
    one("next-findings").hidden=findings.length<=size;
    one("finding-status").textContent="Showing "+findings.slice(first,end).map(c=>c.firstChild.textContent).join(", ");
  }
  one("next-findings").onclick=()=>{
    first+=small.matches?1:3;
    if(first>=findings.length)first=0;
    reveal();
  };
  small.addEventListener("change",()=>{first=small.matches?first:Math.floor(first/3)*3;reveal();});
  reveal();
}
// The U.S. chart is independent of the Canadian comparison and its query string.
const corridor = one("i5");
async function loadCorridor() {
  if (!corridor.open) return;
  corridor.removeEventListener("toggle", loadCorridor);
  const status = one("i5-status");
  status.textContent = "Loading the county chart…";
  try {
    const {mountCorridor} = await import("/datadrawer/international/i5.mjs");
    await mountCorridor(one("i5-chart"));
    status.textContent = "";
  } catch {
    one("i5-chart").hidden = true;
    status.textContent = "The county chart couldn’t load here. Try the Data Drawer link below.";
  }
}
function openCorridorLink() {
  if (location.hash === "#i5") corridor.open = true;
}
corridor.addEventListener("toggle", loadCorridor);
window.addEventListener("hashchange", openCorridorLink);
openCorridorLink();
start();
