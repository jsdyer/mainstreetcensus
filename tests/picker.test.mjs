import test from "node:test";
import assert from "node:assert/strict";
import {options} from "../web/model.mjs";
import {placeChoices,industryChoices,resolveChoice,suggestions} from "../web/picker.mjs";

const places=placeChoices(options({
  5915001:["Township of Langley"],5915002:["City of Langley"],
  5915046:["North Vancouver"],5915051:["North Vancouver"],
  2466023:["Montréal"],462:["Montréal"],1209034:["Halifax Regional Municipality"],205:["Halifax"]
}, {provinces:{59:"BC",24:"QC",12:"NS"}}));
const resolve = text=>resolveChoice(places,text)?.code;
test("place matching distinguishes a metro, its city and repeated names",()=>{
  assert.equal(resolve("montreal"),undefined);
  assert.equal(resolve("  montréal QC "), "2466023");
  assert.equal(resolve("Montreal metro"), "462");
  assert.equal(resolve("Montreal Quebec"), "2466023");
  assert.equal(resolve("halifax"), undefined);
  assert.equal(resolve("Halifax, NS"), "1209034");
  assert.equal(resolve("North Vancouver BC"),undefined);
  assert.equal(resolve("North Vancouver, BC · 5915051"),"5915051");
  assert.equal(resolve("5915046"),"5915046");
  assert.equal(resolve("Langley"),undefined);
  assert.equal(resolve("city of langley"),"5915002");
  assert.equal(resolve(""),undefined);
  for (const place of places) assert.equal(resolve(place.label),place.code);
});
test("partial terms narrow choices without silently selecting a place",()=>{
  const codes = query=>suggestions(places,query).map(item=>item.code);
  assert.deepEqual(codes("quebec mont"),["2466023"]);
  assert.deepEqual(codes("langley town"),["5915001"]);
  assert.deepEqual(codes("591504"),["5915046"]);
  assert.equal(resolve("591504"),undefined);
  assert.deepEqual(codes("not real"),[]);
});
test("industry matches use only the chosen edition, with full words to confirm aliases",()=>{
  const entries = {industries:{7225:"Full-service restaurants", 8111:"Automotive repair", 4411:"Automobile dealers"},
    aliases:{7225:"cafes coffee", 8111:"car shops",4411:"car dealers"}};
  const items = industryChoices(entries);
  assert.equal(resolveChoice(items,"car"),null);
  assert.equal(resolveChoice(items,"coff"),null);
  assert.equal(resolveChoice(items,"coffee").code,"7225");
  assert.equal(resolveChoice(items,"8111").name,"Automotive repair");
  assert.equal(suggestions(items,"auto rep")[0].code,"8111");
  assert.equal(suggestions(industryChoices({industries:entries.industries}),"coffee").length,0);
});
test("same-named industries keep their chosen code through a second submission",()=>{
  const items=industryChoices({industries:{1111:"Shared name",2222:"Shared name"}});
  assert.equal(resolveChoice(items,"Shared name"),null);
  for (const item of items) assert.equal(resolveChoice(items,item.label).code,item.code);
});

test("storefront shortcuts work by name, code, shortened label and full label",()=>{
  const ed={industries:{8111:"Automotive repair and maintenance"}};
  const items=industryChoices(ed,{8111:"Auto repair"});
  for(const query of ["Auto repair","8111",items[0].label,items[0].name]) assert.equal(resolveChoice(items,query)?.code,"8111");
  assert.equal(items[0].label,"Auto repair · 8111");
});
