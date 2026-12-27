"""ΔΟΚΙΜΗ (27/12, με έγκριση): αποδόσεις πρακτορείου ΟΠΑΠ από την υπηρεσία ArbPlay, για να μη χρειάζεται ο υπολογιστής.
Μία κλήση, μία φορά. Γράφει μόνο data/opst_probe.json· η εφαρμογή δεν το διαβάζει και δεν αλλάζει τίποτα."""
import json, os, re, time
from collections import Counter
import arb
WWW, LIB = '/var/www/smartbet', '/var/lib/smartbet'; RAW = f'{LIB}/opst_raw.json'; OUT = f'{WWW}/data/opst_probe.json'; TRY = f'{LIB}/opst_try.json'; VER = 3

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
    """2η δοκιμή (27/12, με έγκριση): μία κλήση στο αρχείο live πρακτορείων — έχει 1-Χ-2 και για αγώνες που δεν άρχισαν;"""
    T = arb.load(TRY, {}) or {}
    if T.get('v') == VER or not arb.key(): return
    L = f'{LIB}/opst_live.json'; n = 0
    if not os.path.exists(L):
        if T.get('ln', 0) >= 1: return
        T['ln'] = 1; arb.save(TRY, T)
        body, n, er = arb.ask('allwyn', '/v1/data/site_live_opapstore_soccer.json', arb.key())
        if er or not body: arb.save(OUT, {'err': (er or 'κενό').replace(arb.key(), '***')[:300]}); return
        fd = os.open(L, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'wb') as f: f.write(body)
    j = arb.load(L) or {}; E = events(j.get('data') or j)
    arb.save(OUT, {'at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'bytes': n, 'top': {k: v for k, v in j.items() if not isinstance(v, (dict, list))}, 'n': len(E), 'paths': PATHS, 'keys': {k: (type(v).__name__ if isinstance(v, (dict, list)) else str(v)[:60]) for k, v in (j.get('data') or {}).items()} if isinstance(j.get('data'), dict) else None,
                   'groups': Counter(str(m.get('groupCode')) for e in E for m in e.get('markets') or []).most_common(20),
                   'rows': [[e.get('id'), e.get('startTime'), e.get('name'), e.get('started'), e.get('liveNow'), e.get('status'), e.get('retailCode'),
                             next(([[o.get('subType'), next((p.get('decimal') for p in o.get('prices') or []), None)] for o in m.get('outcomes') or []] for m in e.get('markets') or [] if m.get('groupCode') == 'MATCH_RESULT'), None)] for e in E]})
    T['v'] = VER; arb.save(TRY, T); print('opst δοκιμή live', len(E), n, flush=True)
