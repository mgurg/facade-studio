const FALLBACK = '#c9c3b8';               // for the 2 "not in chart" accents
const byCode = Object.fromEntries(DATA.map(c=>[c.code,c]));
const root = document.documentElement;

/* ---------- favorites (persisted in localStorage) ---------- */
const FAVKEY = 'jotun-favs';
let favs = {sets:[], colors:[]};
try{
  const st = JSON.parse(localStorage.getItem(FAVKEY)||'{}');
  if(Array.isArray(st.sets)) favs.sets = st.sets;
  if(Array.isArray(st.colors)) favs.colors = st.colors;
}catch(e){}
let favOnly = false;
function saveFavs(){ try{ localStorage.setItem(FAVKEY, JSON.stringify(favs)); }catch(e){} }
function toggleFav(kind,id){
  const arr = favs[kind], i = arr.indexOf(id);
  if(i<0) arr.push(id); else arr.splice(i,1);
  saveFavs(); updateFavBtn();
}
function updateFavBtn(){
  const n = favs.sets.length + favs.colors.length;
  document.getElementById('favToggle').textContent = '★ ' + t('favorites') + (n ? ' · '+n : '');
}
function favStar(kind,id){
  return `<button class="fav${favs[kind].includes(id)?' on':''}" title="${t('favAddRemove')}">★</button>`;
}
function wireFav(el,kind,id,rerender){
  el.querySelector('.fav').onclick = e=>{
    e.stopPropagation();
    toggleFav(kind,id);
    e.target.classList.toggle('on', favs[kind].includes(id));
    if(favOnly) rerender();
  };
}

/* ---------- scene painting ---------- */
function accHex(a){ return a.hex || FALLBACK; }
function codeNum(code){ return String(code).replace('Demidekk ',''); }
function renderAcc(items){
  const acc = document.getElementById('acc');
  acc.innerHTML = '';
  items.forEach(([role,a],i)=>{
    const known = byCode[codeNum(a.code)];
    const el = document.createElement('div');
    el.className = 'a ' + (i===0 ? 'f' : 'd');
    el.style.setProperty('--c', accHex(a));
    el.innerHTML = `<div class="sw"></div><div class="r">${role}</div>
        <div class="n">${a.name}</div>
        <div class="c">${a.code}${a.hex?'':' · '+t('offChart')}</div>`;
    if(known) el.onclick = ()=>select(known.code);
    else el.style.cursor='default';
    acc.appendChild(el);
  });
}
/* desktop-only hex strip in the badge: facade + both supporting colours, click to copy */
function copyText(s){
  if(navigator.clipboard && navigator.clipboard.writeText) return navigator.clipboard.writeText(s);
  return new Promise(res=>{
    const ta = document.createElement('textarea');
    ta.value = s; document.body.appendChild(ta); ta.select();
    document.execCommand('copy'); ta.remove(); res();
  });
}
function renderSelHex(items){
  const box = document.getElementById('selHex');
  box.innerHTML = '';
  items.forEach(([label,hex,sw])=>{
    const el = document.createElement(hex ? 'button' : 'span');
    el.innerHTML = `<i style="--c:${sw}"></i><em>${label} ${hex || t('offChart')}</em>`;
    if(hex){
      el.type = 'button'; el.title = t('copyHex');
      el.onclick = ()=>copyText(hex).then(()=>{
        const em = el.querySelector('em');
        em.textContent = '✓ ' + t('copied');
        setTimeout(()=>{ em.textContent = `${label} ${hex}`; }, 1100);
      });
    }
    box.appendChild(el);
  });
}
function paint(c){
  root.style.setProperty('--a1', accHex(c.accents[0]));
  root.style.setProperty('--a2', accHex(c.accents[1]));
  document.querySelector('.wall').style.setProperty('--c', c.hex);
  document.getElementById('selSw').style.setProperty('--c', c.hex);
  document.getElementById('selN').textContent = c.name;
  document.getElementById('selC').textContent = c.code + ' · ' + c.hex;
  document.getElementById('selD').textContent = c.desc;
  renderAcc([[t('roleFascia'), c.accents[0]], [t('door'), c.accents[1]]]);
  renderSelHex([[t('barFacade'), c.hex, c.hex],
                [t('barTrim'), c.accents[0].hex, accHex(c.accents[0])],
                [t('door'), c.accents[1].hex, accHex(c.accents[1])]]);
  document.querySelectorAll('.chip').forEach(ch=>ch.classList.toggle('on', ch.dataset.code===c.code));
}
function select(code){
  current = code; currentSet = null; paint(byCode[code]);
  document.querySelectorAll('.setcard').forEach(el=>el.classList.remove('on'));
}

