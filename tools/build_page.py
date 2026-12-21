#!/usr/bin/env python3
"""Φτιάχνει τη σελίδα του SmartBet (web/app.html) από την εφαρμογή Κουπόνι (index.html):
ίδιες καρτέλες και ίδιοι υπολογισμοί, αλλά τα δεδομένα έρχονται από τον server (data/bundle.json + live.json)
αντί για τη βάση του Claude. Δελτία και αγαπημένες κρατιούνται στο κινητό του καθενός."""
import sys
src, out = sys.argv[1], sys.argv[2]
s = open(src, encoding='utf-8').read()

def rep(old, new, count=1):
    global s
    n = s.count(old)
    if n != count: sys.exit(f'αναμενόταν {count} φορές, βρέθηκε {n}: {old[:80]!r}')
    s = s.replace(old, new)

SHIM = r'''<script>
window.SBSRV=true;
// Βάση SmartBet: data/bundle.json (ενημέρωση Claude) + data/cpl.json (ΟΠΑΠ και Agones από τον Chrome του χρήστη, κάθε 10 λεπτά)· δελτία, αγαπημένες και κατάσταση live μένουν στο κινητό.
window.SBDB=(()=>{const LOCAL=new Set(['slips','favs','live','analysis']);let B={},B0={},AG={},etag='',aetag='',subs=[],loaded=false;
 const lsk=p=>'sbdb:'+p,lsget=p=>{try{return JSON.parse(localStorage.getItem(lsk(p))||'null')}catch(e){return null}};
 const get=p=>LOCAL.has(p.split('/')[0])?lsget(p):(B[p]??null);
 const ids=c=>{const o=new Set();if(LOCAL.has(c)){for(let i=0;i<localStorage.length;i++){const k=localStorage.key(i)||'';if(k.startsWith('sbdb:'+c+'/'))o.add(k.slice(6+c.length))}}else for(const p of Object.keys(B))if(p.startsWith(c+'/'))o.add(p.slice(c.length+1));return [...o]};
 const snapDoc=p=>{const v=get(p);return {exists:v!=null,id:p.split('/').pop(),data:()=>v}};
 const snapColl=c=>({docs:ids(c).map(id=>({id,data:()=>get(c+'/'+id)})).filter(d=>d.data()!=null)});
 const fire=(only)=>{for(const x of subs){if(only&&!(x.p===only||only.startsWith(x.p+'/')))continue;try{x.cb(x.coll?snapColl(x.p):snapDoc(x.p))}catch(e){console.error(e)}}};
 const sub=(p,coll,cb)=>{const x={p,coll,cb};subs.push(x);if(loaded||LOCAL.has(p.split('/')[0]))setTimeout(()=>{try{cb(coll?snapColl(p):snapDoc(p))}catch(e){console.error(e)}},0);return ()=>{subs=subs.filter(y=>y!==x)}};
 async function pull(){try{const r=await fetch('data/bundle.json',{cache:'no-cache',headers:etag?{'If-None-Match':etag}:{}});
  let ch=false;if(r.status!==304){if(!r.ok)throw new Error(r.status);const j=await r.json();etag=r.headers.get('ETag')||'';B0=j.docs||{};window.SB_UPDATED=j.updated;ch=true}
  try{const a=await fetch('data/cpl.json',{cache:'no-cache',headers:aetag?{'If-None-Match':aetag}:{}});if(a.ok&&a.status!==304){aetag=a.headers.get('ETag')||'';AG=await a.json();ch=true}}catch(e){}
  if(!ch)return;B={...B0};for(const [d,doc] of Object.entries(AG.coupons||{})){const k='coupons/'+d;if(doc&&doc.matches&&(!B[k]||String(doc.updated||'')>=String(B[k].updated||'')))B[k]=doc}
  for(const [d,doc] of Object.entries(AG.markets||{})){const k='markets/'+d;B[k]={...(B[k]||{}),...doc,m:{...((B[k]||{}).m||{}),...(doc.m||{})}}}loaded=true;
  for(const x of subs)if(!LOCAL.has(x.p.split('/')[0]))try{x.cb(x.coll?snapColl(x.p):snapDoc(x.p))}catch(e){console.error(e)}}catch(e){console.warn('bundle',e)}}
 pull();setInterval(()=>{if(!document.hidden)pull()},60000);document.addEventListener('visibilitychange',()=>{if(!document.hidden)pull()});
 const doc=p=>({onSnapshot:(cb)=>sub(p,false,cb),get:async()=>snapDoc(p),
  set:async(v,o)=>{if(!LOCAL.has(p.split('/')[0]))return;const nv=o&&o.merge?{...(lsget(p)||{}),...v}:v;localStorage.setItem(lsk(p),JSON.stringify(nv));fire(p)},
  delete:async()=>{localStorage.removeItem(lsk(p));fire(p)}});
 return {doc,collection:c=>({onSnapshot:(cb)=>sub(c,true,cb),doc:id=>doc(c+'/'+id)})}})();
</script>
'''
rep('<script>', SHIM + '<script>')
rep("db=await window.claude?.use?.('db');", 'db=window.SBDB;')
rep("try{sample=await window.claude?.use?.('sample');if(sample){lim=await sample.limits()||{}}}catch(e){sample=null}", 'sample=null;')
# Ζωντανά σκορ: από το live.json του server αντί για τη σύνδεση Parallel Search
rep("async function fsFetch(manual,wantIn){if(S.fsBusy)return;const want=wantIn||slipLiveSel();if(!want.length&&!manual)return;\n try{if(!mcp)mcp=await window.claude?.use?.('mcp')}catch(e){mcp=null}if(!mcp){S.fsErr='no_mcp';renderSlips();return}",
    "async function fsFetch(manual,wantIn){if(S.fsBusy)return;const want=wantIn||sbAllStarted();if(!want.length&&!manual)return;")
