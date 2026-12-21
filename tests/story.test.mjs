import {test} from "node:test";
import assert from "node:assert/strict";
import {summaryLine,nextReversal,boundaryLabels} from "../web/story.mjs";
const areas=[{name:"Township of Langley, BC",code:"5915001"},{name:"City of Langley, BC",code:"5915002"}];

test("result calls out the leaders on unrounded data in either order",()=>{
  assert.match(summaryLine(areas,[302,61],[46.16,49.47]),/241 more locations in the Township.*larger share.*the City/);
  assert.match(summaryLine([...areas].reverse(),[61,302],[5.0003,5.0001]),/more locations in the Township.*larger share.*the City/);
  assert.match(summaryLine(areas,[300,2],[34,5]),/more locations and a larger share.*Township/);
  assert.match(summaryLine(areas,[3,3],[10,30]),/same number.*larger share.*City/);
});

test("equal and missing cells never imply an unavailable share",()=>{
  assert.match(summaryLine(areas,[0,0],[0,0]),/zero/);
  assert.match(summaryLine(areas,[2,1],[10,10]),/same share/);
  assert.match(summaryLine(areas,[2,null],[12,null]),/unpublished/);
  assert.match(summaryLine(areas,[2,1],[null,4]),/needs the total/);
  assert.equal(summaryLine([areas[0],areas[0]],[2,2],[1,1]),"");
  assert.match(summaryLine([{name:"Hope",code:"123"},{name:"Hope",code:"456"}],[2,1],[4,5]),/123.*456/);
});

test("next example cycles over different industries or stays absent",()=>{
  const rows=[{code:"8111"},{code:"7225"}];
  assert.equal(nextReversal(rows,"7225"),rows[0]);
  assert.equal(nextReversal(rows,"3118"),rows[0]);
  assert.equal(nextReversal(rows,"8111"),rows[1]);
  assert.equal(nextReversal(rows.slice(0,1),"8111"),null);
  assert.equal(nextReversal([],"8111"),null);
});

test("matching names use boundary codes throughout the comparison, without modifying source rows",()=>{
  const pair=[{name:"North Vancouver, BC",code:"5915046"},{name:"North Vancouver, BC",code:"5915051"}];
  const labelled=boundaryLabels(pair);
  assert.deepEqual(labelled.map(a=>a.name),["North Vancouver, BC (5915046)","North Vancouver, BC (5915051)"]);
  assert.equal(pair[0].name,"North Vancouver, BC");
  assert.deepEqual(boundaryLabels(labelled),labelled);
  assert.deepEqual(boundaryLabels(areas),areas);
});
