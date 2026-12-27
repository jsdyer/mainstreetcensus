import test from "node:test";
import assert from "node:assert/strict";
import {teamView, nextTie} from "../web/teams.mjs";

const a = {name:"Rimouski, QC",code:"2410043",values:[77,6]};
const b = {name:"Georgina, ON",code:"3519070",values:[77,30]};

test("a tied employer count can hide a difference in small workplaces",()=>{
  const view = teamView([a,b],100);
  assert.equal(view.rows[1].share,30/77);
  assert.ok(view.windows && view.tie);
  assert.equal(view.insight,"Georgina has 5× as many in this size range.");
  assert.equal(teamView([b,a],100).insight,view.insight);
  assert.equal(teamView([a,a],100).tie,false);
  assert.equal(teamView([a,b],76).windows,false);
  assert.equal(teamView([a,{...b,values:[78,30]}],100).insight,"");
});

test("a missing band stays blank, a reported zero remains a zero",()=>{
  const missing = teamView([a,{...b,values:[77,null]}],100);
  assert.equal(missing.rows[1].share,null);
  assert.equal(missing.windows,false);
  assert.equal(missing.insight,"");
  const zero = teamView([a,{...b,values:[77,0]}],100);
  assert.equal(zero.rows[1].share,0);
  assert.equal(zero.insight,"Rimouski has 6 more in this size range.");
  assert.equal(teamView([{...a,values:[0,0]},b],100).rows[0].share,null);
});

test("advance by actual pair, including swapped places and custom lists",()=>{
  const first={industry:"7225",a:a.code,b:b.code};
  const second={industry:"4451",a:"2494068",b:"3530010"};
  assert.equal(nextTie([],first),null);
  assert.equal(nextTie([first],first),null);
  assert.equal(nextTie([first,second],{...first,a:b.code,b:a.code}),second);
  assert.equal(nextTie([first,second],second),first);
  assert.equal(nextTie([first,second],{...first,b:"5915001"}),first);
});

test("the strongest reversal uses the selected band in the same two places",()=>{
  const pair = [{...a,values:[77,6,20,25,20,6,null,null,null]},
                {...b,values:[77,30,19,14,11,2,1,null,null]}];
  const initial = teamView(pair,100);
  assert.equal(initial.reversal,2);
  const reversed = teamView(pair,100,initial.reversal);
  assert.equal(reversed.insight,"Rimouski has 11 more in this size range.");
  assert.deepEqual(reversed.rows.map(row=>row.selected),[25,14]);
  assert.equal(reversed.rows[0].share,25/77);
  assert.equal(reversed.reversal,0);
  assert.equal(teamView([...pair].reverse(),100,2).insight,reversed.insight);
  assert.equal(teamView(pair,100,5).reversal,null);
  assert.equal(teamView(pair,100,7).insight,"");
});

test("never suggest a reversal from an absent cell, unmatched total or tied band",()=>{
  const first = {...a,values:[40,2,8,4,7,5]};
  const second = {...b,values:[40,5,null,1,4,5]};
  assert.equal(teamView([first,second],100).reversal,2);
  assert.equal(teamView([first,second],100,4).reversal,null);
  assert.equal(teamView([first,{...second,values:[43,5,0]}],100).reversal,null);
  assert.equal(teamView([first,{...second,values:[40,5,0]}],100).reversal,1);
  assert.equal(teamView([first,first],100).reversal,null);
});