a = s.index("  const urls=['https://www.flashscore.mobi/?v='")
b = s.index("  if(RD[today].length<20&&")
s = s[:a] + r"""  const LJ=await (await fetch('live.json?'+Date.now(),{cache:'no-store'})).json();
  const cet=t=>{if(!t)return null;const [H,M]=t.split(':').map(Number);const z=(H*60+M-60+1440)%1440;return String(Math.floor(z/60)).padStart(2,'0')+':'+String(z%60).padStart(2,'0')};
  const cv=r=>({id:r.id,h:r.h,a:r.a,hg:r.hg,ag:r.ag,st:r.st==='fin'?'FT':r.st==='ht'?'HT':r.st==='live'?(r.min||null):null,t:(r.st==='live'||r.st==='ht')?null:cet(r.t)});
  const RD={};for(const [d,rows] of Object.entries(LJ.days||{}))RD[d]=(rows||[]).map(cv);RD[today]=RD[today]||[];
""" + s[b:]
rep("S.fsAt=nowIso;S.fsErr=null;fsBack=0;saveFsLive()}", "S.fsAt=nowIso;S.fsErr=null;fsBack=0;saveFsLive();sbMergeSc()}")
rep("let fsTick=0;setInterval(()=>{if(document.hidden)return;const h=location.hash||'';if(h!=='#deltia'&&h!=='#apot'&&!slipLiveSel().length)return;",
    "let fsTick=0;setInterval(()=>{if(document.hidden)return;const h=location.hash||'';")
rep("S.sc=o;S.scu=u;", "S.sc=o;S.scu=u;sbMergeSc(true);")
rep("async function liveNowTrigger(){", "async function liveNowTrigger(){if(window.SBSRV){S.fsAt=null;await fsFetch(true,sbAllStarted());return}")
rep("async function fireExtra(w){", "async function fireExtra(w){if(window.SBSRV){alert2('Οι tipsters και οι τζίροι ενημερώνονται αυτόματα κάθε 2 ώρες (10:00–22:00).');return}")
HELP = r"""
// SmartBet: όλοι οι αγώνες του κουπονιού που έχουν ξεκινήσει (ή ξεκινούν σε 5΄) παίρνουν σκορ από το Flashscore κάθε λεπτό
function sbAllStarted(){const now=Date.now(),out=[];for(const d of Object.keys(S.coupons||{}))for(const m of (S.coupons[d].matches||[])){const ko=new Date(d+'T'+m.t+':00').getTime();if(!isNaN(ko)&&now>=ko-5*60000&&now<=ko+30*3600000)out.push({d,m,ko})}return out}
// τα σκορ του Flashscore μπαίνουν πάνω από τα σκορ του Agones (που έρχονται κάθε 2 ώρες) όταν είναι πιο πρόσφατα
function sbMergeSc(quiet){let ch=false;for(const [k,f] of Object.entries(S.fsLive||{})){if(!f)continue;const [d,c]=k.split('|');S.sc[d]=S.sc[d]||{};const v=S.sc[d][c];
  if(v&&v[2]==='FT'&&f[2]!=='FT')continue;if(!v||new Date(f[3]||0)>=new Date(v[3]||0)){if(!v||v[0]!==f[0]||v[1]!==f[1]||v[2]!==f[2])ch=true;S.sc[d][c]=f}}
 if(ch&&!quiet){try{renderSB();renderWatchToday();renderFavs();renderCoupon()}catch(e){}}}
window.SBDBG=()=>({fsAt:S.fsAt,n:Object.keys(S.fsLive||{}).length,err:S.fsErr,sc:S.sc,want:sbAllStarted().map(z=>z.d+"|"+z.m.c+" "+z.m.h+"-"+z.m.a)});
"""
rep("/* ---------- boot ---------- */", HELP + "/* ---------- boot ---------- */")
rep("</head>", '<link rel="manifest" href="manifest.json"><meta name="theme-color" content="#0f3d2e">\n</head>')
rep('<h1>Κουπόνι<span>.</span></h1>', '<h1>SmartBet<span>.</span></h1>')
import re
s = re.sub(r'<title>[^<]*</title>', '<title>SmartBet</title>', s, count=1)
import os as _os
SBNEW = open(_os.path.join(_os.path.dirname(_os.path.abspath(__file__)), 'sbnew.js'), encoding='utf-8').read()
rep("/* ---------- boot ---------- */", SBNEW + "\n/* ---------- boot ---------- */")
rep('<a href="#sb" data-v="sb">🆚 SmartBet</a>', '<a href="#stats" data-v="stats">📊 Στατιστικά</a>')
rep("'xx','sb','apot','deltia'].includes(ok0)", "'xx','sb','stats','apot','deltia'].includes(ok0)")
rep('<section class="view" id="v-apot">', '<section class="view" id="v-stats"><iframe id="statsf" title="Στατιστικά Agones" data-src="stats.html?embed=1" style="width:100%;height:calc(100vh - 150px);min-height:520px;border:0;border-radius:14px;background:#f3f5f2"></iframe></section>\n<section class="view" id="v-apot">')
for pat in ['class="k">${m.c}<small>', 'big2">${m.c}</span>']:
    n = s.count(pat); s = s.replace(pat, pat.replace('${m.c}', '${cdx(m.c)}'))
