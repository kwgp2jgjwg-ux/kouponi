// ===== SmartBet: η μία ανάλυση (Flashscore + κουπόνι Agones) σε όλες τις καρτέλες =====
const SBN={};let SBNat='';
// αγώνες εκτός κουπονιού ΟΠΑΠ: ψευδο-κωδικός 100000+ (δεν παίζονται με κωδικό στο πρακτορείο)
const cdx=c=>(+c>=100000?'<small style="font-size:11px">εκτός</small>':c);
const cdl=m=>(m.xo||+m.c>=100000?'εκτός κουπονιού':'κωδ. '+m.c);
try{S.onlyCp=localStorage.getItem('sb-onlycp')==='1'}catch(e){}
// Στατιστικά Agones (ομάδες/πρωταθλήματα με τα περισσότερα 1-Χ-2 / Over-Under, Top Facts)
let SBAG=null;
async function sbagLoad(){try{const r=await fetch('data/agstats.json',{cache:'no-cache'});if(r.ok){const j=await r.json();if(!SBAG||SBAG.updated!==j.updated){SBAG=j;SBAG._ix=null;try{renderAx();renderDyn();renderGoals();renderDraws();renderPicks()}catch(e){}}}}catch(e){}}
function sbagIx(){if(!SBAG)return null;if(SBAG._ix)return SBAG._ix;const ix={t:{},l:{}};
 const addT=(k,lbl,kind)=>{(SBAG.x12[k]||SBAG.ou[k]||[]).forEach((r,i)=>{(ix.t[r[0]]=ix.t[r[0]]||[]).push({k,lbl,kind,pct:r[2],n:r[3],c:r[4],rk:i+1})})};
 [['wins','Νίκες','1'],['home_wins','Νίκες εντός','1h'],['away_wins','Νίκες εκτός','1a'],['ties','Χ','X'],['home_ties','Χ εντός','Xh'],['away_ties','Χ εκτός','Xa'],['losses','Ήττες','L'],['home_losses','Ήττες εντός','Lh'],['away_losses','Ήττες εκτός','La'],['over_25','Over 2.5','O'],['under_25','Under 2.5','U']].forEach(x=>addT(...x));
 const addL=(k,lbl,kind)=>{(SBAG.lg[k]||[]).forEach((r,i)=>{(ix.l[r[0]]=ix.l[r[0]]||[]).push({k,lbl,kind,pct:r[2],n:r[3],c:r[4],rk:i+1})})};
 [['x12_X','Πρωτ. με πολλά Χ','X'],['overl_25','Πρωτ. με πολλά Over','O'],['underl_25','Πρωτ. με πολλά Under','U']].forEach(x=>addL(...x));
 SBAG._ix=ix;return ix}
// σήματα για έναν αγώνα: μόνο όσα αφορούν τη σωστή πλευρά (εντός για γηπεδούχο, εκτός για φιλοξενούμενο)
function sbagChips(m){const ix=sbagIx();if(!ix)return [];const out=[];const okT=e=>e.rk<=30,okL=e=>e.rk<=10;
 for(const e of ix.t[m.h]||[])if(okT(e)&&['Xh','1h','Lh','O','U','X'].includes(e.kind))out.push({...e,who:m.h});
 for(const e of ix.t[m.a]||[])if(okT(e)&&['Xa','1a','La','O','U','X'].includes(e.kind))out.push({...e,who:m.a});
 const lgn=String(m.l||'').replace(/\s+/g,' ').trim();for(const [n,L] of Object.entries(ix.l))if(lgn&&(lgn===n||lgn.startsWith(n+':')||n.startsWith(lgn)))for(const e of L)if(okL(e))out.push({...e,who:''});
 return out.sort((x,y)=>x.rk-y.rk)}
function sbagFacts(d,m){if(!SBAG||!SBAG.facts)return [];const u=String(m.u||'').replace('https://www.','https://'),o=[];
 for(const ty of ['1','2','3','4'])for(const f of SBAG.facts[d+'_'+ty]||[])if((u&&f[3]===u)||(f[1]&&f[1]===m.c))o.push({txt:f[4],pt:f[6]});return o}
