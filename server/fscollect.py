#!/usr/bin/env python3
"""SmartBet – συλλογή στοιχείων από το flashscore.com για κάθε αγώνα του κουπονιού.
Ο server ανοίγει τη σελίδα του αγώνα σαν κανονικός browser (Chrome χωρίς οθόνη) και κρατά ό,τι φορτώνει η ίδια η σελίδα:
όλους τους πρόσφατους αγώνες των δύο ομάδων (με διοργάνωση, έδρα/εκτός, σκορ), όλη την προϊστορία, απουσίες, προεπισκόπηση.
Γράφει /var/www/smartbet/fsd/<id>.json και fsd/map.json ({ "D|κωδικός ΟΠΑΠ": id }). Τρέχει συνεχώς (υπηρεσία smartbet-fs)."""
import json, os, re, sys, time, traceback
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine as E
import fsguard as G

DAYS = 7   # πόσες μέρες μπροστά (σήμερα + 6): ίδιο με την επέκταση του υπολογιστή
WWW = '/var/www/smartbet'; OUT = f'{WWW}/fsd'; os.makedirs(OUT, exist_ok=True)
PER_LOOP = int(os.environ.get('SB_FS_PER_LOOP', '40'))
ST_PER_LOOP = 45   # βαθμολογίες ανά κύκλο
STV = 5            # έκδοση βαθμολογιών (2: εντός/εκτός από τις καρτέλες της σελίδας)

def prog(phase, i, n):
    """Πρόοδος του κύκλου (fsd/progress.json), για έλεγχο από έξω."""
    try: save(f'{OUT}/progress.json', {'at': ath_now().strftime('%Y-%m-%dT%H:%M:%S'), 'phase': phase, 'i': i, 'n': n})
    except Exception: pass
    if time.time() - AN['t'] > 600: analyses()   # μεγάλος γύρος (πολλοί αγώνες): οι αναλύσεις δεν περιμένουν το τέλος του

AN = {'t': 0}
def analyses():
    """Ξαναβγάζει όλες τις αναλύσεις με τα στοιχεία και τις αποδόσεις που υπάρχουν τώρα: στην αρχή, κάθε 10΄ μέσα στον γύρο, και στο τέλος του (24/12)."""
    AN['t'] = time.time()
    try:
        import sbfs; save(f'{OUT}/sb_status.json', {'at': ath_now().strftime('%Y-%m-%dT%H:%M'), 'counts': sbfs.run()})
    except Exception as e:
        save(f'{OUT}/sb_status.json', {'error': str(e)[:300]})

def ath_now():
    u = datetime.now(timezone.utc)
    def last_sun(y, m):
        d = datetime(y, m + 1, 1, 1, tzinfo=timezone.utc) - timedelta(days=1)
        return d - timedelta(days=(d.weekday() + 1) % 7)
    return u + timedelta(hours=3 if last_sun(u.year, 3) <= u < last_sun(u.year, 10) else 2)

def load(p, d=None):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return d