s = s.replace('big2">${p.m.c}</span>', 'big2">${cdx(p.m.c)}</span>').replace('big2">${nx.m.c}</span>', 'big2">${cdx(nx.m.c)}</span>')
rep('<div class="sub">Πρόταση: <b>${ours}</b> · SmartBet: <b>${sbt}</b>', '<div class="sub">Πρόταση: <b>${sbnTxt(d,m)}</b>', 2)
rep("""if(p&&(p.verdict==='play'||p.verdict==='avoid'))h+=`<p>${p.verdict==='play'?'Πρόταση: <b>'+esc(p.pick)+'</b>':'<span class="warn">Αποφυγή</span>'} <button class="lnk" data-goto="${esc(day)}|${m.c}">Ανάλυση ›</button></p>`;""", "h+=sbnBlock(day,m);")
rep("for(const p of picksAll())if(p.st==='play'&&", "for(const p of sbnRows(true).filter(sbnUp).map(r=>({...r,st:r.a.verdict==='play'&&r.q&&r.q.o?'play':'x'})))if(p.st==='play'&&")
def hero(sec, new, keep_tail):
    global s
    a = s.index(f'<section class="view" id="{sec}">'); b = s.index(keep_tail, a)
    s = s[:a] + f'<section class="view" id="{sec}">\n' + new + s[b:]
