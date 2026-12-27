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
