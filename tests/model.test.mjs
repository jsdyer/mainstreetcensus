import test from "node:test";
import assert from "node:assert/strict";
import {options,selection,compare} from "../web/model.mjs";
const e={label:"June test",industries:{7225:"Restaurants",5415:"Software"},provinces:{12:"NS"},comparisons:[{industry:"7225",a:"205",b:"1209034"}],bands:["Total","1 to 4 employees"]};
const geo={"205":["Halifax","metro"],"1209034":["Halifax","municipality"],"1209999":["Test place","municipality"]};
test("duplicate names stay selectable by boundary and code",()=>{
 const list=options(geo,e);assert.equal(new Set(list.map(r=>r.label)).size,3);
 assert.match(list.find(r=>r.code==="205").label,/metro area/);
});
test("shared comparison accepts an extra geography and industry",()=>{
 const params=new URLSearchParams({industry:"5415",a:"1209999",b:"205"});
 assert.deepEqual(selection(params,e,geo),{industry:"5415",a:"1209999",b:"205"});
 assert.deepEqual(selection(new URLSearchParams({industry:"__proto__",a:"invalid"}),e,geo),{industry:"7225",a:"205",b:"1209034"});
});
test("missing counts are distinct from a published zero",()=>{
 const r=compare(e,geo,{"205":[3,0]},"7225","205","1209999");
 assert.equal(r.areas[0].values[1],0);assert.equal(r.areas[1].values[1],null);
 assert.equal(r.areas[0].boundary,"Metro area");
});

import {industryMix,perThousand,rankPlaces,comparisonCSV,concentration,ratioLabel} from "../web/model.mjs";
test("shares can reverse raw counts, with missing pairs ranked after true zeros",()=>{
 const edition={...e,aliases:{5415:"computers"},industries:{...e.industries,1141:"Fishing"}};
 const p=[{total:1000,counts:{7225:50,5415:0}},{total:100,counts:{7225:20,5415:0,1141:30}}];
 assert.equal(perThousand(2,0),null);
 assert.equal(perThousand(null,100),null);
 assert.equal(perThousand(0,100),0);
 const rows=industryMix(edition,p,"","gap");
 assert.deepEqual(rows.map(r=>r.code),["7225","5415","1141"]);
 assert.deepEqual(industryMix(edition,p,"","flip").map(r=>r.code),["7225"]);
 assert.deepEqual(rows[0].shares,[50,200]);
 assert.equal(industryMix(edition,p,"computers","gap")[0].code,"5415");
 assert.match(comparisonCSV(edition,geo,["205","1209034"],p),/"1141","Fishing","","1000",""/);
});
test("rank before filtering, exclude overlapping metro areas, keep exact ties",()=>{
 const areas={...geo,5915001:["Other","id"]};
 const rows={205:[100],1209034:[10],1209999:[5],5915001:[1]};
 const totals={205:100,1209034:500,1209999:250,5915001:1000};
 const rank=params=>rankPlaces(e,areas,rows,totals,{scope:"local",minimum:0,rank:"share",town:"",...params});
 assert.deepEqual(rank({}).map(r=>r.position),[1,1,3]);
 assert.equal(rank({town:"other"})[0].position,3);
 assert.equal(rank({minimum:500,town:"other"})[0].position,2);
 assert.equal(rank({scope:"metro"})[0].code,"205");
 assert.equal(rank({scope:"12",rank:"count"})[0].code,"1209034");
});
test("share ratio uses unrounded shares with the second place as reference",()=>{
 const city=perThousand(60,1233), township=perThousand(92,6542);
 assert.equal(ratioLabel(concentration(city,township)),"3.46×");
 assert.equal(ratioLabel(concentration(township,city)),"0.29×");
 assert.equal(ratioLabel(concentration(1,1)),"1×");
 assert.equal(ratioLabel(concentration(1.001,1)),"≈1×");
 assert.equal(ratioLabel(concentration(.001,1)),"<0.01×");
 assert.equal(ratioLabel(concentration(0,1)),"0×");
 for (const pair of [[0,0],[1,0],[null,1],[1,null],[1,Infinity]]) assert.equal(concentration(...pair),null);
});
test("ratio ranking and export distinguish zero numerator, missing data and identical places",()=>{
 const ed={...e,id:"test",industries:{...e.industries,1141:"Fishing",8111:"Repairs"}};
 const p=[{total:200,counts:{7225:20,5415:0,1141:5}},{total:600,counts:{7225:30,5415:50,1141:0,8111:2}}];
 assert.deepEqual(industryMix(ed,p,"","relative").map(r=>[r.code,r.relative]),[["7225",2],["5415",0]]);
 const rows=comparisonCSV(ed,geo,["205","1209034"],p).trim().split("\r\n").slice(1);
 assert.deepEqual(rows.filter(r=>r.includes('"7225"')).map(r=>r.slice(-3)),['"2"','"1"']);
 assert.deepEqual(rows.filter(r=>r.includes('"5415"')).map(r=>r.slice(-3)),['"0"','"1"']);
 assert.equal(rows.filter(r=>r.endsWith(',""')).length,4);
 const same=comparisonCSV(ed,geo,["205","205"],[p[0],p[0]]).trim().split("\r\n").slice(1);
 assert.ok(same.every(r=>r.endsWith(',""')));
});