/* ---------- ready-made sets ---------- */
function applySet(s){
  const wcode = codeNum(s.fac.code), m = byCode[wcode];
  document.querySelector('.wall').style.setProperty('--c', s.fac.c);
  document.getElementById('selSw').style.setProperty('--c', s.fac.c);
  document.getElementById('selN').textContent = m ? m.name : s.fac.name;
  document.getElementById('selC').textContent = s.fac.code + ' · ' + s.fac.c;
  const ts = tSet(s);
  document.getElementById('selD').textContent = ts.name + ' — ' + ts.tag;
  root.style.setProperty('--a1', s.det.c);
  root.style.setProperty('--a2', s.door.c);
  renderAcc([[t('roleFasciaTrim'), {hex:s.det.c, name:s.det.name, code:s.det.code}],
             [t('door'), {hex:s.door.c, name:s.door.name, code:s.door.code}]]);
  renderSelHex([[t('barFacade'), s.fac.c, s.fac.c],
                [t('barTrim'), s.det.c, s.det.c],
                [t('door'), s.door.c, s.door.c]]);
  current = m ? wcode : null;
  document.querySelectorAll('.chip').forEach(ch=>ch.classList.toggle('on', !!m && ch.dataset.code===wcode));
  const slug = ROOFMAP[s.roof.name];
  if(slug){
    const match = r=>r.file.includes('_'+slug+'.jpg');
    let ri = ROOFS.findIndex(r=>r.model==='Karat XXL' && match(r));   // prefer Karat XXL
    if(ri<0) ri = ROOFS.findIndex(match);                             // fall back to E 58 SL
    if(ri>=0) selectRoof(ri);
  }
  const ral = (s.win.code.match(/\d{4}/)||[])[0];
  if(ral){ const wi = WINS.findIndex(w=>w.ral===ral); if(wi>=0) selectWindow(ral); }
  currentSet = s.name;
  document.querySelectorAll('.setcard').forEach(el=>el.classList.toggle('on', el.dataset.name===s.name));
}
function renderSets(){
  const box = document.getElementById('sets'); box.innerHTML = '';
  const list = favOnly ? SETS.filter(s=>favs.sets.includes(s.name)) : SETS;
  if(!list.length){
    box.innerHTML = `<div class="empty">${t('emptySets')}</div>`;
    return;
  }
  list.forEach(s=>{
    const el = document.createElement('div'); el.className = 'setcard';
    el.dataset.name = s.name;
    const ts = tSet(s);
    const winName = tWin((s.win.code.match(/\d{4}/)||[])[0], s.win.name);
    el.innerHTML = `<div class="bars">
        <span style="background:${s.roof.c}" title="${t('barRoof')}: ${s.roof.name}"></span>
        <span style="background:${s.fac.c}" title="${t('barFacade')}: ${s.fac.name}"></span>
        <span style="background:${s.det.c}" title="${t('barTrim')}: ${s.det.name}"></span>
        <span style="background:${s.win.c}" title="${t('barWindows')}: ${winName}"></span>
        <span style="background:${s.door.c}" title="${t('door')}: ${s.door.name}"></span>
      </div>
      <div class="nm">${ts.name}</div><div class="tg">${ts.tag}</div>${favStar('sets',s.name)}`;
    if(s.name===currentSet) el.classList.add('on');
    el.onclick = ()=>applySet(s);
    wireFav(el,'sets',s.name,renderSets);
    box.appendChild(el);
  });
}

/* ---------- palette grid + tabs ---------- */
let filter = 'all';
function renderGrid(){
  const grid = document.getElementById('grid');
  grid.innerHTML = '';
  const list = DATA.filter(c=> (favOnly || filter==='all' || c.family===filter) && (!favOnly || favs.colors.includes(c.code)));
  const cnt=document.getElementById('count'); if(cnt) cnt.textContent = '· ' + list.length;
  if(favOnly && !list.length){
    grid.innerHTML = `<div class="empty">${t('emptyColors')}</div>`;
    return;
  }
  list.forEach(c=>{
    const d = document.createElement('div');
    d.className = 'chip'; d.dataset.code = c.code;
    d.style.setProperty('--c', c.hex);
    d.innerHTML = `<div class="sw"></div>
      <div class="meta"><div class="n">${c.name}</div><div class="c">${c.code}</div></div>${favStar('colors',c.code)}`;
    d.onclick = ()=>select(c.code);
    wireFav(d,'colors',c.code,renderGrid);
    if(c.code===current) d.classList.add('on');
    grid.appendChild(d);
  });
}
function renderTabs(){
  const fams = [...new Set(DATA.map(c=>c.family))];
  const order = ['white','beige','grey','black','blue','green','yellow','brown','red'];
  fams.sort((a,b)=>order.indexOf(a)-order.indexOf(b));
  const tabs = document.getElementById('tabs');
  const mk = (id,label)=>{
    const b = document.createElement('button');
    b.textContent = label; b.dataset.f = id;
    if(id===filter) b.classList.add('on');
    b.onclick = ()=>{ filter=id; renderTabs(); renderGrid(); };
    tabs.appendChild(b);
  };
  tabs.innerHTML='';
  mk('all',t('all'));
  fams.forEach(f=>mk(f, tFam(f)));
}

