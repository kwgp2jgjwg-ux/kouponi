"""xG (27/12, εγκρίθηκε): αναμενόμενα γκολ από τους τελευταίους αγώνες κάθε ομάδας του κουπονιού, από τα στατιστικά του Flashscore.
Ο δέκτης τα μαζεύει αργά (feed), κάθε αγώνας διαβάζεται μία φορά και μένει στο XGF. Η ανάλυση (sbfs.py) τα παίρνει με factors():
μόνο στο Over/Under και στο Γκολ-Γκολ, και μόνο όταν ΚΑΙ ΟΙ ΔΥΟ ομάδες έχουν MIN+ αγώνες με xG· αλλιώς ο υπολογισμός μένει με τα γκολ.
Δοκιμή σε 8.992 παλιούς αγώνες (65/35 με αποδόσεις): Over/Under πάνω από το όριο 67,9% → 68,4%, Γκολ-Γκολ 66,4% → 68,6%."""
import json, os, time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
WWW, LIB = '/var/www/smartbet', '/var/lib/smartbet'; XGF = f'{LIB}/xg.json'; ATH = ZoneInfo('Europe/Athens')
ON = False                 # μπαίνει True αφού ελεγχθούν τα πρώτα στοιχεία
LAST, MIN, SH, DEC = 12, 6, 5, .95   # τελευταίοι αγώνες, ελάχιστοι με xG, βάρος μέσου όρου, οι πιο παλιοί μετράνε λιγότερο
PAUSE, TRY = 4, 4          # δευτερόλεπτα ανάμεσα σε σελίδες· τόσοι αγώνες χωρίς xG και η διοργάνωση θεωρείται χωρίς xG για μια εβδομάδα
DAY = 86400