hero('v-ax', ' <div class="hero"><h2>Αξίζουν</h2><p class="muted">Η ανάλυση SmartBet για όλους τους αγώνες του κουπονιού που δεν έχουν αρχίσει, με σειρά από την πιο σίγουρη. Στοιχεία Flashscore: φόρμα 8 τελευταίων αγώνων πρωταθλήματος, 8 εντός/εκτός, σεζόν, προϊστορία και απουσίες. Οι αποδόσεις δεν κρίνουν την πρόβλεψη· κρύβουν μόνο ό,τι είναι κάτω από 1.30. Πατήστε έναν αγώνα για λεπτομέρειες.</p></div>\n ', '<div id="axlist">')
hero('v-dyn', ' <div class="hero"><h2>🔥 Δυνατοί</h2><p class="muted">Οι ομάδες με εκτίμηση νίκης 55% και πάνω από την ανάλυση SmartBet (πολύ δυνατοί: 70%+). Απόδοση κάτω από 1.30 δεν φαίνεται.</p></div>\n ', '<div id="ldyn">')
hero('v-xx', ' <div class="hero"><h2>Ισοπαλίες (Χ)</h2><p class="muted">Οι αγώνες με τη μεγαλύτερη εκτίμηση ισοπαλίας από την ανάλυση SmartBet.</p></div>\n ', '<div id="lxx">')
hero('v-gkol', ' <div class="hero"><h2>Γκολ</h2><p class="muted">Αγώνες με μεγάλη εκτίμηση γκολ από την ανάλυση SmartBet (αναμενόμενα γκολ από φόρμα, εντός/εκτός, σεζόν και προϊστορία).</p>\n ', '<div class="sbar" id="gsel">')
hero('v-sk', ' <div class="hero">\n  <h2>Αγώνες</h2>\n  <p class="muted">Όλοι οι αγώνες του κουπονιού με την πρόταση SmartBet, με σειρά ημέρας και ώρας.</p>\n  ', '<div class="bar"><button class="btn ghost" id="addAll">')
rep('<a href="#sk" data-v="sk">Αγώνες ΣΚ</a>', '<a href="#sk" data-v="sk">Αγώνες</a>')
CSS = """.nbc{background:var(--card,#fff);border:1px solid var(--line);border-radius:14px;margin:8px 0;overflow:hidden}
.nbtop{display:grid;grid-template-columns:54px 1fr auto;gap:10px;align-items:center;padding:11px;cursor:pointer}
.nbpct{width:54px;height:54px;border-radius:50%!important;padding:0!important;display:grid;place-items:center;font:800 16px system-ui;color:#fff;background:#0f6b45}.nbpct.nbm{background:#3f8a63}.nbpct.nblo{background:#8aa596}
.nbnm{font-weight:800;font-size:16px}.nbsub{font-size:13px;color:var(--mut,#666)}.nblive{color:#d62828}
.nbpick{display:flex;flex-direction:column;align-items:flex-end;gap:2px;text-align:right}.nbpk{font-size:19px;line-height:1.15}.nbod{font-size:13px;opacity:.7}.nbadd{margin-top:4px;border:1px solid #1a8f4e;background:transparent;color:inherit;border-radius:999px;padding:4px 10px;font:600 12px system-ui;min-height:30px}.nbadd.sel{background:#1a8f4e;color:#fff}.nbdays{display:flex;gap:8px;margin:4px 0 10px}.nbdays button{border:1px solid var(--line);background:transparent;color:inherit;border-radius:999px;padding:8px 14px;font:700 15px system-ui;min-height:40px}.nbdays button[aria-pressed=true]{background:#ffd447;color:#122019;border-color:#ffd447}
.nbdet{display:none;border-top:1px solid var(--line);padding:10px 12px 12px;font-size:14px}.nbc.open .nbdet{display:block}
.nbbars{display:grid;grid-template-columns:repeat(5,1fr);gap:6px;margin:2px 0 6px}.nbbars div{background:rgba(127,140,133,.14);border-radius:8px;padding:6px 2px;text-align:center;font-size:12px;color:inherit;opacity:.95}
.nbbars div b{display:block;font-size:15px;color:inherit}.nbbars div.sel{background:rgba(26,143,78,.28);outline:2px solid #1a8f4e}
.nbrow{display:flex;justify-content:space-between;gap:10px;padding:5px 0;border-bottom:1px dashed var(--line)}.nbrow>span:first-child{opacity:.7;flex:1 1 auto;min-width:0}
.nbf{display:inline-flex;gap:3px;flex:none}.nbf i{font-style:normal;width:20px;height:20px;border-radius:5px;display:inline-grid;place-items:center;font-size:12px;font-weight:800;color:#fff}.nbf .w{background:#1a8f4e}.nbf .d{background:#9a8a2a}.nbf .l{background:#c43c3c}
.nbag{display:flex;flex-wrap:wrap;gap:4px;margin-top:4px}.nbag span{background:#fff4c2;color:#5a4800;border-radius:6px;padding:1px 6px;font:600 11.5px system-ui}
.nbagd{background:#fffbe6;border:1px solid #f1e3a1;border-radius:10px;padding:8px 10px;margin:8px 0;font-size:13.5px;line-height:1.5}.nbcp{display:inline-flex;align-items:center;gap:6px;font-size:14px;margin-left:auto}.nbcp input{width:18px;height:18px;accent-color:#1a8f4e}
.nblink{display:inline-block;margin-top:4px;color:#0f6b45;font-weight:700;cursor:pointer;padding:6px 0}.nbred{color:#c43c3c}.nbwhy{background:rgba(127,140,133,.12);border-radius:10px;padding:8px 10px;margin:8px 0;font-size:13.5px}.nbsmall{padding:6px 4px;font-size:14px;border-bottom:1px solid var(--line)}
"""
s = s.replace('</head>', '<meta name="color-scheme" content="light only"><style>' + CSS + ':root,:root[data-theme=dark],html,body{color-scheme:light only!important}</style></head>', 1)
open(out, 'w', encoding='utf-8').write(s)
print('ok', len(s))
