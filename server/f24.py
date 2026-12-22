#!/usr/bin/env python3
"""SmartBet – ζωντανά σκορ από το Futbol24 (η πιο γρήγορη πηγή), κάθε 5''.
Γράφει /var/www/smartbet/f24.json: {updated, m: {f24id: αγώνας}, fs: {flashscore id: f24id}, cp: {'ημέρα|κωδικός': f24id}}.
Η αντιστοίχιση γίνεται με ώρα έναρξης, χώρα και ονόματα ομάδων· μόνο όταν είναι μοναδική και σίγουρη, αλλιώς ο αγώνας μένει στην άλλη πηγή.
Το notifier και το live.py κρατούν για κάθε αγώνα το σκορ της πηγής που είναι πιο μπροστά."""
import json, os, re, sys, time, unicodedata, urllib.request
from datetime import datetime, timedelta, timezone

WWW = '/var/www/smartbet'
OUT = f'{WWW}/f24.json'
URL = 'https://www.futbol24.com/api/live?_=0&lang=en&sort=kickoff&tz=%2B02:00'
UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
EVERY = 5

def ath(u):
    def last_sun(y, m):
        d = datetime(y, m + 1, 1, 1, tzinfo=timezone.utc) - timedelta(days=1)
        return d - timedelta(days=(d.weekday() + 1) % 7)
    dst = last_sun(u.year, 3) <= u < last_sun(u.year, 10)
    return u + timedelta(hours=3 if dst else 2)

def load(p, d=None):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return d

