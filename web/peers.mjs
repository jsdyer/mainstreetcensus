import {peers, contrast, standout, populationProduct, peersCSV, toBench} from "./peer-model.mjs";

const $=id=>document.getElementById(id);
const make=(tag,text,cls)=>{
  const n=document.createElement(tag);
  if(text!=null)n.textContent=text;
  if(cls)n.className=cls;
  return n;
};
function link(text,path){
  const a=make("a",text);a.href=path;return a;
}
const tableURL=id=>"https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid="+id+"01";
const whole=v=>v==null?"—":v.toLocaleString("en-CA");
const fmt=v=>v==null?"—":v>0 && v<0.05?"<0.1":v.toLocaleString("en-CA",{maximumFractionDigits:1,minimumFractionDigits:1});
let turn=0,download;

function provinceBox(ed, context, focus, industry) {
  const pack=context.province[ed.id];
  if (!pack || pack.period!==ed.period) throw Error("Missing provincial edition");
  const region=focus.length===7 ? focus.slice(0,2) : null;
  const panel=make("details",null,"peer-province");
  const list=Object.entries(pack.areas).map(([area,values])=>({
    area,value:values[industry]??null,total:values["1"],label:ed.provinces[area]
  })).sort((a,b)=>(b.value??-1)-(a.value??-1)||a.area.localeCompare(b.area));
  const found=list.find(r=>r.area===region);
  panel.append(make("summary",found ? "Without employees · "+found.label+" overall · "+
    (found.value!=null?whole(found.value)+" locations":"no published figure")+" · see all provinces" :
    "See locations without employees by province and territory"));
  panel.append(make("p",ed.label+" · "+ed.industries[industry]+" (NAICS "+industry+")."));
  panel.append(make("p","These figures cover each entire province or territory. They come from a separate table for locations without employees and are excluded from all local counts and rates above.","small"));
  const table=make("table");
  const tr=table.createTHead().insertRow();
  for(const h of ["Region","This industry","All industries"]){const cell=make("th",h);cell.scope="col";tr.append(cell);}
  const body=table.createTBody();
  for(const r of list){
    const line=body.insertRow();
    if(r===found)line.className="peer-selected";
    const th=make("th",r.label);th.scope="row";line.append(th);
    line.insertCell().textContent=whole(r.value);
    line.insertCell().textContent=whole(r.total);
  }
  panel.append(table,make("p","A dash means no matching published count. Columns only include locations without employees.","small"),
    link("Statistics Canada · "+ed.label+" without employees",tableURL(pack.product)));
  return panel;
}

function headline(selected) {
  const t=selected.group[0],others=selected.group.length-1;
  const box=make("div",null,"peer-summary");
  box.append(make("h3",selected.name+" · "+t.name));
  const line=make("p");
  if (!others) line.textContent="No other places in this group are within 25% of its size. Try a different size measure or a wider search.";
  else if (selected.difference==null) line.textContent="Some industry counts are unavailable for these places. A comparison needs a published number for every place.";
  else {
    const reference=others===3?"the middle of the three matches":others===2?"the average of the two matches":"the one matching place";
    line.append(make("strong",fmt(t.rate))," per 1,000 employer locations here versus ",make("strong",fmt(selected.middle))," for "+reference+". ");
    line.append(selected.difference===0?"The shares are the same.":fmt(Math.abs(selected.difference))+
      (selected.difference>0?" more":" fewer")+" per 1,000 here.");
  }
  box.append(line);
  return box;
}

function comparisonTable(selected,year,open) {
  const list=make("div",null,"peer-rows");
  const max=Math.max(...selected.group.map(r=>r.rate||0));
  for(const [i,r] of selected.group.entries()){
    const block=make("div",null,"peer-row"+(i===0?" peer-selected":""));
    const title=make("div");
    if (i) title.append(link(r.name+" →",open(r.code)));
    else title.append(make("strong",r.name));
    title.append(make("small",whole(r.count)+" of "+whole(r.total)+" employer locations"));
    const share=make("div",null,"peer-measure");
    share.append(make("b",fmt(r.rate)),make("span"," per 1,000 locations"));
    if (r.rate!=null){
      const track=make("span",null,"track"),bar=make("span",null,"bar b"+(i?1:0));
      bar.style.width=(max>0?100*r.rate/max:0)+"%";track.append(bar);track.setAttribute("aria-hidden","true");share.append(track);
    }
    block.append(title,share);
    if (selected.group.some(x=>x.people)){
      const density=make("div",null,"peer-density");
      density.append(make("b",fmt(r.density))," per 10,000 residents",
        make("small",r.people ? whole(r.people)+" people · July "+year : "No matching population"));
      block.append(density);
    }
    list.append(block);
  }
  return list;
}

export function peerParams(){
  const q={};
  if($("peer-place").value==="b")q.peer="b";
  if($("peer-size").value==="residents")q.by="residents";
  if($("peer-region").value==="province" && !$("peer-region").disabled)q.near="province";
  return q;
}

