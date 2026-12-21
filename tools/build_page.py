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
// Βάση SmartBet: διαβάζει το data/bundle.json του server (ενημέρωση κάθε 2 ώρες από το Agones)· δελτία, αγαπημένες και κατάσταση live μένουν στο κινητό.
window.SBDB=(()=>{const LOCAL=new Set(['slips','favs','live','analysis']);let B={},etag='',subs=[],loaded=false;
 const lsk=p=>'sbdb:'+p,lsget=p=>{try{return JSON.parse(localStorage.getItem(lsk(p))||'null')}catch(e){return null}};
 const get=p=>LOCAL.has(p.split('/')[0])?lsget(p):(B[p]??null);
 const ids=c=>{const o=new Set();if(LOCAL.has(c)){for(let i=0;i<localStorage.length;i++){const k=localStorage.key(i)||'';if(k.startsWith('sbdb:'+c+'/'))o.add(k.slice(6+c.length))}}else for(const p of Object.keys(B))if(p.startsWith(c+'/'))o.add(p.slice(c.length+1));return [...o]};
 const snapDoc=p=>{const v=get(p);return {exists:v!=null,id:p.split('/').pop(),data:()=>v}};
 const snapColl=c=>({docs:ids(c).map(id=>({id,data:()=>get(c+'/'+id)})).filter(d=>d.data()!=null)});
 const fire=(only)=>{for(const x of subs){if(only&&!(x.p===only||only.startsWith(x.p+'/')))continue;try{x.cb(x.coll?snapColl(x.p):snapDoc(x.p))}catch(e){console.error(e)}}};
 const sub=(p,coll,cb)=>{const x={p,coll,cb};subs.push(x);if(loaded||LOCAL.has(p.split('/')[0]))setTimeout(()=>{try{cb(coll?snapColl(p):snapDoc(p))}catch(e){console.error(e)}},0);return ()=>{subs=subs.filter(y=>y!==x)}};
 async function pull(){try{const r=await fetch('data/bundle.json',{cache:'no-cache',headers:etag?{'If-None-Match':etag}:{}});
  if(r.status===304)return;if(!r.ok)throw new Error(r.status);const j=await r.json();etag=r.headers.get('ETag')||'';B=j.docs||{};window.SB_UPDATED=j.updated;loaded=true;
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
open(out, 'w', encoding='utf-8').write(s)
print('ok', len(s))
