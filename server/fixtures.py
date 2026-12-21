#!/usr/bin/env python3
"""SmartBet – το υπόλοιπο πρόγραμμα των ομάδων που ακολουθούν οι χρήστες.
Βρίσκει κάθε ομάδα στο Flashscore και διαβάζει τη σελίδα «Πρόγραμμα» της από το flashscore.gr (ελληνικά ονόματα):
όλοι οι επόμενοι αγώνες της, σε πρωτάθλημα, κύπελλο και Ευρώπη. Γράφει /var/www/smartbet/data/fx.json.
Καλείται από το fscollect (step) σε κάθε γύρο, με όριο χρόνου, για να μη βαραίνει τον server."""
import json, os, re, sys, time, unicodedata
from collections import Counter
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

HERE = os.path.dirname(os.path.abspath(__file__))
WWW = '/var/www/smartbet'
OUT = f'{WWW}/data/fx.json'
LIB = '/var/lib/smartbet'
SEED = json.load(open(os.path.join(HERE, 'fxseed.json'), encoding='utf-8'))
REFRESH_H = 12
FXV = 2  # αλλάζει όταν αλλάζει ο τρόπος ανάγνωσης, για να ξαναδιαβαστούν όλες

def nrm(s):
    s = ''.join(c for c in unicodedata.normalize('NFD', str(s or '')) if not unicodedata.combining(c)).lower().replace('ς', 'σ')
    return re.sub(r'[^a-z0-9α-ω]+', ' ', s).strip()

def load(p, d=None):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return d

