"""ΔΟΚΙΜΗ (27/12, με έγκριση): αποδόσεις πρακτορείου ΟΠΑΠ από την υπηρεσία ArbPlay, για να μη χρειάζεται ο υπολογιστής.
Μία κλήση, μία φορά. Γράφει μόνο data/opst_probe.json· η εφαρμογή δεν το διαβάζει και δεν αλλάζει τίποτα."""
import json, os, re, time
from collections import Counter
import arb
WWW, LIB = '/var/www/smartbet', '/var/lib/smartbet'; RAW = f'{LIB}/opst_raw.json'; OUT = f'{WWW}/data/opst_probe.json'; TRY = f'{LIB}/opst_try.json'; VER = 1

def events(x):
    """η λίστα events, όπου κι αν βρίσκεται μέσα στον φάκελο της υπηρεσίας"""
    if isinstance(x, dict):
        if isinstance(x.get('events'), list) and x['events']: return x['events']
        for v in x.values():
            r = events(v)
            if r: return r
    elif isinstance(x, list):
        for v in x[:50]:
            r = events(v)
            if r: return r
    return []

def cut(x, n=4): 
    if isinstance(x, dict): return {k: cut(v, n) for k, v in x.items()}
    return [cut(v, n) for v in x[:n]] if isinstance(x, list) else x

def nm(x): return x.get('name') if isinstance(x, dict) else x
def row(e):
    M = []
    for m in e.get('markets') or []:
        extra = {k: v for k, v in m.items() if isinstance(v, (int, float, str, bool)) and k not in ('id', 'name', '__typename') and re.search(r'line|handicap|point|status|active|group|suspend', k, re.I)}
        M.append([m.get('name'), extra, [[o.get('name'), o.get('subType'), next((p.get('decimal') for p in o.get('prices') or [] if isinstance(p, dict)), None), o.get('active', o.get('status'))] for o in m.get('outcomes') or []][:12]])
    return [e.get('id'), e.get('startTime'), e.get('name'), nm(e.get('class')), nm(e.get('type')), e.get('retailCode'), M]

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
                   'n': len(E), 'markets': Counter(str(m.get('name')) for e in E for m in e.get('markets') or []).most_common(40), 'sample': cut(sorted(E, key=lambda e: -len(e.get('markets') or []))[:2]),
                   'rows': [row(e) for e in E if str(e.get('startTime', ''))[:10] <= lim or not re.match(r'\d{4}-', str(e.get('startTime', '')))]})
    T['v'] = VER; arb.save(TRY, T); print('opst δοκιμή', len(E), n, flush=True)
