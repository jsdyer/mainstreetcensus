import {areaName, perThousand} from "./model.mjs";

// Compare the denominators before inspecting the chosen industry. A missing
// count never changes the comparison group.
export function peers(ed, geo, bases, population, focus, mode, local) {
  const profiles = Object.entries(geo).flatMap(([code, [,dguid]])=>{
    if (code.length!==focus.length || (local && focus.length===7 && code.slice(0,2)!==focus.slice(0,2))) return [];
    const people=population[dguid]>0 ? population[dguid] : null;
    const total=bases[code] ?? null;
    const size=mode==="residents" ? people : total;
    return [{code,dguid,name:areaName(code,geo,ed),people,total,size}];
  });
  const target=profiles.find(r=>r.code===focus);
  if(!target) throw Error("Missing focus geography");
  const matched=target.size>0 ? profiles.filter(r=>r.code!==focus && r.total>0 && r.size>0 &&
    Math.abs(r.size-target.size)<=target.size*0.25).sort((a,b)=>
    Math.abs(a.size-target.size)-Math.abs(b.size-target.size) || a.code.localeCompare(b.code)).slice(0,3) : [];
  return [target,...matched];
}

export function median(values) {
  if (values.length===0 || !values.every(v=>Number.isFinite(v))) return null;
  const sorted=values.slice().sort((a,b)=>a-b), mid=Math.floor(sorted.length/2);
  return sorted.length%2===1 ? sorted[mid] : (sorted[mid-1]+sorted[mid])/2;
}

export function contrast(ed, profiles, mixes, code) {
  const group=profiles.map((p,i)=>{
    const count=mixes[i].counts[code]??null;
    if (mixes[i].total!==p.total || (count!==null && (!Number.isSafeInteger(count) || count<0 || (p.total!=null && count>p.total))))
      throw Error("Mismatched place total or count");
    return {...p,count,rate:perThousand(count,p.total),density:count!=null && p.people>0 ? 10000*count/p.people : null};
  });
  const middle=median(group.slice(1).map(g=>g.rate));
  const difference=middle!=null && group[0].rate!=null ? group[0].rate-middle : null;
  return {code,name:ed.industries[code],group,middle,difference};
}

export function standout(ed,profiles,mixes){
  if (profiles.length!==4) return [];
  return Object.keys(ed.industries).map(code=>contrast(ed,profiles,mixes,code))
    .filter(r=>r.difference!=null && Math.abs(r.difference)>0)
    .sort((a,b)=>Math.abs(b.difference)-Math.abs(a.difference) || a.code.localeCompare(b.code));
}

export function toBench(checked,active,code,a,b){
  if (!checked || !active.benchmark_codes?.includes(code) || a.length!==7) return null;
  const area=a.slice(0,2);
  const query=new URLSearchParams({area});
  if (b.length===7 && b.slice(0,2)===area && b!==a){
    query.set("edition",active.id);query.set("a",a);query.set("b",b);
  }
  return "https://coolcode.ca/businessbench/records/"+code+"/?"+query+"#lease";
}

export function peersCSV(ed,selected,by,local){
  const quote=v=>{
    let s=String(v??"");
    if(typeof v==="string" && /^\s*[-+=@]/.test(s))s="'"+s;
    return '"'+s.replaceAll('"','""')+'"';
  };
  const fields=["Reference month","Employer table","Count unit","Match by","Scope","Role","Place","DGUID","NAICS","Industry","Industry employers (locations)","All employer locations","Per 1,000 employer locations","July 1 estimate year","Population","Per 10,000 residents","Population table"];
  const rows=selected.group.map((r,i)=>[ed.period,ed.id+"01",ed.count_unit,by,local?"province":"Canada",i?"Peer":"Selected",r.name,r.dguid,selected.code,selected.name,r.count,r.total,r.rate,r.people?ed.period.slice(0,4):"",r.people,r.density,r.people?populationProduct(r.dguid)+"01":""]);
  return [fields,...rows].map(row=>row.map(quote).join(",")).join("\r\n")+"\r\n";
}

export function populationProduct(dguid){
  const old=dguid.startsWith("2016"), metro=dguid.slice(4,9)==="S0503";
  return old ? (metro?"17100135":"17100142") : (metro?"17100148":"17100155");
}