def save(p, v):
    json.dump(v, open(p + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(p + '.tmp', p)

def ath_now():
    u = datetime.now(timezone.utc)
    def last_sun(y, m):
        d = datetime(y, m + 1, 1, 1, tzinfo=timezone.utc) - timedelta(days=1)
        return d - timedelta(days=(d.weekday() + 1) % 7)
    return (u + timedelta(hours=3 if last_sun(u.year, 3) <= u < last_sun(u.year, 10) else 2)).replace(tzinfo=None)

# ---------- ποιες ομάδες ----------
def wanted():
    """Οι ομάδες που ακολουθεί κάποιος: η λίστα της παλιάς εφαρμογής, όσες στέλνουν τα κινητά, και των συνδρομών ειδοποιήσεων."""
    alias = {}
    for g in (load(f'{WWW}/old_favs.json', {}) or {}).get('groups') or []:
        for n in g[1:]:
            if nrm(n) != nrm(g[0]): alias[nrm(n)] = nrm(g[0])
    names = set(SEED)
    for dev in (load(f'{LIB}/favs_dev.json', {}) or {}).values():
        names.update(nrm(x) for x in dev.get('favs') or [])
    for s in (load(f'{LIB}/subs.json', {}) or {}).values():
        names.update(nrm(x) for x in s.get('favs') or [])
    return sorted({alias.get(n, n) for n in names if n})

# ---------- εύρεση ομάδας στο Flashscore ----------
SEARCH = 'https://s.livesport.services/api/v2/search/?q={}&lang-id=1&type-ids=2&project-type-id=1&project-id=2&sport-ids=1'
YOUTH = re.compile(r'\b(U\d\d|II|B|W|Women|Res\.?|Reserves)\b', re.I)

def search(pg, q):
    pg.goto(SEARCH.format(quote(q)), wait_until='domcontentloaded', timeout=30000)
    try: return json.loads(pg.inner_text('body'))
    except Exception: return []

def pick(res, country=None, tid=None, exact=None):
    for r in res or []:
        if exact and r.get('name') != exact: continue
        if (r.get('type') or {}).get('id') != 2 or (r.get('sport') or {}).get('id') != 1: continue
        if tid:
            if r.get('id') == tid: return r
            continue
        if (r.get('gender') or {}).get('id') != 1 or YOUTH.search(r.get('name') or ''): continue
        cn = ((r.get('defaultCountry') or {}).get('name') or '').lower()
        if country and not cn.startswith(country.lower()[:5]): continue
        return r
    return None

def from_coupon(n):
    """Ομάδα που δεν είναι στη λίστα: τη βρίσκουμε από αγώνα του κουπονιού που έχει ήδη αντιστοιχιστεί στο Flashscore."""
    cp = (load(f'{WWW}/data/cpl.json', {}) or {}).get('coupons') or {}
    M = load(f'{WWW}/fsd/map.json', {}) or {}
    for d, c in cp.items():
        for m in c.get('matches') or []:
            side = 0 if nrm(m['h']) == n else 1 if nrm(m['a']) == n else None
            mid = M.get(f"{d}|{m['c']}")
            if side is None or not mid: continue
            ov = ((load(f'{WWW}/fsd/{mid}.json', {}) or {}).get('hh') or {}).get('Overall') or {}
            blocks = [k for k in ov if k.startswith('Last matches')]
            if len(blocks) < 2: continue
            rows = ov[blocks[side]]
            cnt = Counter([x.get('hid') for x in rows] + [x.get('aid') for x in rows])
            if not cnt: continue
            tid = cnt.most_common(1)[0][0]
            en = next((x['h'] if x.get('hid') == tid else x['a'] for x in rows if tid in (x.get('hid'), x.get('aid'))), '')
            if tid and en: return tid, en
    return None, None

# ---------- πρόγραμμα ----------
JS_FX = r"""() => {
 const out = [], seen = new Set(); let comp = '';
 const root = document.querySelector('main') || document.body;
 for (const a of root.querySelectorAll('a[href*="?mid="], a[href^="/football/"]')) {
  const h = a.getAttribute('href') || '';
  if (h.includes('?mid=')) {
   const row = a.parentElement, mid = (h.match(/mid=([A-Za-z0-9]+)/) || [])[1] || '';
   const txt = row.innerText.split('\n').map(s => s.trim()).filter(Boolean);
   const dt = txt.find(s => /^\d\d\.\d\d\.(\d{4})?( \d\d:\d\d)?$/.test(s)) || '';
   if (!mid || seen.has(mid)) continue; seen.add(mid);
   let nm = [...new Set([...row.querySelectorAll('[class*="articipant"]')].map(e => e.innerText.trim()).filter(s => s && !s.includes('\n')))];
   if (nm.length < 2) nm = [...new Set(txt.filter(s => s !== dt && !/^[\d\s:.-]+$/.test(s)))];
   out.push({mid, dt, h: nm[0] || '', a: nm[1] || '', c: comp});
  } else if (/^\/football\/[^/]+\/[^/]+\/$/.test(h)) comp = a.textContent.trim();
 }
 return {title: document.title, rows: out};
}"""

def when(dt, now):
    m = re.match(r'(\d\d)\.(\d\d)\.(\d{4})?(?: (\d\d:\d\d))?$', dt or '')
    if not m: return None, None
    d, mo = int(m.group(1)), int(m.group(2))
    y = int(m.group(3)) if m.group(3) else (now.year + (1 if mo < now.month - 1 else 0))
    return f'{y:04d}-{mo:02d}-{d:02d}', m.group(4)

def fixtures(pg, url, tid):
    pg.goto(f'https://www.flashscore.gr/team/{url}/{tid}/fixtures/', wait_until='domcontentloaded', timeout=45000)
    try: pg.wait_for_selector('a[href*="?mid="]', timeout=15000)
    except Exception: pass
    pg.wait_for_timeout(800)
    r = pg.evaluate(JS_FX)
    t = r.get('title') or ''
    name = re.sub(r'^Πρόγραμμα\s+', '', t.split(' - ')[0]).strip() if t.startswith('Πρόγραμμα') else ''
    now = ath_now(); fx = []
    for x in r.get('rows') or []:
        d, tm = when(x.get('dt'), now)
        fx.append({'d': d, 't': tm, 'h': x.get('h', '')[:60], 'a': x.get('a', '')[:60], 'c': x.get('c', '')[:80], 'mid': x.get('mid', '')})
    return name, fx

# ---------- βήμα ----------
def step(budget_s=150, browser_factory=None):
    t0 = time.time()
    db = load(OUT, {}) or {}
    T = db.get('teams') or {}
    want = wanted()
    bad = lambda n: n in SEED and len(SEED[n]) > 2 and T[n].get('en') != SEED[n][2]  # η λίστα ζητά συγκεκριμένη ομάδα
    todo_res = [n for n in want if n not in T or bad(n) or (not T[n].get('id') and time.time() - T[n].get('tried', 0) > 6 * 3600)]
    todo_fx = sorted([n for n in want if T.get(n, {}).get('id') and (T[n].get('v') != FXV or time.time() - T[n].get('at', 0) > REFRESH_H * 3600)], key=lambda n: T[n].get('at', 0))
    ccx = 0
    for n in want:   # χώρα της ομάδας (για ομαδοποίηση ανά πρωτάθλημα στην εφαρμογή)
        if n in T and n in SEED and T[n].get('cc') != SEED[n][1]: T[n]['cc'] = SEED[n][1]; ccx += 1
    if ccx and not todo_res and not todo_fx:
        db['teams'] = T; save(OUT, db)
    if not todo_res and not todo_fx: return {'teams': len(want), 'done': 0, 'check': {n: [v.get('en', ''), v.get('n', ''), len(v.get('fx') or [])] for n, v in T.items() if n in set(want)}}
    from playwright.sync_api import sync_playwright
    done = 0; errs = []
    with sync_playwright() as p:
        b = p.chromium.launch(args=['--disable-dev-shm-usage'])
        ctx = b.new_context(locale='el-GR', timezone_id='Europe/Athens', viewport={'width': 1280, 'height': 1600})
        ctx.route(re.compile(r'.*\.(png|jpg|jpeg|gif|webp|svg|woff2?|mp4)(\?.*)?$'), lambda r: r.abort())
        pg = ctx.new_page()
        for n in todo_res:
            if time.time() - t0 > budget_s: break
            e = T.setdefault(n, {}); e['tried'] = int(time.time())
            try:
                if n in SEED:
                    q, country, *ex = SEED[n]; r = pick(search(pg, q), country, exact=ex[0] if ex else None)
                else:
                    tid, en = from_coupon(n); r = pick(search(pg, en), tid=tid) if tid else None
                if r:
                    if r['id'] != e.get('id'): e.pop('at', None); e.pop('fx', None); e.pop('n', None)
                    e.update({'id': r['id'], 'url': r['url'], 'en': r['name']})
                else: errs.append(f'δεν βρέθηκε: {n}')
            except Exception as ex:
                errs.append(f'{n}: {str(ex)[:100]}')
            time.sleep(1)
        for n in [n for n in todo_res if T.get(n, {}).get('id') and not T[n].get('at')] + todo_fx:
            if time.time() - t0 > budget_s: break
            e = T[n]
            try:
                name, fx = fixtures(pg, e['url'], e['id'])
                if name: e['n'] = name
                e['fx'] = fx; e['at'] = int(time.time()); e['v'] = FXV; done += 1
            except Exception as ex:
                errs.append(f'{n}: {str(ex)[:100]}')
            time.sleep(2)
        b.close()
    db = {'updated': ath_now().strftime('%Y-%m-%dT%H:%M'), 'teams': {n: T[n] for n in T if n in set(want)}, 'errs': errs[-20:]}
    save(OUT, db)
    return {'teams': len(want), 'done': done, 'found': sum(1 for v in db['teams'].values() if v.get('id')), 'errs': len(errs),
            'check': {n: [v.get('en', ''), v.get('n', ''), len(v.get('fx') or []) if v.get('at') else None] for n, v in db['teams'].items()}}

if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'probe':
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch(args=['--disable-dev-shm-usage'])
            pg = b.new_context(locale='el-GR', timezone_id='Europe/Athens').new_page()
            r = pick(search(pg, 'Benfica'), 'Portugal')
            print('search', r and (r['id'], r['url'], r['name']))
            name, fx = fixtures(pg, r['url'], r['id'])
            print('fx', name, len(fx), json.dumps(fx[:4], ensure_ascii=False)[:700])
            b.close()
    else:
        print(step(float(sys.argv[1]) if len(sys.argv) > 1 else 150))