const sbagHtml=m=>{const C=sbagChips(m);return C.length?`<div class="nbag">${C.slice(0,3).map(e=>`<span>${e.who?esc(e.who)+': ':''}${esc(e.lbl)} ${Math.round(e.pct)}%</span>`).join('')}</div>`:''};
const sbagBoost=(m,kinds)=>sbagChips(m).filter(e=>kinds.includes(e.kind)).length;
const PKN={'1':'Άσσος','Χ':'Ισοπαλία','2':'Διπλό','1Χ':'1Χ','Χ2':'Χ2','Over 2.5':'Over 2.5','GG':'Γκολ-Γκολ'};
async function sbnLoad(){const ymd=x=>new Intl.DateTimeFormat('en-CA',{timeZone:'Europe/Athens'}).format(x);let ch=false;
 for(const k of [-1,0,1]){const d=ymd(new Date(Date.now()+k*864e5));try{const r=await fetch('data/sb_'+d+'.json',{cache:'no-cache'});if(!r.ok)continue;const j=await r.json();
  if(!SBN[d]||SBN[d].updated!==j.updated){SBN[d]=j;ch=true}}catch(e){}}
 if(ch){try{renderAx();renderDyn();renderGoals();renderDraws();renderPicks();renderFavs();renderWatchToday()}catch(e){console.error(e)}}}
setInterval(()=>{if(!document.hidden)sbnLoad()},120000);document.addEventListener('visibilitychange',()=>{if(!document.hidden)sbnLoad()});
setInterval(()=>{if(!document.hidden)sbagLoad()},300000);
function sbStatsTab(){if((location.hash||'')!=='#stats')return;const f=document.getElementById('statsf');if(f&&!f.src)f.src=f.dataset.src}
window.addEventListener('hashchange',sbStatsTab);setTimeout(sbStatsTab,300);
const sbnA=(d,c)=>(((SBN[d]||{}).m||{})[String(c)])||null;
const sbnPP=a=>Math.round(100*((a&&a.pp)||0));
function sbnRows(fromToday){const out=[],td=today();for(const d of Object.keys(SBN).sort()){if(fromToday&&d<td)continue;const c=S.coupons[d];if(!c)continue;
 for(const m of c.matches||[]){if(S.onlyCp&&(m.xo||m.c>=100000))continue;const a=sbnA(d,m.c);if(a)out.push({day:d,m,a,q:a.pick?{k:a.pick,o:a.odd,est:false}:null})}}return out}
const sbnForm=s=>`<span class="nbf">${[...(s||'')].slice(0,8).map(c=>`<i class="${c==='Ν'?'w':c==='Ι'?'d':'l'}">${c}</i>`).join('')}</span>`;
function sbnWhy(m,a){const o=[];
 if(a.pick==='1'||a.pick==='2'){const t=a.pick==='1'?m.h:m.a,f=(a.pick==='1'?a.hf:a.af)||'',v=(a.pick==='1'?a.hhf:a.aaf)||'';
  o.push(`${esc(t)}: ${(f.match(/Ν/g)||[]).length} νίκες στους ${f.length} τελευταίους του πρωταθλήματος, ${(v.match(/Ν/g)||[]).length}/${v.length} ${a.pick==='1'?'εντός':'εκτός'} έδρας.`)}
 if(a.lh!=null)o.push(`Αναμενόμενα γκολ: ${esc(m.h)} ${a.lh} – ${a.la} ${esc(m.a)} (σύνολο ${(a.lh+a.la).toFixed(1)}).`);
 if(a.tops&&a.tops.length)o.push(`Πιθανότερα σκορ με ${esc(PKN[a.pick]||a.pick)}: ${a.tops.map(esc).join(', ')}.`);
 if(a.h2h&&a.h2h.length)o.push(`Προϊστορία (τελευταίες ${a.h2h.length}): ${a.h2hr[0]} νίκες ${esc(m.h)}, ${a.h2hr[1]} ισοπαλίες, ${a.h2hr[2]} νίκες ${esc(m.a)}.`);
 return o.join(' ')}