def save(p, v):
    json.dump(v, open(p + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(p + '.tmp', p)

# ---------- ανάγνωση ----------
def status(s):
    n = str((s or {}).get('name') or '').lower()
    if 'postp' in n or 'canc' in n or 'aband' in n or 'susp' in n or 'int' == n[:3]: return 'post'
    if (s or {}).get('is_ended'): return 'fin'
    if n in ('ht', 'half time', 'halftime', 'h-t'): return 'ht'
    if (s or {}).get('in_play'): return 'live'
    return 'sched'

def parse(j):
    L = (j or {}).get('live') or {}
    cats, sts = L.get('categories') or {}, L.get('statuses') or {}
    out = {}
    for mid, m in (L.get('matches') or {}).items():
        try: u = datetime.fromisoformat(m['date'].replace('Z', '+00:00')).astimezone(timezone.utc)
        except Exception: continue
        a = ath(u); st = status(sts.get(str(m.get('status_id'))))
        sc = re.match(r'\s*(\d+)\s*-\s*(\d+)', str(m.get('score1') or ''))
        hg, ag = (int(sc.group(1)), int(sc.group(2))) if sc else (None, None)
        if st == 'sched': hg = ag = None
        out[str(mid)] = {'d': a.date().isoformat(), 't': a.strftime('%H:%M'), 'cc': (cats.get(str(m.get('category_id'))) or {}).get('name', ''),
                         'h': (m.get('team1') or {}).get('name', ''), 'a': (m.get('team2') or {}).get('name', ''),
                         'hs': (m.get('team1') or {}).get('name_short', ''), 'as': (m.get('team2') or {}).get('name_short', ''),
                         'st': st, 'min': m.get('minute') if st == 'live' else None, 'hg': hg, 'ag': ag}
    return out

HDR = [{'User-Agent': UA, 'Accept': 'application/json, text/plain, */*', 'Referer': 'https://www.futbol24.com/', 'X-Requested-With': 'XMLHttpRequest'},
       {'User-Agent': UA, 'Accept': 'application/json, text/plain, */*', 'Referer': 'https://www.futbol24.com/'},
       {'User-Agent': UA, 'Accept': '*/*'}]
GOOD = [0]

def get(h):
    req = urllib.request.Request(URL, headers=h)
    with urllib.request.urlopen(req, timeout=15) as r: return json.loads(r.read().decode('utf-8', 'replace'))

def fetch():
    err = None
    for i in [GOOD[0]] + [k for k in range(len(HDR)) if k != GOOD[0]]:
        try:
            j = get(HDR[i]); GOOD[0] = i; return j
        except Exception as e: err = e
    raise err

# ---------- αντιστοίχιση ----------
CC = {'turkiye': 'turkey', 'korea republic': 'south korea', 'usa': 'united states', 'czech rep': 'czech republic', 'czechia': 'czech republic',
      'bosnia': 'bosnia and herzegovina', 'bosnia herzegovina': 'bosnia and herzegovina', 'ivory coast': 'cote d ivoire', 'n ireland': 'northern ireland',
      'dr congo': 'dr congo', 'uae': 'united arab emirates', 'taipei': 'chinese taipei', 'luxemburg': 'luxembourg', 'curacao': 'curacao'}
INTL = {'international', 'world', 'europe', 'asia', 'africa', 'south america', 'north central america', 'oceania'}

def nz(x):
    x = unicodedata.normalize('NFD', str(x or '')).lower()
    x = ''.join(ch for ch in x if unicodedata.category(ch) != 'Mn')
    return ' '.join(re.sub(r'[^0-9a-z]+', ' ', x).split())

def country(x):
    c = nz(x); return CC.get(c, c)

def same_cc(fcc, comp):
    a, b = country(fcc), country(str(comp or '').split(':')[0])
    if not a or not b: return None
    if a in INTL or b in INTL: return None
    return a == b

def sim(a, b):
    import engine as E
    if not a or not b: return 0.0
    return max(E.sim_mb(a, b), E.sim_mb(b, a))

def mins(v):
    m = re.match(r'(\d+)', str(v or '')); return int(m.group(1)) if m else None

def pick(cands):
    """Μοναδική και σίγουρη επιλογή: και οι δύο ομάδες όμοιες, και καθαρά καλύτερη από τη δεύτερη."""
    cands.sort(key=lambda x: (x[0], x[1]), reverse=True)
    if not cands: return None
    lo, tot, k = cands[0]
    if lo < 0.55 or tot < 1.3: return None
    if len(cands) > 1 and tot - cands[1][1] < 0.25: return None
    return k

def tdiff(t1, t2):
    try:
        h1, m1 = map(int, t1.split(':')); h2, m2 = map(int, t2.split(':')); return abs((h1 * 60 + m1) - (h2 * 60 + m2))
    except Exception: return None

def map_fs(F, live, old):
    """Flashscore (live.json) ↔ Futbol24, ίδια μέρα: ώρα έναρξης ±20' (ή, αν παίζεται ήδη, ίδιο λεπτό ±8'), ίδια χώρα, όμοιες ομάδες."""
    out = {k: v for k, v in (old or {}).items() if v in F}
    used = set(out.values())
    for d, rows in (live.get('days') or {}).items():
        fd = [(k, f) for k, f in F.items() if f['d'] == d and k not in used]
        for r in rows:
            if r['id'] in out: continue
            cands = []
            for k, f in fd:
                if k in used: continue
                sc = same_cc(f['cc'], r.get('comp'))
                if sc is False: continue
                if r.get('t') and f['t']:
                    td = tdiff(r['t'], f['t'])
                    if td is None or td > 20: continue
                else:
                    if not (r.get('st') in ('live', 'ht') and f['st'] in ('live', 'ht')): continue
                    a, b = mins(r.get('min')), mins(f.get('min'))
                    if r.get('st') == f['st'] == 'live' and (a is None or b is None or abs(a - b) > 8): continue
                sh = max(sim(f['h'], r['h']), sim(f['hs'], r['h'])); sa = max(sim(f['a'], r['a']), sim(f['as'], r['a']))
                if sc is None and min(sh, sa) < 0.8: continue   # χωρίς επιβεβαίωση χώρας: μόνο πολύ σίγουρα ονόματα
                cands.append((min(sh, sa), sh + sa, k))
            k = pick(cands)
            if k: out[r['id']] = k; used.add(k)
    return out

def map_cp(F, CP, MAP, old, fsmap):
    """Αγώνες κουπονιού χωρίς Flashscore: αγγλικά ονόματα ΟΠΑΠ + ώρα κουπονιού (±20')."""
    out = {k: v for k, v in (old or {}).items() if v in F}
    used = set(out.values()) | set(fsmap.values())
    for d, c in (CP or {}).items():
        fd = [(k, f) for k, f in F.items() if f['d'] == d]
        if not fd: continue
        for m in c.get('matches') or []:
            key = f"{d}|{m['c']}"
            if key in out or MAP.get(key) or not m.get('he'): continue
            cands = []
            for k, f in fd:
                if k in used: continue
                td = tdiff(m.get('t') or '', f['t'])
                if td is None or td > 20: continue
                sc = same_cc(f['cc'], m.get('l'))
                if sc is False: continue
                sh = max(sim(f['h'], m['he']), sim(f['hs'], m['he'])); sa = max(sim(f['a'], m.get('ae') or ''), sim(f['as'], m.get('ae') or ''))
                if sc is None and min(sh, sa) < 0.8: continue
                cands.append((min(sh, sa), sh + sa, k))
            k = pick(cands)
            if k: out[key] = k; used.add(k)
    return out

# ---------- ένωση πηγών: κρατάμε όποια είναι πιο μπροστά ----------
RANK = {'sched': 0, 'live': 1, 'ht': 1, 'fin': 2}

def merge(r, f):
    if not f or f.get('st') == 'post': return r
    tr = (r.get('hg') or 0) + (r.get('ag') or 0) if r.get('hg') is not None else -1
    tf = (f.get('hg') or 0) + (f.get('ag') or 0) if f.get('hg') is not None else -1
    o = dict(r)
    if tf > tr or (tf == tr and RANK.get(f['st'], 0) >= RANK.get(r.get('st'), 0) and f['st'] != 'sched'):
        o.update(hg=f['hg'], ag=f['ag'], st=f['st'], min=f.get('min') or r.get('min'), src='f24')
    return o

def overlay_days(days):
    """Για το live.json: τα σκορ Flashscore ενημερώνονται από το Futbol24 όταν αυτό είναι μπροστά."""
    F = load(OUT, {}) or {}
    M, FS = F.get('m') or {}, F.get('fs') or {}
    if not M or not FS: return days
    return {d: [merge(r, M.get(FS.get(r['id']))) if FS.get(r['id']) else r for r in rows] for d, rows in days.items()}

def loop():
    prev, last_full = None, 0
    while True:
        t0 = time.time()
        try:
            F = parse(fetch())
            live = load(f'{WWW}/live.json', {}) or {}
            old = load(OUT, {}) or {}
            fs = map_fs(F, live, old.get('fs'))
            CP = (load(f'{WWW}/data/cpl.json', {}) or {}).get('coupons') or {}
            cp = map_cp(F, CP, load(f'{WWW}/fsd/map.json', {}) or {}, old.get('cp'), fs)
            sig = json.dumps([F, fs, cp], sort_keys=True)
            if sig != prev or time.time() - last_full > 60:   # γράφει μόνο όταν αλλάξει κάτι (ή κάθε λεπτό), ώστε το notifier να τρέχει αμέσως στα γκολ
                save(OUT, {'updated': ath(datetime.now(timezone.utc)).strftime('%Y-%m-%dT%H:%M:%S'), 'm': F, 'fs': fs, 'cp': cp, 'err': None})
                prev, last_full = sig, time.time()
        except Exception as e:
            print('f24', type(e).__name__, str(e)[:200], flush=True)
            try:
                o = load(OUT, {}) or {}; o['err'] = f'{type(e).__name__}: {str(e)[:150]}'; save(OUT, o)
            except Exception: pass
        time.sleep(max(1, EVERY - (time.time() - t0)))

if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    if len(sys.argv) > 1 and sys.argv[1] == 'once':
        for i, h in enumerate(HDR):
            try: F = parse(get(h)); print('παραλλαγή', i, len(F), 'αγώνες', sum(1 for f in F.values() if f['st'] in ('live', 'ht')), 'σε εξέλιξη')
            except Exception as e: print('παραλλαγή', i, type(e).__name__, str(e)[:120])
    else: loop()