export function bindPeers({active,geo,current,archive,read,url,params}) {
  const place=$("peer-place"),size=$("peer-size"),region=$("peer-region"),out=$("peer-output");
  const {record,query,bases,rows}=current;
  const year=active.period.slice(0,4);
  place.replaceChildren(...record.areas.map((r,i)=>new Option(r.name,i?"b":"a")));
  place.value=params.get("peer")==="b"?"b":"a";
  size.value=params.get("by")==="residents"?"residents":"employers";
  region.value=params.get("near")==="province"?"province":"all";

  async function update(save) {
    const serial=++turn;
    if(download){URL.revokeObjectURL(download);download=null;}
    const code=place.value==="b"?query.b:query.a;
    const other=place.value==="b"?query.a:query.b;
    const dguid=geo[code][1],metro=code.length===3;
    region.disabled=metro;
    region.parentElement.hidden=metro;
    if (metro) region.value="all";
    const local=region.value==="province";
    const canUsePeople=!!active.population_matches&&/^(2016|2021)(A0005\d{7}|S0503\d{3})$/.test(dguid);
    size.querySelector('[value="residents"]').disabled=!canUsePeople;
    if(!canUsePeople)size.value="employers";
    let by=size.value;
    if (save) history.replaceState(null,"",url({},"#peers"));
    $("peer-edition").textContent=active.label+" · "+(metro?"Metro areas":"Census subdivisions")+" · NAICS "+query.industry;
    out.replaceChildren(make("p","Checking the closest matches…"));
    const context=await read("context.json");
    if (serial!==turn) return;
    if (context.checked!==archive.context_checked || context.schema!==1) throw Error("Context edition mismatch");
    const people=context.population[year]||{};
    if(!(people[dguid]>0)){
      size.querySelector('[value="residents"]').disabled=true;
      if(by==="residents"){
        by=size.value="employers";
        history.replaceState(null,"",url({},"#peers"));
      }
    }
    const group=peers(active,geo,bases,people,code,by,local);
    const eligible=archive.editions.find(e=>e.population_matches && e.period<active.period &&
      e.period.slice(5)===active.period.slice(5) && e.industries[query.industry]===record.industry &&
      context.population[e.period.slice(0,4)]?.[dguid]>0);
    const [mixes,older]=await Promise.all([
      Promise.all(group.map(r=>read(active.id+"/mix/"+r.code+".json"))),
      !group[0].people&&eligible ? read(eligible.id+"/geographies.json") : null
    ]);
    if (serial!==turn) return;
    const selected=contrast(active,group,mixes,query.industry);
    if (selected.group.some(x=>(rows[x.code]?.[0]??null)!==x.count)) throw Error("Record does not agree with industry file");
    const candidates=standout(active,group,mixes);
    const info=make("p","The closest "+(metro?"metro areas":"subdivisions")+" by "+
      (by==="residents"?"July population":"total employer locations")+
      " within 25% of the selected size. Up to three matches, chosen before comparing industries.","small");
    const more=make("p",null,"peer-hint");
    if(!group[0].people) {
      more.append(!context.population[year] ? "There’s no July "+year+" population estimate here yet. " :
        "There’s no positive population estimate for this exact geographic identifier. ");
      if(older?.[code]?.[1]===dguid && older?.[other]?.[1]===geo[other][1]){
        more.append(link("See rates per 10,000 residents in "+eligible.label+" →",url({edition:eligible.id,by:"residents"},"#peers")));
      }
    }else{
      more.append("Population rates use ",link("July 1, "+year+" estimates",tableURL(populationProduct(dguid))),
        " for the same boundary. Small populations can have high rates even with few locations.");
    }
    const tools=make("nav",null,"examples");
    download=URL.createObjectURL(new Blob([peersCSV(active,selected,by,local)],{type:"text/csv;charset=utf-8"}));
    const csv=link("Download comparison (CSV)",download);
    csv.download="peers-"+code+"-"+active.period+"-"+query.industry+".csv";
    tools.append(csv,link("Link to these matches",url({},"#peers")));
    const bench=toBench(archive.benchmark_urls?.[query.industry],active,query.industry,code,other);
    if (bench) tools.append(link("Explore "+active.provinces[code.slice(0,2)]+" in Business Bench →",bench));
    const parts=[headline(selected),info,comparisonTable(selected,year,b=>url({a:code,b,peer:"a"},"#result")),more];
    if (candidates.length) {
      const hits=make("div",null,"peer-hits");
      hits.append(make("h3","Where does "+group[0].name+" stand out?"),
        make("p","Largest gaps per 1,000 locations from the middle of the same three matches. All four places must report a count.","small"));
      for(const row of candidates.slice(0,4)){
        const jump=link("",url({industry:row.code},"#peers"));
        jump.append(make("span",row.name),make("b",fmt(Math.abs(row.difference))+(row.difference>0?" more":" fewer")));
        hits.append(jump);
      }
      parts.push(hits);
    }
    parts.push(tools);
    if(bench)parts.push(make("p","Business Bench uses separate province-wide financial profiles and reference years. Coverage varies by industry.","small"));
    parts.push(provinceBox(active,context,code,query.industry));
    const details=make("details");
    details.append(make("summary","How were these places chosen?"),
      make("p","The comparison keeps one business edition and one type of boundary. Ties in distance are broken by geographic code. A dash leaves a missing reading out of calculations. An employer may operate several locations. Local shares alone cannot tell you about sales or demand."),
      make("p","We use July populations only where the estimate year and full Statistics Canada boundary identifier match. June 2022 has incomplete identifiers for many subdivisions. Those places retain their employer counts only."),
      make("p","Context files checked "+context.checked.slice(0,10)+". Shares and differences are rounded separately."),
      link("Original population and province references (JSON)","./data/context.json"));
    parts.push(details);
    out.replaceChildren(...parts);
  }
  function run(save){
    const promise=update(save), start=turn;
    promise.catch(()=>{
      if(start===turn)out.replaceChildren(make("p","Couldn’t verify the peer comparison for this edition. Reload to try again. The main comparison above is separate."));
    });
  }
  place.onchange=size.onchange=region.onchange=()=>run(true);
  run(false);
}