function sbnDetail(d,m,a){if(!a||a.lh==null)return `<div class="nbwhy">${esc(a&&a.why||'Αναμονή στοιχείων')}</div>`;const P=a.p||{};
 const keys=['1','Χ','2','Over 2.5','GG'],sel=x=>x===a.pick||(a.pick==='1Χ'&&x==='1')||(a.pick==='Χ2'&&x==='2');
 return `<div class="nbbars">${keys.map(x=>`<div class="${sel(x)?'sel':''}">${x==='Over 2.5'?'Over':x}<b>${Math.round((P[x]||0)*100)}%</b></div>`).join('')}</div>
  <div style="font-size:12px;opacity:.65;margin-top:4px">Φόρμα 8 τελευταίων αγώνων πρωταθλήματος — ο πιο πρόσφατος αριστερά</div><div class="nbrow"><span>Φόρμα ${esc(m.h)}</span>${sbnForm(a.hf)}</div>
  <div class="nbrow"><span>Φόρμα ${esc(m.a)}</span>${sbnForm(a.af)}</div>
  <div class="nbrow"><span>${esc(m.h)} εντός</span>${sbnForm(a.hhf)}</div>
  <div class="nbrow"><span>${esc(m.a)} εκτός</span>${sbnForm(a.aaf)}</div>
  <div class="nbrow"><span>Προϊστορία</span><span>${(a.h2h||[]).slice(0,8).map(esc).join(' · ')||'—'}</span></div>
  <div class="nbrow"><span>Απουσίες</span><span>${esc(m.h)}: <b class="${(a.out?.home||[]).length?'nbred':''}">${(a.out?.home||[]).length}</b>${(a.out?.home||[]).length?' ('+esc(a.out.home.join(', '))+')':''}<br>${esc(m.a)}: <b class="${(a.out?.away||[]).length?'nbred':''}">${(a.out?.away||[]).length}</b>${(a.out?.away||[]).length?' ('+esc(a.out.away.join(', '))+')':''}</span></div>
  <div class="nbwhy">${sbnWhy(m,a)}</div>${(()=>{const F=sbagFacts(d,m),C=sbagChips(m);return (C.length||F.length)?`<div class="nbagd"><b>Στατιστικά Agones</b>${C.map(e=>`<div>${e.who?esc(e.who)+' — ':''}${esc(e.lbl)}: ${Math.round(e.pct)}% (${e.c}/${e.n}) · ${e.rk}η θέση</div>`).join('')}${F.map(f=>`<div>• ${esc(f.txt)} <b>[${esc(String(f.pt).replace('X','Χ'))}]</b></div>`).join('')}</div>`:''})()}`}
function sbnCard(r,opts){const {day:d,m,a}=r,o=opts||{},pp=o.pp!=null?o.pp:sbnPP(a),key=d+'|'+m.c,open=(S.nbo||(S.nbo=new Set())).has(key);
 const v=(S.sc[d]||{})[m.c],sc=v?`<b class="nblive">${v[0]}-${v[1]} ${v[2]==='FT'?'τελ.':esc(v[2])}</b> · `:'';
 const k=o.k||a.pick,odd=o.o!==undefined?o.o:a.odd;
 const add=k&&odd?`<button class="nbadd ${inB(m.c,k)?'sel':''}" data-c="${m.c}" data-k="${esc(k)}" data-day="${esc(d)}">${inB(m.c,k)?'✓ στο δελτίο':'＋ δελτίο'}</button>`:'';
 return `<div class="nbc ${open?'open':''}" data-nb="${esc(key)}"><div class="nbtop"><div class="nbpct ${pp>=75?'':pp>=65?'nbm':'nblo'}">${pp}%</div>
  <div class="nbmid"><div class="nbnm">${esc(m.h)} – ${esc(m.a)}</div><div class="nbsub">${sc}${d!==today()?esc(dayName(d))+' ':''}${esc(m.t)} · ${cdl(m)} · ${esc(m.l)}</div>${sbagHtml(m)}</div>
  <div class="nbpick"><b class="nbpk">${esc(o.lbl||PKN[k]||k||'—')}</b><span class="nbod">${odd?'απόδ. '+(+odd).toFixed(2):'—'}</span>${add}</div></div>
  <div class="nbdet">${sbnDetail(d,m,a)}<div class="nblink" role="button" tabindex="0" data-m="${m.c}" data-md="${esc(d)}">Βαθμολογία, αποδόσεις & λεπτομέρειες ›</div></div></div>`}
