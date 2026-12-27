"""Αρχείο πρακτορείων ΟΠΑΠ από το ArbPlay (RapidAPI, 27/12): αγγλικά ονόματα, κωδικός, διπλή, Over/Under, Γκολ-Γκολ — όχι 1-Χ-2.
2 κλήσεις τη μέρα (10:40, 21:40). Εφεδρεία: αν το κουπόνι δεν έχει ανανεωθεί 75΄, ανανεώνει τις αποδόσεις του από εδώ (έως κάθε 3 ώρες).
Δωρεάν 100 κλήσεις τον μήνα, όριο arb.CAP. Κρατιέται μόνο στον server (LIB)."""
import json, os, time
from datetime import datetime
import arb
LIB = '/var/lib/smartbet'; OUT = f'{LIB}/opst.json'; ST = f'{LIB}/opst_state.json'; SLOTS = ('10:40', '21:40')

def events(x):
    """όλες οι λίστες events, ενωμένες ανά αγώνα (οι αγορές είναι μοιρασμένες)"""
    by = {}
    def go(v):
        if isinstance(v, dict):
            for k, w in v.items():
                if k == 'events' and isinstance(w, list):
                    for e in w:
                        if not isinstance(e, dict) or not e.get('id'): continue
                        b = by.setdefault(str(e['id']), {**e, 'markets': []}); b['markets'] += e.get('markets') or []
                        if e.get('retailCode') and not b.get('retailCode'): b['retailCode'] = e['retailCode']
                else: go(w)
        elif isinstance(v, list):
            for w in v: go(w)
    go(x); return by

def parse(j):
    """{id: {he, ae, k, mk: {dc: [1Χ, Χ2], 12, ou, ou15, ou35, gg}, o}}"""
    R = {}
    for i, e in events(j).items():
        t = {x.get('side'): ' '.join(str(x.get('name') or '').split()) for x in e.get('teams') or [] if isinstance(x, dict)}; mk, o3 = {}, []
        for m in e.get('markets') or []:
            if m.get('status') != 'ACTIVE': continue
            P = {}
            for o in m.get('outcomes') or []:
                v = next((p.get('decimal') for p in o.get('prices') or [] if isinstance(p, dict) and p.get('decimal')), None)
                if v and o.get('active', True): P[str(o.get('subType'))] = P[str(o.get('name'))] = float(v)
            g, n = m.get('groupCode'), m.get('handicapValue')
            if g == 'DOUBLE_CHANCE' and all(P.get(k) for k in '12'): mk['dc'] = [P['1'], P['2']]; mk['12'] = P.get('3')
            elif g == 'BOTH_TEAMS_TO_SCORE' and P.get('Yes') and P.get('No'): mk['gg'] = [P['Yes'], P['No']]
            elif g == 'TOTAL_GOALS_OVER/UNDER' and n in (1.5, 2.5, 3.5) and P.get('Over') and P.get('Under'): mk[{1.5: 'ou15', 2.5: 'ou', 3.5: 'ou35'}[n]] = [P['Over'], P['Under']]
            elif g == 'MATCH_RESULT' and all(P.get(k) for k in 'HDA'): o3 = [P['H'], P['D'], P['A']]
        c = str(e.get('retailCode') or '')
        R[i] = {'he': t.get('HOME') or '', 'ae': t.get('AWAY') or '', 'k': int(c) if c.isdigit() else 0, 'mk': mk, **({'o': o3} if o3 else {})}
    return R

def data(): return (arb.load(OUT, {}) or {}).get('m') or {}

def feed(stale):
    """κατεβάζει όταν είναι ώρα του· stale=True: το κουπόνι έχει μείνει πίσω. Επιστρέφει True αν ήρθαν νέα στοιχεία"""
    if not arb.key(): return False
    now = datetime.now(arb.ATH); S = arb.load(ST, {}) or {}; due = [x for x in SLOTS if x <= now.strftime('%H:%M')]
    slot = f"{now.date().isoformat()} {due[-1]}" if due else ''
    if not ((slot and S.get('slot', '') < slot) or (stale and time.time() - S.get('ts', 0) > 3 * 3600) or not os.path.exists(OUT)): return False
    if time.time() - S.get('ts', 0) < 1200: return False
    S['ts'] = time.time(); arb.save(ST, S)
    body, n, er = arb.ask('allwyn', '/v1/data/site_pregame_opapstore_soccer.json', arb.key())
    try: j = json.loads(body) if body and not er else {}; R = parse(j.get('data') or {}) if j.get('status') == 'ok' else {}
    except ValueError: R = {}
    if len(R) < 5: print('opst', (er or 'κενό').replace(arb.key(), '***')[:160], flush=True); return False
    arb.save(OUT, {'at': now.strftime('%Y-%m-%dT%H:%M'), 'm': R}); S['slot'] = slot or S.get('slot', ''); arb.save(ST, S); print('opst', len(R), n, flush=True)
    return True

def backup(D, now):
    """Εφεδρεία: {μέρα: αγώνες} του opap.json με φρέσκες τιμές πρακτορείου. Το 1-Χ-2 μένει μόνο αν ταιριάζει με τη νέα διπλή (κάτω από 3 μονάδες)· αλλιώς φεύγει, δεν υπολογίζεται."""
    R = data(); out = {}; nowk = now.strftime('%Y-%m-%dT%H:%M')
    for d, v in D.items():
        ms, ch = [], 0
        for e in v.get('matches') or []:
            x = R.get(str(e['id']))
            if not x or f"{d}T{e['t']}" <= nowk: ms.append(e); continue
            q = x['mk']; mk = {**(e.get('mk') or {})}; ch += 1; o = x.get('o') or e.get('o') or []
            for k in ('ou', 'ou15', 'ou35', 'gg'):
                if q.get(k): mk[k] = q[k]
            for k in ('g', 'ht'): mk.pop(k, None)
            if q.get('dc'): mk['dc'] = [q['dc'][0], q.get('12'), q['dc'][1]]
            if not x.get('o') and len(o) == 3 and q.get('dc') and q.get('12'):
                a, b, c = 1 / q['dc'][0], 1 / q['dc'][1], 1 / q['12']; s = (a + b + c) / 2; t = sum(1 / z for z in o)
                if max(abs(u - w) for u, w in zip([(s - b) / s, (s - c) / s, (s - a) / s], [1 / z / t for z in o])) >= .03: o = []
            ms.append({**e, 'o': o, 'mk': mk, 'k': x['k'] or e.get('k') or 0})
        if ch: out[d] = {'matches': ms}
    return out