def save(p, v):
    json.dump(v, open(p + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(p + '.tmp', p)

# ---------- αντιστοίχιση κουπονιού (ελληνικά ονόματα, Agones) ↔ Flashscore (αγγλικά) ----------
def _pair_sim(r, m): return G._sim(r['h'], r['a'], m)

def _accept(sh, sa, same_t):
    """Και οι δύο ομάδες πρέπει να μοιάζουν από μόνες τους (ίδιος κανόνας με τον έλεγχο της σελίδας, fsguard)· η ώρα δεν μετράει."""
    return G.names_ok(sh, sa)

def mapping(coupons, live_days, old, bad=None):
    """Κωδικός κουπονιού → αγώνας Flashscore. Κάθε κύκλο ξαναελέγχονται και οι παλιές αντιστοιχίσεις:
    φεύγει όποια δείχνει αγώνα άλλης μέρας, όποια δεν περνά πια τον έλεγχο ονομάτων, και όταν δύο κωδικοί
    της ίδιας μέρας δείχνουν τον ίδιο αγώνα μένει μόνο ο πιο όμοιος (π.χ. 26/12: αγώνες της Αγγλίας είχαν
    δεθεί με αγώνες της 25/12 στην Γκάνα)."""
    where = {r['id']: (d, r) for d, rows in live_days.items() for r in rows or []}
    bad = bad or {}
    out = {}
    for key, mid in old.items():
        if mid in (bad.get(key) or []): continue           # η σελίδα του έδειξε άλλον αγώνα (fsguard)
        d, c = key.split('|', 1)
        m = next((x for x in (coupons.get(d) or {}).get('matches') or [] if str(x['c']) == c), None)
        w = where.get(mid)
        if w and w[0] != d: continue                       # αγώνας άλλης μέρας
        if w and m and not _accept(*_pair_sim(w[1], m), w[1].get('t') == m['t']): continue
        out[key] = mid
    for d, c in coupons.items():
        rows = live_days.get(d) or []
        if not rows: continue
        for m in c.get('matches') or []:
            key = f"{d}|{m['c']}"
            if key in out: continue
            if m.get('xc') and f"{d}|{m['xc']}" in out:   # ήταν «εκτός κουπονιού» και πήρε κωδικό: ίδιος αγώνας Flashscore
                out[key] = out[f"{d}|{m['xc']}"]; continue
            best, second = None, 0
            for r in rows:
                if r['id'] in (bad.get(key) or []): continue
                sh, sa = _pair_sim(r, m)
                same_t = r.get('t') == m['t']
                v = min(sh, sa) + (0.15 if same_t else (-0.3 if r.get('t') else 0)); tot = sh + sa
                k = v + 0.5 * tot
                if not best or k > best[0]: second = best[0] if best else second; best = (k, sh, sa, same_t, r)
                elif k > second: second = k
            if best and _accept(best[1], best[2], best[3]) and best[0] - second >= 0.1:
                out[key] = best[4]['id']
    # ένας αγώνας Flashscore ανά μέρα: αν τον δείχνουν δύο κωδικοί, μένει ο πιο όμοιος
    # (ο κωδικός κουπονιού και ο «εκτός κουπονιού» κωδικός του ίδιου αγώνα, xc, μετράνε ως ένας)
    byd = {}
    for key, mid in out.items(): byd.setdefault((key[:10], mid), []).append(key)
    for (d, mid), ks in byd.items():
        if len(ks) < 2: continue
        M = {f"{d}|{x['c']}": x for x in (coupons.get(d) or {}).get('matches') or []}
        same = {f"{d}|{M[k]['xc']}" for k in ks if k in M and M[k].get('xc')}
        real = [k for k in ks if k not in same]
        if len(real) < 2: continue
        w = where.get(mid)
        sc = lambda k: min(_pair_sim(w[1], M[k])) if w and k in M else 0
        keep = max(real, key=sc)
        for k in real:
            if k != keep: out.pop(k, None)
    return out

# ---------- αγώνες του κουπονιού που λείπουν από το πρόγραμμα του Flashscore ----------
# Το Flashscore μερικές φορές δεν έχει έναν αγώνα στη μέρα του (π.χ. αλλαγή ημερομηνίας). Τότε βρίσκουμε τις δύο ομάδες
# με την αναζήτηση του Flashscore και παίρνουμε τη φόρμα/προϊστορία από άλλον αγώνα των ΙΔΙΩΝ ομάδων με την ΙΔΙΑ έδρα
# (η φόρμα και η προϊστορία είναι ίδιες ως σήμερα, όποιος κι αν είναι ο αγώνας). Γράφεται χωριστά (fsd/proxy.json),
# ώστε τα ζωντανά σκορ να μη δεθούν ποτέ με λάθος αγώνα.
PROXY = f'{OUT}/proxy.json'
PXV = 3   # έκδοση αναζήτησης: αποτυχίες παλιότερης έκδοσης ξαναδοκιμάζονται αμέσως
YOUTH = re.compile(r'\b(U\d\d|B|II|W|Women|Res\.?|Reserves)\b', re.I)

def _search(pg, q):
    js = """async (q) => { const u = 'https://s.livesport.services/api/v2/search/?q=' + encodeURIComponent(q) +
      '&lang-id=1&type-ids=2&project-id=2&project-type-id=1&sport-ids=1';
      const r = await fetch(u); return r.ok ? await r.json() : [] }"""
    try: return pg.evaluate(js, q) or []
    except Exception: return []

def _team(pg, names):
    """Η ομάδα του Flashscore για ένα από τα ονόματα (αγγλικό του κουπονιού, Futbol24): ίδια ηλικία/φύλο, πιο όμοιο όνομα."""
    best = None
    for q in [n for n in names if n]:
        want_y = bool(YOUTH.search(q))
        for t in _search(pg, re.sub(r'\b(FC|SC|CD|CF|AC|SD|UD|AD|GD|CA)\b\.?', '', q).strip() or q):
            if (t.get('type') or {}).get('id') != 2 or (t.get('sport') or {}).get('id') != 1: continue
            nm = t.get('name') or ''
            if bool(YOUTH.search(nm)) != want_y: continue
            sc = max(E.sim_mb(nm, q), E.sim_mb(q, nm))
            if not best or sc > best[0]: best = (sc, t['id'], t.get('url'), nm)
        if best and best[0] >= 0.8: break
    return best if best and best[0] >= 0.5 else None

SEEN = []

def _pair_matches(pg, th, ta):
    """Αγώνες (πρόγραμμα και αποτελέσματα) του γηπεδούχου με την άλλη ομάδα, όπου ο γηπεδούχος είναι πρώτος (ίδια έδρα)."""
    js = """([h, a]) => [...document.querySelectorAll('a[href*="mid="], a[href*="/match/"]')].map(x => {
        const row = x.closest('[class*="event__match"]') || x.parentElement;
        const names = [...row.querySelectorAll('[class*="participant"], [class*="Participant"]')].map(e => e.textContent.trim()).filter(Boolean);
        return {href: x.href, names, txt: (row.innerText || '').replace(/\\s+/g, ' ')} })"""
    out = []; SEEN.clear()
    for tab in ('fixtures', 'results'):
        try:
            pg.goto(f'https://www.flashscore.com/team/{th[2]}/{th[1]}/{tab}/', wait_until='domcontentloaded', timeout=45000)
            try: pg.wait_for_selector('[class*="event__match"]', timeout=12000)
            except Exception: pass
            pg.wait_for_timeout(1500)
            rows = pg.evaluate(js, [th[3], ta[3]]) or []
            SEEN.append(f"{tab}:{len(rows)}:{sum(1 for r in rows if ta[1] in r['href'] or ta[3] in (r.get('txt') or ''))}")
            for r in rows:
                mm = re.search(r'[?&]mid=([A-Za-z0-9]{8})', r['href']) or re.search(r'/match/([A-Za-z0-9]{8})(?:/|#|$)', r['href'])
                if not mm or mm.group(1) in out: continue
                nm = []
                for x in r.get('names') or []:
                    if x not in nm: nm.append(x)   # τα ονόματα εμφανίζονται και σε εσωτερικά στοιχεία: μία φορά το καθένα, με τη σειρά
                if len(nm) >= 2:
                    ok = E.sim_mb(nm[0], th[3]) >= 0.8 and E.sim_mb(nm[1], ta[3]) >= 0.8
                else:
                    t = r.get('txt') or ''; i, j = t.find(th[3]), t.find(ta[3])
                    ok = i >= 0 and j > i
                if ok: out.append(mm.group(1))
        except Exception as e: SEEN.append(f'{tab}: {str(e)[:80]}')
    return out

def find_proxy(pg, m, f24names):
    hs, as_ = [m.get('he'), f24names[0] if f24names else None], [m.get('ae'), f24names[1] if f24names else None]
    th, ta = _team(pg, hs), _team(pg, as_)
    if not th or not ta or th[1] == ta[1]: return None, f'ομάδες: {th and th[3]} / {ta and ta[3]}'
    cands = _pair_matches(pg, th, ta)
    for mid in cands[:6]:
        try: v = scrape(pg, mid)
        except Exception: continue
        ov = (v.get('hh') or {}).get('Overall') or {}
        bl = [k for k in ov if k.startswith('Last matches')]
        if len(bl) < 2: continue
        # ίδια έδρα: το πρώτο μπλοκ φόρμας είναι του γηπεδούχου μας
        from collections import Counter
        tid = lambda lst: (Counter([x['hid'] for x in lst] + [x['aid'] for x in lst]).most_common(1) or [[None]])[0][0]
        same_ids = tid(ov[bl[0]]) == th[1] and tid(ov[bl[1]]) == ta[1]
        same_names = E.sim_mb(bl[0].split(':', 1)[-1].strip(), th[3]) >= 0.8 and E.sim_mb(bl[1].split(':', 1)[-1].strip(), ta[3]) >= 0.8
        if same_ids or same_names:
            v['proxy'] = 1; v['absent'] = {}; v['preview'] = ''; return v, f'{th[3]} – {ta[3]} ({mid})'
    return None, f'χωρίς αγώνα {th[3]} – {ta[3]} με την ίδια έδρα ({len(cands)} υποψήφιοι · {" ".join(SEEN)})'

# ---------- ανάλυση του feed προϊστορίας (df_hh) ----------
def parse_hh(txt):
    secs, sec, blk = {}, None, None
    for rec in txt.split('¬~'):
        f = {}
        for kv in rec.split('¬'):
            if '÷' in kv: k, v = kv.split('÷', 1); f.setdefault(k, v)
        if 'KA' in f: sec = f['KA']; secs[sec] = {}; continue
        if 'KB' in f: blk = f['KB']; secs.setdefault(sec, {})[blk] = []; continue
        if 'KC' in f and sec is not None and blk is not None:
            try: hg, ag = int(f.get('KU', '')), int(f.get('KT', ''))
            except ValueError: continue
            secs[sec][blk].append({'ts': int(f['KC']), 'id': f.get('KP'), 'comp': f.get('KF'), 'cc': f.get('KH'), 'ci': f.get('KI'),
                                   'h': f.get('KJ', '').lstrip('*'), 'a': f.get('KK', '').lstrip('*'), 'hid': f.get('UQ'), 'aid': f.get('UO'),
                                   'hg': hg, 'ag': ag, 'r': f.get('WIS'), 'side': f.get('KS'), 'et': f.get('KM')})
    return secs

JS_ABSENT = r"""() => {
 const out = {};
 for (const lab of ['Will not play', 'Questionable']) {
  const el = [...document.querySelectorAll('div,span')].find(e => e.childElementCount === 0 && e.textContent.trim() === lab);
  if (!el) continue;
  let box = el.parentElement;
  while (box && !box.querySelector('a[href*="/player/"]')) box = box.parentElement;
  if (!box) continue;
  const r = box.getBoundingClientRect(), mid = r.left + r.width / 2, res = {home: [], away: []};
  for (const a of box.querySelectorAll('a[href*="/player/"]')) {
   const n = a.textContent.trim(); if (!n) continue;
   let row = a; for (let i = 0; i < 3 && row.parentElement && row.parentElement !== box; i++) row = row.parentElement;
   const why = row.innerText.split('\n').map(s => s.trim()).filter(s => s && s !== n).join(' ');
   const x = a.getBoundingClientRect(); (x.left + x.width / 2 < mid ? res.home : res.away).push({n, why});
  }
  out[lab === 'Will not play' ? 'out' : 'doubt'] = res;
 }
 const bc = document.querySelector('nav[aria-label="Breadcrumbs"]');
 const art = document.querySelector('article');
 const teams = []; for (const a of document.querySelectorAll('main a[href*="/team/"]')) { const m = (a.getAttribute('href') || '').match(/\/team\/([^/]+)\/([^/]+)\//); if (m && !teams.some(t => t[1] === m[2])) teams.push([m[1], m[2]]); if (teams.length === 2) break; }
 const tabs = [...document.querySelectorAll('[role="tab"]')].map(t => t.textContent.trim());
 return {absent: out, bc: bc ? [...bc.querySelectorAll('a')].map(a => a.textContent.trim()).filter(Boolean).join(' > ') : '', preview: art ? art.innerText.slice(0, 5000) : '', teams, tabs};
}"""

def scrape(pg, mid):
    got = {}
    def on_resp(r):
        u = r.url
        if '/x/feed/df_hh_1_' + mid in u or '/x/feed/df_to_1_' + mid in u:
            try: got['hh' if 'df_hh' in u else 'to'] = r.text()
            except Exception: pass
    pg.on('response', on_resp)
    try:
        pg.goto(f'https://www.flashscore.com/match/{mid}/', wait_until='domcontentloaded', timeout=45000)
        for _ in range(25):
            if 'hh' in got: break
            pg.wait_for_timeout(1000)
        try: pg.wait_for_selector('text=Will not play', timeout=8000)
        except Exception: pass
        pg.wait_for_timeout(800)
        info = pg.evaluate(JS_ABSENT)
        title = pg.title()
    finally:
        pg.remove_listener('response', on_resp)
    if 'hh' not in got: raise RuntimeError('χωρίς προϊστορία')
    secs = parse_hh(got['hh'])
    return {'mid': mid, 'at': ath_now().strftime('%Y-%m-%dT%H:%M'), 'title': title[:120], 'bc': info.get('bc', ''),
            'hh': secs, 'absent': info.get('absent', {}), 'preview': info.get('preview', ''),
            'teams': info.get('teams') or [], 'has_st': 'Standings' in (info.get('tabs') or [])}


# ---------- βαθμολογίες (Flashscore) ----------
# Αγώνας πρωταθλήματος/ομίλου: ο πίνακας της διοργάνωσης (συνολική, εντός, εκτός).
# Κύπελλο/τελικός/άλλη διοργάνωση χωρίς πίνακα: ο πίνακας του πρωταθλήματος κάθε ομάδας (από τη σελίδα της ομάδας).
STD = f'{OUT}/st'; os.makedirs(STD, exist_ok=True)
JS_ST = r"""() => {
 const seen = new Set(), rows = [];
 for (const a of document.querySelectorAll('main a[href*="/team/"]')) {
  if (!a.textContent.trim()) continue;
  let r = a;
  for (let i = 0; i < 6 && r; i++) { r = r.parentElement; if (r && /^\s*\d+\.\s*\n/.test(r.innerText || '') && /\n\s*\d+:\d+\s*\n/.test(r.innerText || '')) break; }
  if (!r || seen.has(r) || !/^\s*\d+\.\s*\n/.test(r.innerText || '')) continue; seen.add(r);
  const t = r.innerText.split('\n').map(s => s.trim()).filter(Boolean), gi = t.findIndex(x => /^\d+:\d+$/.test(x));
  if (gi < 5 || gi + 2 >= t.length) continue;
  const m = (a.getAttribute('href') || '').match(/\/team\/([^/]+)\/([^/]+)/), g = t[gi].split(':').map(Number);
  rows.push([parseInt(t[0]), a.textContent.trim(), m ? m[2] : '', +t[gi-4], +t[gi-3], +t[gi-2], +t[gi-1], g[0], g[1], +t[gi+2]]);
 }
 let lg = ''; const L = [...document.querySelectorAll('main a[href^="/football/"]')].map(a => [a.getAttribute('href'), a.textContent.trim()]).filter(x => x[1] && x[0].split('/').filter(Boolean).length === 3);
 if (L.length) lg = L[L.length - 1][1];
 return {rows, lg};
}"""

def _st_rows(pg, url):
    pg.goto(url, wait_until='domcontentloaded', timeout=25000)
    res = {'rows': [], 'lg': ''}
    for _ in range(12):
        pg.wait_for_timeout(800)
        try: res = pg.evaluate(JS_ST) or res
        except Exception: pass
        if len(res.get('rows') or []) >= 2: break
    return res

def _groups(rows):
    """Χωρίζει πολλούς πίνακες της ίδιας σελίδας (όμιλοι): κάθε φορά που η θέση ξαναρχίζει από 1."""
    G, cur = [], []
    for r in rows:
        if cur and r[0] <= cur[-1][0]: G.append(cur); cur = []
        cur.append(r)
    if cur: G.append(cur)
    return G

def _pick(rows, ids):
    for g in _groups(rows):
        if any(r[2] in ids for r in g): return g
    return None

def _fresh(p, hours):
    return os.path.exists(p) and time.time() - os.path.getmtime(p) < hours * 3600

def standings(pg, mid, v):
    """Γράφει τους πίνακες στο fsd/st/ και επιστρέφει τι ισχύει για τον αγώνα: {'k': κλειδί πίνακα} ή {'own': [κλειδί ανά ομάδα]}."""
    if not v.get('teams'):   # αρχείο από πριν: ομάδες και καρτέλες από τη σελίδα του αγώνα
        pg.goto(f'https://www.flashscore.com/match/{mid}/', wait_until='domcontentloaded', timeout=25000)
        pg.wait_for_timeout(2500)
        info = pg.evaluate(JS_ABSENT) or {}
        v['teams'] = info.get('teams') or []; v['has_st'] = 'Standings' in (info.get('tabs') or [])
    ids = [t[1] for t in v.get('teams') or []]
    if len(ids) != 2: return {}
    if v.get('has_st'):
        k = 'm_' + mid; p = f'{STD}/{k}.json'
        c0 = load(p, {}) or {}
        if _fresh(p, 6) and c0.get('home') and c0.get('home') != c0.get('total') and c0.get('v') == STV: return {'k': k}
        # η πραγματική διεύθυνση του αγώνα (/match/football/<ομάδα>/<ομάδα>/) και οι σελίδες βαθμολογίας της
        pg.goto(f'https://www.flashscore.com/match/{mid}/', wait_until='domcontentloaded', timeout=25000)
        mpath = pg.url.split('?')[0].split('#')[0].rstrip('/') + '/'
        sturl = lambda tab: f'{mpath}standings/standings/{tab}/?mid={mid}'
        tot = _st_rows(pg, sturl('overall')); T = _pick(tot['rows'], ids)
        if not T or not all(any(r[2] == i for r in T) for i in ids): return {}
        out = {'total': T, 'lg': tot.get('lg', ''), 'at': ath_now().strftime('%Y-%m-%dT%H:%M'), 'v': STV}
        out['u'] = mpath[-60:]
        for tab in ('home', 'away'):
            out[tab] = []
            try:   # η σελίδα δείχνει πρώτα τη συνολική και μετά αλλάζει: περιμένουμε να αλλάξουν οι αγώνες
                pg.goto(sturl(tab), wait_until='domcontentloaded', timeout=25000)
                X = []
                for _ in range(16):
                    pg.wait_for_timeout(700)
                    X = _pick((pg.evaluate(JS_ST) or {}).get('rows') or [], ids) or []
                    if X and sum(r[3] for r in X) < sum(r[3] for r in T): break
                if X and sum(r[3] for r in X) < sum(r[3] for r in T): out[tab] = X
            except Exception: pass
        save(p, out); return {'k': k}
    own = []
    for slug, tid in v.get('teams') or []:
        k = 't_' + tid; p = f'{STD}/{k}.json'
        if not _fresh(p, 12):
            try:
                x = _st_rows(pg, f'https://www.flashscore.com/team/{slug}/{tid}/standings/')
                T = _pick(x['rows'], [tid])
                if T: save(p, {'total': T, 'lg': x.get('lg', ''), 'tid': tid, 'at': ath_now().strftime('%Y-%m-%dT%H:%M')})
            except Exception: pass
        own.append(k if os.path.exists(p) else None)
    return {'own': own}

def due(d, m, mid, now):
    p = f'{OUT}/{mid}.json'
    if not os.path.exists(p): return 0  # πρώτα όσα δεν έχουν τίποτα
    fd0 = load(p, {}) or {}
    if ' > ' not in (fd0.get('bc') or ''): return 0  # παλιά μορφή διοργάνωσης
    if fd0.get('re'): return 1  # είχε κατέβει ως αντικαταστάτης: ξανανοίγει μία φορά ως ο ίδιος ο αγώνας
    ko = datetime.fromisoformat(f"{d}T{m['t']}:00")
    age = (time.time() - os.path.getmtime(p)) / 3600
    left = (ko - now).total_seconds() / 3600
    if left < -0.2: return None  # ξεκίνησε: δεν ξανανοίγουμε
    if left < 3 and age > 1: return 1  # απουσίες κοντά στην έναρξη
    if age > 12: return 2
    return None

def loop():
    from playwright.sync_api import sync_playwright
    while True:
        try:
            now = ath_now().replace(tzinfo=None)
            B = (load(f'{WWW}/data/bundle.json', {}) or {}).get('docs') or {}
            days = [(now.date() + timedelta(days=i)).isoformat() for i in range(DAYS)]
            import sbfs
            CP = sbfs.coupons_merged(B)
            coupons = {d: CP[d] for d in days if CP.get(d)}
            live = (load(f'{WWW}/live.json', {}) or {}).get('days') or {}
            # και η χθεσινή μέρα: αγώνες που τελειώνουν μετά τα μεσάνυχτα ή που δέθηκαν αργά παίρνουν αποτέλεσμα και μπαίνουν στον Απολογισμό (24/12)
            yd = (now.date() - timedelta(days=1)).isoformat()
            BAD = {k: v for k, v in (load(f'{OUT}/badmap.json', {}) or {}).items() if k[:10] >= yd}
            M = mapping({**({yd: CP[yd]} if CP.get(yd) else {}), **coupons}, live, load(f'{OUT}/map.json', {}) or {}, BAD)
            M = {k: v for k, v in M.items() if k[:10] >= yd}
            save(f'{OUT}/map.json', M)
            todo = []
            for d, c in coupons.items():
                for m in c.get('matches') or []:
                    mid = M.get(f"{d}|{m['c']}")
                    if not mid: continue
                    pr = due(d, m, mid, now)
                    if pr is None: continue
                    euro = 0 if E.is_euro(m['l']) else 1
                    todo.append((pr, d, euro, m['t'], m['c'], mid))  # πρώτα οι πιο κοντινές μέρες
            todo.sort()
            # αγώνες σήμερα/αύριο χωρίς αγώνα στο πρόγραμμα του Flashscore: αναζήτηση των ομάδων (ξαναδοκιμάζει ανά 3 ώρες)
            PX = load(PROXY, {}) or {}
            PX = {k: v for k, v in PX.items() if k[:10] >= days[0]}
            F24 = load(f'{WWW}/f24.json', {}) or {}
            need = []
            for d in days[:2]:
                if not live.get(d): continue   # το πρόγραμμα της μέρας δεν έχει έρθει ακόμη (λίγο μετά τα μεσάνυχτα): όχι αναζήτηση
                for m in (coupons.get(d) or {}).get('matches') or []:
                    k = f"{d}|{m['c']}"
                    if k in M or (PX.get(k) or {}).get('mid'): continue
                    if datetime.fromisoformat(f"{d}T{m['t']}:00") <= now: continue
                    if (PX.get(k) or {}).get('v') == PXV and time.time() - (PX.get(k) or {}).get('tried', 0) < 3 * 3600: continue
                    fm = (F24.get('m') or {}).get(str((F24.get('cp') or {}).get(k) or ''))
                    need.append((k, d, m, [fm['h'], fm['a']] if fm else None))
            for k, v in PX.items():   # οι αγώνες-αντικαταστάτες ανανεώνονται όπως όλοι
                if v.get('mid'):
                    d = k[:10]; m = next((x for x in (coupons.get(d) or {}).get('matches') or [] if f"{d}|{x['c']}" == k), None)
                    pr = due(d, m, v['mid'], now) if m else None
                    if pr is not None: todo.append((pr, d, 1, m['t'], m['c'], v['mid']))
            done, errs = 0, []
            if todo or need or coupons:
                prog('άνοιγμα browser', 0, len(todo))
                with sync_playwright() as p:
                    b = p.chromium.launch(args=['--disable-dev-shm-usage'])
                    ctx = b.new_context(locale='en-GB', timezone_id='Europe/Athens', viewport={'width': 1280, 'height': 1600})
                    ctx.route(re.compile(r'.*\.(png|jpg|jpeg|gif|webp|woff2?|mp4)(\?.*)?$'), lambda r: r.abort())
                    pg = ctx.new_page()
                    if need:
                        try: pg.goto('https://www.flashscore.com/', wait_until='domcontentloaded', timeout=45000)
                        except Exception: pass
                    for k, d, m, fn in need[:6]:
                        prog(f'αναζήτηση {k}', 0, len(need))
                        try:
                            v, note = find_proxy(pg, m, fn)
                        except Exception as e:
                            v, note = None, str(e)[:120]
                        if v:
                            v['date'] = d; v['code'] = m['c']; save(f"{OUT}/{v['mid']}.json", v); done += 1
                            PX[k] = {'mid': v['mid'], 'note': note, 'at': ath_now().strftime('%Y-%m-%dT%H:%M')}
                        else:
                            PX[k] = {'tried': time.time(), 'note': note, 'v': PXV}; errs.append(f'{k}: {note}')
                        save(PROXY, PX)
                    save(PROXY, PX)
                    CM = {f"{d}|{m['c']}": m for d, cc in coupons.items() for m in cc.get('matches') or []}
                    for pr, d, eu, t, c, mid in todo[:PER_LOOP]:
                        try:
                            v = scrape(pg, mid); v['date'] = d; v['code'] = c
                            if f"{d}|{c}" in PX and PX[f"{d}|{c}"].get('mid') == mid: v['proxy'] = 1
                            why = G.check(v, d, CM.get(f"{d}|{c}") or {'h': '', 'a': ''})
                            if why:   # η σελίδα είναι άλλου αγώνα: δεν κρατιέται, και ο αγώνας αυτός δεν ξαναδένεται εδώ
                                k = f"{d}|{c}"; BAD.setdefault(k, []).append(mid); save(f'{OUT}/badmap.json', BAD)
                                if M.get(k) == mid: M.pop(k); save(f'{OUT}/map.json', M)
                                if (PX.get(k) or {}).get('mid') == mid: PX.pop(k); save(PROXY, PX)
                                errs.append(f'{k}|{mid}: απορρίφθηκε, {why}')
                            else:
                                old = load(f'{OUT}/{mid}.json', {}) or {}
                                if 'st' in old: v['st'] = old['st']; v['st_at'] = old.get('st_at'); v['stv'] = old.get('stv')
                                save(f'{OUT}/{mid}.json', v); done += 1
                            prog(f'στοιχεία {d}|{c}', done, len(todo[:PER_LOOP]))
                        except Exception as e:
                            errs.append(f'{d}|{c}|{mid}: {str(e)[:120]}')
                        time.sleep(3)
                    # βαθμολογίες: χωριστό πέρασμα, λίγοι αγώνες ανά κύκλο, ώστε ο κύκλος να μένει γρήγορος
                    stq = []
                    for d, cc in coupons.items():
                        for m in cc.get('matches') or []:
                            mid = M.get(f"{d}|{m['c']}")
                            if not mid or datetime.fromisoformat(f"{d}T{m['t']}:00") <= now: continue
                            fd = load(f'{OUT}/{mid}.json', {}) or {}
                            if not fd.get('hh'): continue
                            at = fd.get('st_at') or ''
                            if 'st' not in fd or fd.get('stv') != STV or not at or (now - datetime.fromisoformat(at)).total_seconds() > 12 * 3600:
                                stq.append((0 if 'st' not in fd else 1, d, m['t'], mid))
                    stq.sort(); nst = 0
                    for _, d, t, mid in stq[:ST_PER_LOOP]:
                        try:
                            fd = load(f'{OUT}/{mid}.json', {}) or {}
                            fd['st'] = standings(pg, mid, fd); fd['st_at'] = ath_now().strftime('%Y-%m-%dT%H:%M'); fd['stv'] = STV; save(f'{OUT}/{mid}.json', fd); nst += 1
                        except Exception as e:
                            errs.append(f'{d}|{mid}: βαθμολογία {str(e)[:100]}')
                        prog('βαθμολογίες', nst, min(len(stq), ST_PER_LOOP))
                    b.close()
            try:   # κωδικός δεμένος με σελίδα που κατέβηκε για άλλον κωδικό (π.χ. ίδιος αγώνας σε άλλη μέρα του κουπονιού): ίδιος έλεγχος fsguard
                CM2 = {f"{d}|{m['c']}": m for d, cc in coupons.items() for m in cc.get('matches') or []}
                PX2, BAD2, ch2, chp = load(PROXY, {}) or {}, load(f'{OUT}/badmap.json', {}) or {}, False, False
                for k, mid in list(M.items()):
                    v = load(f'{OUT}/{mid}.json', {}) or {}
                    if (PX2.get(k) or {}).get('mid') == mid:
                        # Ίδιος αγώνας στο proxy.json και στο πρόγραμμα: αν η σελίδα είναι της ΙΔΙΑΣ μέρας με τις ίδιες ομάδες, είναι ο πραγματικός
                        # αγώνας (η αναζήτηση τον βρήκε πριν μπει στο πρόγραμμα) → μένει στην αντιστοίχιση (ζωντανά σκορ) και φεύγει από το proxy.json.
                        # Αλλιώς είναι αντικαταστάτης (άλλη μέρα): μόνο στο proxy.json, ποτέ στα ζωντανά σκορ. (24/12)
                        real = bool(v.get('title')) and k in CM2 and not G.check({**v, 'proxy': 0}, k[:10], CM2[k])
                        if real:
                            PX2.pop(k); chp = True
                            if v.get('proxy'): v.pop('proxy'); v['re'] = 1; save(f'{OUT}/{mid}.json', v)   # όχι πια αντικαταστάτης· ξανανοίγει για απουσίες
                        else: M.pop(k); ch2 = True
                        continue
                    if not v.get('title') or k not in CM2: continue
                    if v.get('proxy') and k not in PX2 and not G.check({**v, 'proxy': 0}, k[:10], CM2[k]):   # σημάδι που έμεινε από παλιά
                        v.pop('proxy'); v['re'] = 1; save(f'{OUT}/{mid}.json', v)
                    why = G.check({**v, 'proxy': 0}, k[:10], CM2[k])
                    if why:
                        BAD2.setdefault(k, []).append(mid); M.pop(k); ch2 = True; print('fsguard: απορρίφθηκε', k, mid, why)
                if ch2: save(f'{OUT}/badmap.json', BAD2); save(f'{OUT}/map.json', M)
                for k in [k for k in PX2 if k not in CM2]: PX2.pop(k); chp = True   # κωδικός που δεν υπάρχει πια στο κουπόνι (π.χ. «εκτός» που ενώθηκε με κωδικό)
                if chp: save(PROXY, PX2)
            except Exception as e: print('fsguard map', e)
            have = sum(1 for k, v in M.items() if os.path.exists(f'{OUT}/{v}.json'))
            pairs = []  # για έλεγχο: ελληνικά ονόματα του κουπονιού ↔ τίτλος της σελίδας του Flashscore
            for d, c in coupons.items():
                for m in c.get('matches') or []:
                    mid = M.get(f"{d}|{m['c']}"); v = load(f'{OUT}/{mid}.json', {}) if mid else {}
                    pairs.append([d, m['c'], m['t'], m['h'] + ' - ' + m['a'], mid, (v or {}).get('title', '')[:60], (v or {}).get('bc', '')[:50]])
            save(f'{OUT}/pairs.json', pairs)
            analyses()
            try:  # το υπόλοιπο πρόγραμμα των ομάδων που ακολουθούν οι χρήστες
                import fixtures; save(f'{OUT}/fx_status.json', {'at': ath_now().strftime('%Y-%m-%dT%H:%M'), **fixtures.step(300)})
            except Exception as e:
                save(f'{OUT}/fx_status.json', {'error': str(e)[:300]})
            total = sum(len(c.get('matches') or []) for c in coupons.values())
            save(f'{OUT}/status.json', {'at': ath_now().strftime('%Y-%m-%dT%H:%M'), 'coupon': total, 'mapped': len(M), 'with_data': have,
                                         'this_loop': done, 'waiting': max(0, len(todo) - done), 'errors': errs[-10:], 'standings_this_loop': locals().get('nst', 0)})
            # αναμονή, αλλά ξεκινάει αμέσως νέος κύκλος όταν φτάσει νέο κουπόνι (νέοι αγώνες αναλύονται σε λίγα λεπτά)
            cpl = f'{WWW}/data/cpl.json'; m0 = os.path.getmtime(cpl) if os.path.exists(cpl) else 0
            for _ in range(4 if len(todo) > PER_LOOP else 40):
                time.sleep(15)
                if os.path.exists(cpl) and os.path.getmtime(cpl) > m0 + 1: break
        except Exception:
            traceback.print_exc()
            try: save(f'{OUT}/loop_error.json', {'at': ath_now().strftime('%Y-%m-%dT%H:%M'), 'tb': traceback.format_exc()[-2000:]})
            except Exception: pass
            time.sleep(300)

if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == 'one':
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch(args=['--disable-dev-shm-usage']); pg = b.new_page()
            v = scrape(pg, sys.argv[2]); save(f'{OUT}/{sys.argv[2]}.json', v)
            print(json.dumps({k: (len(x) if isinstance(x, (dict, list, str)) else x) for k, x in v.items()}), json.dumps(v['absent'])[:800])
    else:
        loop()