/* ---------- roof picker (textures used as-is, colours preserved) ---------- */
let roofSel = ROOFS.findIndex(r=>r.model==='Karat XXL' && /^Czerwień/.test(r.color));
if(roofSel<0) roofSel = Math.max(0, ROOFS.findIndex(r=>/^Czerwień/.test(r.color)));
function selectRoof(i){
  roofSel = i; const r = ROOFS[i];
  document.getElementById('roof').style.backgroundImage = `url('${r.file}')`;
  document.getElementById('roofName').textContent = r.model + ' · ' + tRoofColor(r.color);
  document.querySelectorAll('.roofs .r').forEach((el,j)=>el.classList.toggle('on', j===i));
}
function renderRoofs(){
  const box = document.getElementById('roofs'); box.innerHTML = '';
  ROOFS.forEach((r,i)=>{
    const el = document.createElement('div');
    el.className = 'r'; el.style.backgroundImage = `url('${r.file}')`;
    el.title = r.model + ' · ' + tRoofColor(r.color);
    el.onclick = ()=>selectRoof(i);
    box.appendChild(el);
  });
}

/* ---------- window picker ---------- */
let winRal = '7016';                     // Anthracite grey (default)
function selectWindow(ral){
  winRal = ral;
  const w = WINS.find(x=>x.ral===ral);
  document.getElementById('winimg').src = w.file;
  document.getElementById('winName').textContent = w.ral + ' · ' + tWin(w.ral, w.name);
  document.querySelectorAll('.wins .w').forEach(el=>el.classList.toggle('on', el.dataset.ral===ral));
}
function renderWindows(){
  const box = document.getElementById('wins');
  box.innerHTML = '';
  WINS.forEach(w=>{
    const el = document.createElement('div');
    el.className = 'w'; el.dataset.ral = w.ral;
    el.style.setProperty('--c', w.sw);
    el.title = 'RAL ' + w.ral + ' ' + tWin(w.ral, w.name);
    el.onclick = ()=>selectWindow(w.ral);
    box.appendChild(el);
  });
}

/* ---------- controls ---------- */
let view = 'sets';
function updateView(){
  document.querySelectorAll('#viewToggle button').forEach(x=>x.classList.toggle('on', !favOnly && x.dataset.v===view));
  document.getElementById('favToggle').classList.toggle('on', favOnly);
  document.getElementById('sets').style.display = (favOnly || view==='sets') ? '' : 'none';
  document.getElementById('grid').style.display = (favOnly || view==='pal') ? 'grid' : 'none';
  document.getElementById('tabs').style.display = (!favOnly && view==='pal') ? 'flex' : 'none';
  document.getElementById('favSecSets').style.display = favOnly ? '' : 'none';
  document.getElementById('favSecPal').style.display = favOnly ? '' : 'none';
  renderSets(); renderGrid();
}
document.getElementById('viewToggle').addEventListener('click',e=>{
  const b=e.target.closest('button'); if(!b) return;
  view = b.dataset.v; favOnly = false;
  updateView();
});
document.getElementById('tex').addEventListener('click',e=>{
  const b = e.target.closest('button'); if(!b) return;
  root.style.setProperty('--tex', `url('facade/tex/${b.dataset.t}.jpg')`);
  document.querySelectorAll('#tex button').forEach(x=>x.classList.toggle('on',x===b));
});
document.getElementById('light').addEventListener('input',e=>{
  root.style.setProperty('--light', e.target.value/100);
});
document.getElementById('favToggle').addEventListener('click',()=>{
  favOnly = !favOnly;
  updateView();
});
document.getElementById('doorToggle').addEventListener('click',e=>{
  const b=e.target.closest('button'); if(!b) return;
  document.querySelector('.door').style.display = b.dataset.d==='1' ? '' : 'none';
  document.querySelectorAll('#doorToggle button').forEach(x=>x.classList.toggle('on',x===b));
});

/* ---------- init ---------- */
let current = '9918';                    // Klassisk Hvit
let currentSet = null;
document.querySelector('#viewToggle [data-v="sets"]').textContent = t('sets') + ' · ' + SETS.length;
document.querySelector('#viewToggle [data-v="pal"]').textContent = t('palette') + ' · ' + DATA.length;
renderTabs(); renderGrid(); renderWindows(); renderRoofs(); renderSets(); updateFavBtn();
select(current); selectWindow(winRal); selectRoof(roofSel);