function sbnDays(rows){const ds=[...new Set(rows.map(r=>r.day))].sort();if(!S.nbday||!ds.includes(S.nbday))S.nbday=ds[0];
 return `<div class="nbdays">${ds.length>1?ds.map(d=>`<button data-nbday="${d}" aria-pressed="${d===S.nbday}">${esc(dayName(d))}</button>`).join(''):''}<label class="nbcp"><input type="checkbox" class="nbcpchk" ${S.onlyCp?'checked':''}> Μόνο κουπόνι ΟΠΑΠ</label></div>`}
document.addEventListener('change',e=>{if(!e.target.classList.contains('nbcpchk'))return;S.onlyCp=e.target.checked;try{localStorage.setItem('sb-onlycp',S.onlyCp?'1':'0')}catch(x){}renderAx();renderDyn();renderGoals();renderDraws();renderPicks()},true);
document.addEventListener('click',e=>{const b=e.target.closest('[data-nbday]');if(!b)return;e.stopPropagation();S.nbday=b.dataset.nbday;renderAx();renderDyn();renderGoals();renderDraws()},true);
document.addEventListener('click',e=>{const b=e.target.closest('.nbadd');if(!b)return;e.stopPropagation();e.preventDefault();const c=+b.dataset.c,k=b.dataset.k,d=b.dataset.day;
 const m=(S.coupons[d]?.matches||[]).find(x=>x.c===c);if(!m)return;const q=mkts(m).find(x=>x.k===k);if(!q)return;
 if(inB(c,k))S.b=S.b.filter(x=>!(x.c===c&&x.p===k));else{S.b=S.b.filter(x=>x.c!==c);S.b.push({c,m:m.h+' - '+m.a,p:k,o:q.o,e:!!q.est,t:m.t,d})}
 S.ks=null;afterB();renderAx();renderDyn();renderGoals();renderDraws();renderPicks()},true);
