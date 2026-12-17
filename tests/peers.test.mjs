import test from "node:test";
import assert from "node:assert/strict";
import {peers, contrast, standout, median, toBench, peersCSV, populationProduct} from "../web/peer-model.mjs";

const ed={id:"33101016",period:"2025-06",industries:{7225:"Restaurants",8111:"Repairs"},
  provinces:{59:"BC",35:"ON"},benchmark_codes:["8111"]};
const codes=["5900001","5900002","5900003","3500001","5900005","5900006","933"];
const geo=Object.fromEntries(codes.map(code=>[code,[code,"2021"+(code.length===3?"S0503":"A0005")+code]]));
const bases=Object.fromEntries(codes.map((c,i)=>[c,[100,96,104,102,125,126,100][i]]));
const pop=Object.fromEntries(codes.map((c,i)=>[geo[c][1],[5000,5290,6700,4900,4950,4951,5000][i]]));
const all=peers(ed,geo,bases,pop,codes[0],"employers",false);
const mixes=all.map((r,i)=>({total:r.total,counts:{8111:[10,0,4,1][i],7225:[null,5,6,7][i]}}));

test("closest three stay within 25%, separate metros, honour region and tie by code",()=>{
  assert.deepEqual(all.map(r=>r.code),[codes[0],codes[3],codes[1],codes[2]]);
  assert.deepEqual(peers(ed,geo,bases,pop,codes[0],"employers",true).map(r=>r.code),
                   [codes[0],codes[1],codes[2],codes[4]]);
  assert.deepEqual(peers(ed,geo,bases,pop,codes[0],"residents",false).map(r=>r.code),
                   [codes[0],codes[5],codes[4],codes[3]]);
  assert.equal(peers(ed,geo,bases,pop,"933","residents",false).length,1);
});

test("a new geography can enter the pool without borrowing another year's residents",()=>{
  const extra={"5900099":["New place","2016A00055900099"]};
  const result=peers(ed,{...geo,...extra},{...bases,5900099:101},{...pop,"2021A00055900099":5600},
    codes[0],"employers",false);
  assert.equal(result[1].code,"5900099");
  assert.equal(result[1].people,null);
  assert.equal(populationProduct(extra["5900099"][1]),"17100142");
  assert.equal(populationProduct("2021S0503933"),"17100148");
});

test("median and gaps use raw shares, zero remains zero and unpublished means unknown",()=>{
  const r=contrast(ed,all,mixes,"8111");
  assert.equal(r.group[0].density,20);
  assert.equal(r.group[1].density,0);
  assert.equal(r.middle,1000/104);
  assert.equal(r.difference,100-1000/104);
  assert.equal(contrast(ed,all,mixes,"7225").difference,null);
  assert.deepEqual(standout(ed,all,mixes).map(r=>r.code),["8111"]);
  assert.deepEqual(standout(ed,all.slice(0,3),mixes),[]);
  assert.equal(median([25,2]),13.5);
  assert.equal(median([25,null]),null);
  assert.throws(()=>contrast(ed,all,[{total:90,counts:{}},...mixes.slice(1)],"8111"));
  const csv=peersCSV(ed,r,"employers",false);
  assert.match(csv,/2021A00055900001/);
  assert.match(csv,/1710015501/);
  assert.equal(csv.trim().split("\r\n").length,5);
});

test("province handoff retains only same-region pairs and checked financial profiles",()=>{
  assert.equal(toBench(true,ed,"8111",codes[0],codes[1]),
    "https://coolcode.ca/businessbench/records/8111/?area=59&edition=33101016&a=5900001&b=5900002#lease");
  assert.equal(toBench(true,ed,"8111",codes[0],codes[3]),
    "https://coolcode.ca/businessbench/records/8111/?area=59#lease");
  assert.equal(toBench(true,ed,"7225",codes[0],codes[1]),null);
  assert.equal(toBench(true,ed,"8111","933",codes[1]),null);
  assert.equal(toBench(false,ed,"8111",codes[0],codes[1]),null);
});
