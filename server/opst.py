"""ΔΟΚΙΜΗ (27/12, με έγκριση): αποδόσεις πρακτορείου ΟΠΑΠ από την υπηρεσία ArbPlay, για να μη χρειάζεται ο υπολογιστής.
Μία κλήση, μία φορά. Γράφει μόνο data/opst_probe.json· η εφαρμογή δεν το διαβάζει και δεν αλλάζει τίποτα."""
import json, os, re, time
from collections import Counter
import arb
WWW, LIB = '/var/www/smartbet', '/var/lib/smartbet'; RAW = f'{LIB}/opst_raw.json'; OUT = f'{WWW}/data/opst_probe.json'; TRY = f'{LIB}/opst_try.json'; VER = 2

def events(x, path='', L=None):
    """όλες οι λίστες events μέσα στον φάκελο της υπηρεσίας, ενωμένες ανά αγώνα (οι αγορές είναι μοιρασμένες σε πολλές λίστες)"""
    top = L is None; L = [] if top else L
    if isinstance(x, dict):
        for k, v in x.items():
            if k == 'events' and isinstance(v, list): L.append((path, v))
            else: events(v, f'{path}/{k}', L)
    elif isinstance(x, list):
        for i, v in enumerate(x): events(v, f'{path}[]', L)
    if not top: return
    by = {}
    for _, evs in L:
        for e in evs:
            if not isinstance(e, dict) or not e.get('id'): continue
            b = by.setdefault(e['id'], {**e, 'markets': []}); have = {m.get('id') for m in b['markets']}
            b['markets'] += [m for m in e.get('markets') or [] if m.get('id') not in have]
            if e.get('retailCode') and not b.get('retailCode'): b['retailCode'] = e['retailCode']
    PATHS[:] = [[p, len(v)] for p, v in L][:60]
    return list(by.values())
PATHS = []

def cut(x, n=4): 
    if isinstance(x, dict): return {k: cut(v, n) for k, v in x.items()}
    return [cut(v, n) for v in x[:n]] if isinstance(x, list) else x

def nm(x): return x.get('name') if isinstance(x, dict) else x
def row(e):
    M = []
    for m in e.get('markets') or []:
        if re.search('Corner|Handicap|Draw No Bet|Half', str(m.get('name'))): continue
        extra = {k: v for k, v in m.items() if isinstance(v, (int, float, str, bool)) and k not in ('id', 'name', '__typename') and k in ('status', 'groupCode', 'handicapValue')}
        M.append([m.get('name'), extra, [[o.get('name'), o.get('subType'), next((p.get('decimal') for p in o.get('prices') or [] if isinstance(p, dict)), None), o.get('active', o.get('status'))] for o in m.get('outcomes') or []][:12]])
    return [e.get('id'), e.get('startTime'), e.get('name'), nm(e.get('class')), nm(e.get('type')), e.get('retailCode'), M, e.get('status')]

def probe():
    T = arb.load(TRY, {}) or {}
    if T.get('v') == VER or not arb.key(): return
    n = 0; er = ''
    if not os.path.exists(RAW):
        if T.get('n', 0) >= 2: return
        T['n'] = T.get('n', 0) + 1; arb.save(TRY, T)
        body, n, er = arb.ask('allwyn', '/v1/data/site_pregame_opapstore_soccer.json', arb.key())
        if er or not body: arb.save(OUT, {'err': (er or 'κενό').replace(arb.key(), '***')[:300]}); return
        fd = os.open(RAW, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'wb') as f: f.write(body)
    j = arb.load(RAW) or {}; E = events(j.get('data') or j); lim = time.strftime('%Y-%m-%d', time.gmtime(time.time() + 5 * 86400))
    arb.save(OUT, {'at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'bytes': n, 'size': os.path.getsize(RAW), 'top': {k: v for k, v in j.items() if not isinstance(v, (dict, list))},
                   'n': len(E), 'paths': PATHS, 'markets': Counter(str(m.get('name')) for e in E for m in e.get('markets') or []).most_common(25), 'sample': cut(E[:1], 2),
                   'rows': [row(e) for e in E if str(e.get('startTime', ''))[:10] <= lim or not re.match(r'\d{4}-', str(e.get('startTime', '')))]})
    T['v'] = VER; arb.save(TRY, T); print('opst δοκιμή', len(E), n, flush=True)