const sbnLowList=rows=>`<div class="nbc"><div style="padding:10px 12px;font-size:14px;line-height:1.6">${rows.map(r=>`<span data-m="${r.m.c}" data-md="${esc(r.day)}" style="cursor:pointer">${esc(r.m.h)} – ${esc(r.m.a)}: <b>${esc(PKN[r.a.pick]||r.a.pick)}</b> ${sbnPP(r.a)}% (απόδ. ${r.a.odd})</span>`).join('<br>')}</div></div>`;
document.addEventListener('click',e=>{const t=e.target.closest('.nbtop');if(!t||e.target.closest('button'))return;const c=t.closest('.nbc'),k=c.dataset.nb;S.nbo=S.nbo||new Set();S.nbo.has(k)?S.nbo.delete(k):S.nbo.add(k);c.classList.toggle('open')},true);
const sbnUp=r=>!started(r.day,r.m);
function sbnTxt(d,m){const a=sbnA(d,m.c);if(!a)return '—';if(a.pick)return `${esc(PKN[a.pick]||a.pick)} ${sbnPP(a)}%${a.verdict==='low'?' (χαμηλή απόδ.)':''}`;return a.verdict==='avoid'?'χωρίς πρόταση':'—'}
function sbnBlock(d,m){const a=sbnA(d,m.c);if(!a)return '';return `<h3 style="margin-top:12px">Ανάλυση SmartBet</h3>${a.pick?`<p>Πρόταση: <b>${esc(PKN[a.pick]||a.pick)}</b> · εκτίμηση <b>${sbnPP(a)}%</b>${a.odd?' · απόδοση '+f2(a.odd):''}${a.verdict==='low'?' <span class="muted">(κάτω από 1.30, δεν προτείνεται)</span>':''}</p>`:`<p class="muted">${a.verdict==='avoid'?'Χωρίς πρόταση: κανένα σημείο δεν είναι αρκετά σίγουρο.':esc(a.why||'')}</p>`}${sbnDetail(d,m,a)}`}
renderAx=function(){const el=$('axlist');if(!el)return;const all0=sbnRows(true).filter(sbnUp);
 if(!all0.length){el.innerHTML='<div class="empty">Η ανάλυση ετοιμάζεται (στοιχεία Flashscore). Δοκιμάστε σε λίγα λεπτά.</div>';return}
 const dd=sbnDays(all0),all=all0.filter(r=>r.day===S.nbday);
 const play=all.filter(r=>r.a.verdict==='play').sort((x,y)=>(y.a.pp||0)-(x.a.pp||0)),low=all.filter(r=>r.a.verdict==='low'),no=all.filter(r=>r.a.verdict!=='play'&&r.a.verdict!=='low');
 const sysr=play.filter(r=>r.q&&r.q.o).map(r=>({...r,a:{...r.a,data:{p:r.a.pp}}}));
 el.innerHTML=dd+sysBlock(sysr)+`<h3 class="lg" style="font-size:17px">Προτάσεις (${play.length}) — από την πιο σίγουρη</h3>`+(play.map(r=>sbnCard(r)).join('')||'<div class="empty">Καμία πρόταση ακόμη.</div>')
  +(low.length?`<h3 class="lg" style="font-size:17px;margin-top:16px">Κρυμμένες: απόδοση κάτω από 1.30 (${low.length})</h3>`+sbnLowList(low.sort((x,y)=>(y.a.pp||0)-(x.a.pp||0))):'')
  +(no.length?`<details class="an" style="margin-top:12px"><summary>Χωρίς πρόταση (${no.length})</summary>${no.map(r=>`<div class="nbsmall">${esc(r.m.h)} – ${esc(r.m.a)} <span class="muted">· ${esc(r.m.t)} · ${r.a.verdict==='avoid'?'όχι αρκετά σίγουρο':esc(r.a.why||'αναμονή')}</span></div>`).join('')}</details>`:'')};
renderDyn=function(){const el=$('ldyn');if(!el)return;const R=[];const A0=sbnRows(true).filter(sbnUp),dd=sbnDays(A0);
 for(const r of A0.filter(r=>r.day===S.nbday)){const P=r.a.p||{};for(const [k,i] of [['1',0],['2',2]]){const p=P[k]||0;if(p<0.55)continue;const o=r.m.o&&r.m.o.length===3?r.m.o[i]:null;if(o&&o<1.3)continue;R.push({r,k,p,o})}}
 R.sort((x,y)=>y.p-x.p);
 el.innerHTML=dd+(R.length?`<p class="muted">${R.length} ομάδες με εκτίμηση νίκης 55%+ (πολύ δυνατοί: 70%+). Απόδοση κάτω από 1.30 δεν φαίνεται.</p>`+R.map(x=>sbnCard(x.r,{k:x.k,o:x.o,pp:Math.round(x.p*100),lbl:(x.k==='1'?x.r.m.h:x.r.m.a)+' νίκη'})).join(''):'<div class="empty">Καμία ομάδα με αρκετά δυνατή εκτίμηση νίκης αυτή τη μέρα.</div>')};
