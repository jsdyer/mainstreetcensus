// Build once per edition. Keep each published boundary (including duplicate
// place names) distinct, even when a visitor searches without accents.
const fold = value => value.normalize("NFKD").toLowerCase()
  .replace(/\p{M}+/gu, "").replace(/['’]/g, "")
  .replace(/[^\p{L}\p{N}]+/gu, " ").trim();

const provinces = {
  BC:"British Columbia", AB:"Alberta", SK:"Saskatchewan", MB:"Manitoba",
  ON:"Ontario", QC:"Quebec", NB:"New Brunswick", NS:"Nova Scotia",
  PE:"Prince Edward Island PEI", NL:"Newfoundland and Labrador",
  YT:"Yukon", NT:"Northwest Territories NWT", NU:"Nunavut"
};

export function placeChoices(options) {
  return options.map(({code,label}) => {
    const metro = code.length === 3;
    const name = label.split(" · ")[0];
    const province = metro ? "" : name.slice(-2);
    const base = metro ? name.replace(/ metro area$/, "") : name.split(", ").slice(0,-1).join(", ");
    const plain = base.replace(/^(?:City|Township) of /, "").replace(/ Regional Municipality$/, "");
    const boundary = metro ? "Metro area" : "Census subdivision";
    return {code,label,name,meta:boundary+" · "+code,
      exact:[code,fold(label),fold(name),fold(base),fold(plain),fold(plain+" "+province),
        fold(plain+" "+(metro ? "metro" : provinces[province] || ""))],
      search:fold([label,boundary,provinces[province]].join(" "))};
  });
}

export function industryChoices(edition, shortNames={}) {
  const names=new Map();
  for (const name of Object.values(edition.industries)) {
    const key=fold(name);
    names.set(key,(names.get(key) || 0)+1);
  }
  return Object.entries(edition.industries).map(([code,name]) => {
    const alias = fold(edition.aliases?.[code] || "");
    const label=shortNames[code] ? shortNames[code]+" · "+code :
      names.get(fold(name))>1 ? name+" ("+code+")" : name;
    return {code,label,name,meta:"NAICS "+code,alias,
      exact:[code,fold(label),fold(shortNames[code] || ""),fold(name),fold(name+" "+code)],search:fold(label+" "+name+" "+code+" "+alias)};
  }).sort((a,b)=>a.name.localeCompare(b.name,"en-CA"));
}

export function resolveChoice(items,text) {
  const term = fold(text);
  if (!term) return null;
  // A published code takes precedence over any numeric community name.
  const codeMatch = items.find(item=>item.code===term);
  if (codeMatch) return codeMatch;
  const exact = items.filter(item=>item.exact.includes(term));
  if (exact.length) return exact.length===1 ? exact[0] : null;
  // Only complete alias words are eligible. Never commit a partial match.
  const aliases = items.filter(item=>item.alias && (" "+item.alias+" ").includes(" "+term+" "));
  return aliases.length===1 ? aliases[0] : null;
}

export function suggestions(items,text) {
  const term = fold(text);
  if (!term) return items;
  const words = term.split(" ");
  const matches = items.filter(item => words.every(word=>item.search.includes(word)));
  const rank = item => item.code===term ? 0 : item.exact.includes(term) ? 1 :
    item.search.startsWith(term) || item.code.startsWith(term) ? 2 :
    (" "+item.search+" ").includes(" "+term+" ") ? 3 : 4;
  return matches.sort((a,b)=>rank(a)-rank(b));
}

function element(tag,cls,text) {
  const child = document.createElement(tag);
  child.className=cls;
  if (text) child.textContent=text;
  return child;
}

// A single popup outside the form keeps long names readable even when the
// form has narrow columns. Keyboard focus stays in the edit field.
export function setupPickers() {
  const byId = id=>document.getElementById(id);
  const select = byId("industry");
  const search = element("input","industry-search");
  search.id="industry-search";
  search.setAttribute("aria-label","Search industries");
  search.placeholder="Industry or NAICS code";
  search.autocomplete="off";
  const holder = element("div","industry-picker");
  select.before(holder);
  const browse = element("div","industry-browse");
  browse.append(select);
  holder.append(search,browse);
  select.title="Browse all industries";
  const popup = element("div","choice-popup");
  popup.hidden=true;
  const caption = element("div","choice-caption");
  const list = element("div","choice-list");
  list.id="census-choices";
  list.setAttribute("role","listbox");
  const status = element("span","sr");
  status.setAttribute("role","status");
  popup.append(caption,list);
  document.body.append(popup,status);

  let places=[], industries=[], totals={}, active, rows=[], index=-1;
  function syncIndustry() {
    const selected=industries.find(item=>item.code===select.value);
    search.value=selected?.label || "";
    search.title=selected?.name || "";
    search.removeAttribute("aria-invalid");
    search.scrollLeft=0;
  }
  select.addEventListener("change",syncIndustry,true);

  function position() {
    if (!active) return;
    const box=active.getBoundingClientRect(), view=window.visualViewport;
    const top=view?.offsetTop || 0, left=view?.offsetLeft || 0;
    const available=view?.width || innerWidth;
    const width=Math.min(available-20,Math.max(300,box.width));
    const above=box.top-top-12, below=top+(view?.height || innerHeight)-box.bottom-12;
    const flip=below<200 && above>below;
    Object.assign(popup.style,{
      width:width+"px",
      maxHeight:Math.max(104,Math.min(335,flip ? above : below))+"px",
      left:Math.max(left+10,Math.min(box.left,left+available-width-10))+"px",
      top:(flip ? box.top-5 : box.bottom+5)+"px",
      transform:flip ? "translateY(-100%)" : ""
    });
  }
  function close() {
    if (!active) return;
    active.removeAttribute("aria-activedescendant");
    active.setAttribute("aria-expanded","false");
    active=null;
    popup.hidden=true;
    status.textContent="";
    window.removeEventListener("scroll",position,true);
    window.removeEventListener("resize",position);
    window.visualViewport?.removeEventListener("resize", position);
    window.visualViewport?.removeEventListener("scroll", position);
  }
  function show(input,query=input.value,message="") {
    const group = input===search;
    const matches = suggestions(group ? industries : places,query);
    rows=matches.slice(0,12);
    index=-1;
    active=input;
    input.setAttribute("aria-expanded","true");
    input.removeAttribute("aria-activedescendant");
    list.setAttribute("aria-label",group ? "Matching industries" : "Matching places");
    list.replaceChildren(...rows.map((item,i)=>{
      const row=element("div","choice-row");
      row.id="census-option-"+i;
      row.setAttribute("role","option");
      row.setAttribute("aria-selected","false");
      const n = totals[item.code];
      const sizes = group || n==null ? "" : " · "+n.toLocaleString("en-CA")+" employer location"+(n===1 ? "" : "s");
      row.append(element("span","choice-name",item.name),element("span","choice-meta",item.meta+sizes));
      row.addEventListener("click",()=>pick(item));
      return row;
    }));
    const result = !rows.length ? (group ? "No matches. Try a word or a four-digit code." : "No matches. Try a shorter name or a boundary code.") :
      matches.length>rows.length ? "First "+rows.length+" of "+matches.length.toLocaleString("en-CA")+" · Type to narrow" :
      matches.length===1 ? "1 match" : matches.length+" matches";
    caption.textContent=message || result;
    status.textContent=caption.textContent;
    popup.hidden=false;
    list.scrollTop=0;
    position();
    window.addEventListener("scroll",position,true);
    window.addEventListener("resize",position);
    window.visualViewport?.addEventListener("resize",position);
    window.visualViewport?.addEventListener("scroll",position);
  }
  function pick(item) {
    const input=active;
    close();
    input.value=item.label;
    input.scrollLeft=0;
    input.removeAttribute("aria-invalid");
    if (input===search) {
      select.value=item.code;
      select.dispatchEvent(new Event("change",{bubbles:true}));
    } else {
      input.dispatchEvent(new Event("change",{bubbles:true}));
    }
  }
  function move(step) {
    if (!rows.length) return;
    if (index>=0) list.children[index].setAttribute("aria-selected","false");
    index=index===-1 && step<0 ? rows.length-1 : (index+step+rows.length)%rows.length;
    const option=list.children[index];
    option.setAttribute("aria-selected","true");
    active.setAttribute("aria-activedescendant",option.id);
    if (option.offsetTop<list.scrollTop) list.scrollTop=option.offsetTop;
    if (option.offsetTop+option.offsetHeight>list.scrollTop+list.clientHeight)
      list.scrollTop=option.offsetTop+option.offsetHeight-list.clientHeight;
  }
  popup.addEventListener("mousedown",event=>event.preventDefault());
  for (const input of [byId("area-a"),byId("area-b"),search]) {
    input.removeAttribute("list");
    input.setAttribute("role","combobox");
    input.setAttribute("aria-controls",list.id);
    input.setAttribute("aria-autocomplete","list");
    input.setAttribute("aria-expanded","false");
    input.spellcheck=false;
    input.addEventListener("focus",()=>{
      input.select();
      if (input.hasAttribute("aria-invalid")) show(input);
    });
    input.addEventListener("input",()=>{
      input.removeAttribute("aria-invalid");
      show(input);
    });
    input.addEventListener("blur",()=>{
      if (active===input) close();
      input.scrollLeft=0;
    });
    input.addEventListener("keydown",event=>{
      if (event.isComposing) return;
      if (event.key==="Escape") {
        if (active) event.preventDefault();
        close();
        if (input===search) syncIndustry();
      } else if (event.key==="ArrowDown" || event.key==="ArrowUp") {
        event.preventDefault();
        if (!active) show(input);
        move(event.key==="ArrowDown" ? 1 : -1);
      } else if (event.key==="Enter" && active && index>=0) {
        event.preventDefault();
        pick(rows[index]);
      }
    });
  }
  return {
    refresh(opts,edition,bases={}) {
      close();
      totals=bases;
      places=placeChoices(opts);
      const shortNames=Object.fromEntries(Array.from(document.querySelectorAll("[data-shop]:enabled"),
        shop=>[shop.value,shop.textContent.trim()]));
      industries=industryChoices(edition,shortNames);
      for (const id of ["area-a","area-b"]) byId(id).removeAttribute("aria-invalid");
      syncIndustry();
    },
    totals(bases) { totals=bases; },
    syncIndustry,
    validIndustry() {
      const item=resolveChoice(industries,search.value);
      if (!item) {
        search.setAttribute("aria-invalid","true");
        search.focus();
        show(search,search.value,"Choose an industry or press Escape to restore.");
        return false;
      }
      select.value=item.code;
      syncIndustry();
      close();
      return true;
    },
    resolve(input) {
      const item=resolveChoice(places,input.value);
      if (!item) {
        input.setAttribute("aria-invalid","true");
        // Enter can leave focus in the same field, without firing focus again.
        if (input===document.activeElement) show(input);
        return null;
      }
      input.removeAttribute("aria-invalid");
      if (active===input) close();
      input.value=item.label;
      return item.code;
    }
  };
}