def load(p, d=None):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return d
def save(p, v):
    t = f'{p}.{os.getpid()}.tmp'
    with open(t, 'w', encoding='utf-8') as f: json.dump(v, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(t, p)

def blocks(fd):
    """Οι τελευταίοι επίσημοι αγώνες (έως LAST, τελευταίος χρόνος) των δύο ομάδων, με την ταυτότητα της ομάδας"""
    from collections import Counter
    ov = (fd.get('hh') or {}).get('Overall') or {}; now = time.time(); out = []
    for k in [k for k in ov if k.startswith('Last matches')][:2]:
        L = ov[k]; c = Counter([x.get('hid') for x in L] + [x.get('aid') for x in L]).most_common(1)
        R = sorted((x for x in L if x.get('id') and now - 365 * DAY < x['ts'] < now - 3 * 3600 and 'friendly' not in (x.get('comp') or '').lower()), key=lambda x: -x['ts'])
        out.append((c[0][0] if c else None, R[:LAST]))
    return out if len(out) == 2 else []

# ---------- ανάλυση ----------
_C = {'at': 0, 'x': {}, 'mu': {}}
def pool():
    """xG ανά αγώνα και μέσοι όροι (γκολ, xG ανά ομάδα) κάθε διοργάνωσης με 30+ αγώνες· '' = όλες μαζί"""
    try: t = os.path.getmtime(XGF)
    except OSError: return {}, {}
    if t != _C['at']:
        X = (load(XGF, {}) or {}).get('m') or {}; S = {}
        for v in X.values():
            if v.get('x'):
                for k in ('', v['l']):
                    s = S.setdefault(k, [0, 0, 0]); s[0] += sum(v['g']); s[1] += sum(v['x']); s[2] += 2
        _C.update(at=t, x=X, mu={k: (s[0] / s[2], s[1] / s[2]) for k, s in S.items() if s[2] >= 60})
    return _C['x'], _C['mu']

def factors(fd):
    """(πολλαπλασιαστής γκολ γηπεδούχου, φιλοξενούμενου, αγώνες με xG) ή None. Πόσο διαφέρει η εικόνα του xG από την εικόνα των γκολ, στους ίδιους αγώνες."""
    X, MU = pool(); B = blocks(fd)
    if not B or '' not in MU: return None
    T = []
    for tid, R in B:
        q = []
        for r in R:
            v = X.get(r['id'])
            if not v or not v.get('x') or not tid: continue
            i = 0 if r['hid'] == tid else 1; mg, mx = MU.get(v['l']) or MU['']
            q.append((v['g'][i] / mg, v['g'][1 - i] / mg, v['x'][i] / mx, v['x'][1 - i] / mx))
        if len(q) < MIN: return None
        w = [DEC ** i for i in range(len(q))]; W = sum(w)
        T.append([(sum(a * z[j] for a, z in zip(w, q)) + SH) / (W + SH) for j in range(4)] + [len(q)])
    h, a = T; cut = lambda f: max(.6, min(1.6, f))
    return cut(h[2] * a[3] / (h[0] * a[1])), cut(a[2] * h[3] / (a[0] * h[1])), min(h[4], a[4])

def adjust(res, fd, C):
    """Διορθώνει μόνο Over 2.5 και Γκολ-Γκολ της ανάλυσης, πριν από την ανάμειξη με τις αποδόσεις"""
    if not ON or 'lh' not in res or not res.get('p') or not fd: return
    f = factors(fd)
    if not f: return
    A, B = C.sb_probs(res['lh'], res['la']), C.sb_probs(res['lh'] * f[0], res['la'] * f[1])
    for k in ('Over 2.5', 'GG'):
        if k in res['p']: res['p'][k] = round(min(.95, max(.05, res['p'][k] + B[k] - A[k])), 3)
    res['xg'] = [round(f[0], 2), round(f[1], 2), f[2]]

# ---------- συλλογή ----------
def todo(D):
    """Αγώνες που λείπουν, με σειρά: οι πιο κοντινές μέρες και οι πιο πρόσφατοι αγώνες πρώτα"""
    CP = (load(f'{WWW}/data/cpl.json', {}) or {}).get('coupons') or {}; MP = load(f'{WWW}/fsd/map.json', {}) or {}; X, LG = D['m'], D['lg']; now = datetime.now(ATH); out, seen = [], set()
    for i in range(6):
        d = (now.date() + timedelta(days=i)).isoformat(); Q = []
        for m in (CP.get(d) or {}).get('matches') or []:
            if f"{d}T{m['t']}" <= now.strftime('%Y-%m-%dT%H:%M'): continue
            mid = MP.get(d + '|' + str(m['c'])); fd = (load(f'{WWW}/fsd/{mid}.json') if mid else None) or {}
            for _, R in blocks(fd):
                for n, r in enumerate(R):
                    l = f"{r.get('cc')}: {r.get('comp')}"; v = X.get(r['id'])
                    if r['id'] in seen or (v and (v.get('x') or v.get('n', 1) > 1 or r['ts'] < time.time() - 3 * DAY or v['at'] > time.time() - DAY)): continue
                    s = LG.get(l) or {}
                    if s.get('no', 0) >= TRY and not s.get('yes') and s.get('at', 0) > time.time() - 7 * DAY: continue
                    seen.add(r['id']); Q.append((n, r, l))
        out += sorted(Q, key=lambda q: q[0])
    return out

def feed(limit=60):
    """Έως limit σελίδες σε κάθε πέρασμα. Σε 3 συνεχόμενα λάθη σταματά και συνεχίζει στο επόμενο."""
    import live
    D = load(XGF, {}) or {}; D.setdefault('m', {}); D.setdefault('lg', {}); T = todo(D); n = bad = ok = 0; err = ''
    for _, r, l in T:
        s = D['lg'].setdefault(l, {'no': 0, 'yes': 0})
        if s['no'] >= TRY and not s['yes'] and s.get('at', 0) > time.time() - 7 * DAY: continue
        if n >= limit or bad >= 3: break
        n += 1; time.sleep(PAUSE)
        try: S = live.parse_stats(live.fetch(f"https://www.flashscore.mobi/match/{r['id']}/?t=stats"))
        except Exception as e: bad += 1; err = f'{type(e).__name__}: {e}'[:160]; continue
        bad = 0; x = S.get('xg'); x = x if x and all(0 <= v < 12 for v in x) and sum(x) > 0 else None
        D['m'][r['id']] = {'t': r['ts'], 'l': l, 'h': r['h'], 'a': r['a'], 'g': [r['hg'], r['ag']], **({'x': x} if x else {}), 'n': (D['m'].get(r['id']) or {}).get('n', 0) + 1, 'at': int(time.time())}
        s['yes' if x else 'no'] += 1; s['at'] = int(time.time()); ok += bool(x)
    D['m'] = {k: v for k, v in D['m'].items() if v['t'] > time.time() - 400 * DAY}
    if n: save(XGF, D)
    left = max(0, len(T) - n)
    save(f'{WWW}/data/xgst.json', {'at': datetime.now(ATH).strftime('%Y-%m-%dT%H:%M'), 'on': ON, 'm': len(D['m']), 'x': sum(1 for v in D['m'].values() if v.get('x')), 'left': left, 'err': err,
         'lg': {k: [v['yes'], v['no']] for k, v in D['lg'].items()}, **({} if ON else {'chk': [[v['t'], v['h'], v['a'], *v['g'], *v['x']] for v in D['m'].values() if v.get('x')]})})
    return left if not err else -1