renderGoals=function(){const el=$('lgkol');if(!el)return;const g=S.gk||'o25',K={o25:['Over 2.5',0.60],gg:['GG',0.60],o15:['Over 1.5',0.78]}[g]||['Over 2.5',0.6];
 const mo=(m,k)=>{if(k==='Over 1.5'){const x=((S.mk||{})[S.nbday]||{})[m.c];if(x&&x.ou15)return x.ou15[0]}const q=mkts(m).find(x=>x.k===k);return q?q.o:null};
 const A0=sbnRows(true).filter(sbnUp),dd=sbnDays(A0);const R=A0.filter(r=>r.day===S.nbday).map(r=>({r,p:(r.a.p||{})[K[0]]||0,b:sbagBoost(r.m,['O'])-sbagBoost(r.m,['U'])})).filter(x=>x.p>=K[1]).sort((x,y)=>(y.p+0.03*y.b)-(x.p+0.03*x.b));
 el.innerHTML=dd+(R.length?`<p class="muted">${R.length} αγώνες με εκτίμηση ${esc(K[0])} ${Math.round(K[1]*100)}%+.</p>`+R.map(x=>sbnCard(x.r,{k:K[0],o:mo(x.r.m,K[0]),pp:Math.round(x.p*100)})).join(''):`<div class="empty">Κανένας αγώνας με εκτίμηση ${esc(K[0])} ${Math.round(K[1]*100)}%+.</div>`)};
renderDraws=function(){const el=$('lxx');if(!el)return;const A0=sbnRows(true).filter(sbnUp),dd=sbnDays(A0);const R=A0.filter(r=>r.day===S.nbday).filter(r=>r.a.p).map(r=>({r,p:r.a.p['Χ']||0,b:sbagBoost(r.m,['X','Xh','Xa'])})).filter(x=>x.p>=0.27).sort((x,y)=>(y.p+0.03*y.b)-(x.p+0.03*x.b)).slice(0,25);
 el.innerHTML=dd+(R.length?`<p class="muted">Οι αγώνες με τη μεγαλύτερη εκτίμηση ισοπαλίας (27%+). Πιο ψηλά όσοι έχουν και στατιστικά Agones για Χ (ομάδα ή πρωτάθλημα με πολλές ισοπαλίες). Ακόμη και τα καλύτερα Χ πιάνουν περίπου 1 στις 3.</p>`+R.map(x=>sbnCard(x.r,{k:'Χ',o:x.r.m.o&&x.r.m.o.length===3?x.r.m.o[1]:null,pp:Math.round(x.p*100)})).join(''):'<div class="empty">Δεν υπάρχουν ακόμη αγώνες με ανάλυση.</div>')};
renderPicks=function(){const el=$('picks');if(!el)return;const rows=sbnRows(true);
 const cp=`<div class="nbdays"><label class="nbcp"><input type="checkbox" class="nbcpchk" ${S.onlyCp?'checked':''}> Μόνο κουπόνι ΟΠΑΠ</label></div>`;
 if(!rows.length){el.innerHTML=cp+'<div class="empty">Η ανάλυση ετοιμάζεται.</div>';return}
 let h=cp,last='';for(const r of rows.sort((x,y)=>x.day.localeCompare(y.day)||tkey(x.m.t).localeCompare(tkey(y.m.t))||x.m.c-y.m.c)){if(r.day!==last){last=r.day;h+=`<h3 class="lg" style="font-size:17px;margin-top:14px">${esc(dayName(r.day))}</h3>`}
  h+=r.a.pick?sbnCard(r):`<div class="nbsmall"><span class="big2">${cdx(r.m.c)}</span> ${esc(r.m.t)} · ${esc(r.m.h)} – ${esc(r.m.a)} <span class="muted">· ${r.a.verdict==='avoid'?'χωρίς πρόταση':esc(r.a.why||'αναμονή')}</span></div>`}
 el.innerHTML=h};
sbnLoad();sbagLoad();
window.SBNDBG=(d,c)=>{const m=((S.coupons[d]||{}).matches||[]).find(x=>x.c===c);return {ag:!!SBAG,chips:m?sbagChips(m):null,a:sbnA(d,c),rows:sbnRows(true).length,m}};
