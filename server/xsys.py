#!/usr/bin/env python3
"""SmartBet – Χ (ο ΜΟΝΟΣ τρόπος για ισοπαλίες, 23/12).
Βήμα 1: υποψήφιοι = ΟΛΑ τα Χ όλου του κουπονιού (όλες οι μέρες) με πιθανότητα Χ 30%+ (η ίδια πιθανότητα με τις μπάρες:
        65% αποδόσεις ΟΠΑΠ + 35% ανάλυση). Δοκιμή σε 31.447 αγώνες: 33%+ → Χ ~34% (★★★), 31-33% → ~31% (★★),
        30-31% → ~31% (★)· όλοι οι αγώνες ~26%. Περίπου 10-15 Χ στους 200 αγώνες. Το παλιό όριο «απόδοση Χ ≤ 3.00» διαγράφηκε.
Βήμα 2: σειρά από το πιο πιθανό (ισοβαθμία: βαθμός ισορροπίας / ισοπαλιών ομάδων / προϊστορίας).
Βήμα 3: το AI ελέγχει τους 10 καλύτερους και ΜΟΝΟ αφαιρεί όσους έχουν σοβαρό λόγο εναντίον (data/xai.json).
Βγάζει: «Χ της ημέρας» (ο καλύτερος κάθε μέρας), τη λίστα με όλα τα προτεινόμενα Χ, και συστήματα 3-4-5-6 με τους 6 καλύτερους
(ένα από όλους τους αγώνες, ένα μόνο από το κουπόνι). Σύστημα: επόμενο → κλειδώνει στην πρώτη σέντρα → παίζεται → ιστορικό με επιστροφή.
Αποτελέσματα από το αρχείο απολογισμού (arch.json)."""
import json, os
from datetime import datetime, timedelta, timezone
from itertools import combinations
from math import prod, comb

WWW = '/var/www/smartbet'
OUT = f'{WWW}/data/xsys.json'
XAI = f'{WWW}/data/xai.json'
PX_MIN = 30          # βήμα 1: πιθανότητα Χ 30%+
PX_TOP = 33          # ★★★ από 33%, ★★ 31-33%, ★ 30-31%
SYS_N = 6            # σύστημα 3-4-5-6 από 6 αγώνες
SYS_K = (3, 4, 5, 6)
STAKE = 0.25         # € ανά στήλη (42 στήλες = 10,50 €)
AI_TOP = 15          # πόσους καλύτερους ελέγχει το AI
# κλίμακες (μέσος, τυπική απόκλιση) από τη δοκιμή στους υποψήφιους (Χ ≤ 3.00) 2019-2025
Z = {'bal': (-0.0984, 0.0699), 'mkt': (0.3107, 0.0112), 'teams': (0.2929, 0.0747), 'h2h': (0.326, 0.2214)}

def load(p, d=None):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return d

def save(p, x):
    json.dump(x, open(p + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(p + '.tmp', p)

def ko_of(d, t):
    try: return datetime.fromisoformat(f'{d}T{t}:00+02:00')
    except Exception: return None

def rate(x, n):
    return x[0] / x[1] if x and len(x) == 2 and x[1] >= n else None

def score(o, xd):
    """Βαθμός βήματος 2 (μεγαλύτερος = πιο πιθανό Χ)."""
    s = sum(1 / v for v in o); pH, pD, pA = [1 / v / s for v in o]
    z = lambda k, v: (v - Z[k][0]) / Z[k][1] if v is not None else 0.0
    ht, at = rate((xd or {}).get('htr'), 8), rate((xd or {}).get('atr'), 8)
    teams = (ht + at) / 2 if ht is not None and at is not None else None
    return round(z('bal', -abs(pH - pA)) + z('mkt', pD) + z('teams', teams) + z('h2h', rate((xd or {}).get('h2r'), 3)), 3)

def candidates(CP, now):
    """Βήματα 1-2: όλοι οι υποψήφιοι όλου του κουπονιού (και όσοι άρχισαν, για τα κλειδωμένα), από τον καλύτερο."""
    today = (now + timedelta(hours=2)).date().isoformat()
    OP = (load(f'{WWW}/data/opap.json', {}) or {}).get('days') or {}
    out = []
    for d in sorted(CP):
        if d < today: continue
        SB = (load(f'{WWW}/data/sb_{d}.json', {}) or {}).get('m') or {}
        OPS = {str(x.get('id')): str(x.get('st') or '').upper() for x in (OP.get(d) or {}).get('matches') or []}
        for m in (CP[d] or {}).get('matches') or []:
            o = m.get('o') or []
            if len(o) != 3 or not all(o): continue
            if OPS.get(str(m.get('oid')), 'ACTIVE') not in ('ACTIVE', ''): continue   # παγωμένος/ακυρωμένος στον ΟΠΑΠ
            a = SB.get(str(m['c'])) or {}
            P = a.get('p') or {}
            if a.get('mix') and P.get('Χ') is not None: px = P['Χ']
            else: sm = sum(1 / v for v in o); px = 1 / o[1] / sm   # χωρίς ανάλυση: μόνο οι αποδόσεις
            px = round(100 * px)
            if px < PX_MIN: continue
            lead = a.get('lead1')
            if a.get('mt') == 'leg2' and lead and abs(lead[0] - lead[1]) >= 1: continue   # κανόνας τύπου αγώνα: ρεβάνς με προβάδισμα
            ko = ko_of(d, m['t'])
            if not ko: continue
            out.append({'d': d, 'c': m['c'], 't': m['t'], 'h': m['h'], 'a': m['a'], 'l': m.get('l', ''), 'x': 1 if m.get('xo') else 0,
                        'o': o[1], 'px': px, 'g': 3 if px >= PX_TOP else 2 if px >= 31 else 1, 'sc': score(o, a.get('xd')), 'ko': ko.timestamp()})
    return sorted(out, key=lambda r: (-r['px'], -r['sc'], r['o']))

def res_of(A, l):
    """Αποτέλεσμα αγώνα από το αρχείο: 'hit' / 'miss' / 'void' (αναβολή-ακύρωση) / None (δεν τελείωσε)."""
    e = (A.get(l['d']) or {}).get(str(l['c'])) or {}
    if e.get('off') in ('post', 'canc'): return 'void'
    s = e.get('s')
    if s: return 'hit' if s[0] == s[1] else 'miss'
    return None

def cur_of(CP, d, c, h=None, a=None):
    """Ο αγώνας όπως είναι ΤΩΡΑ στο κουπόνι. Όταν ένας αγώνας «εκτός κουπονιού» παίρνει κωδικό, αλλάζει ο αριθμός του (π.χ. 768144 → 1510):
    τον βρίσκουμε από το id του ΟΠΑΠ, ή από τις ίδιες ομάδες την ίδια μέρα (25/12: δύο Χ του συστήματος έμειναν χωρίς αποτέλεσμα)."""
    ms = (CP.get(d) or {}).get('matches') or []; s = str(c)
    f = next((m for m in ms if str(m['c']) == s), None) or next((m for m in ms if str(m.get('xc') or '') == s), None)
    if not f and int(c) >= 100000: f = next((m for m in ms if m.get('oid') and str(100000 + int(m['oid']) % 900000) == s), None)
    if not f and h and a: f = next((m for m in ms if m['h'] == h and m['a'] == a), None)
    return f

def relink(CP, l):
    """Ενημερώνει κωδικό, ώρα και «εκτός κουπονιού» μιας επιλογής Χ."""
    m = cur_of(CP, l['d'], l['c'], l.get('h'), l.get('a'))
    if m:
        l['c'] = m['c']; l['x'] = 1 if m.get('xo') else 0
        if m['t'] != l['t'] and ko_of(l['d'], m['t']): l['t'] = m['t']; l['ko'] = ko_of(l['d'], m['t']).timestamp()
    return l

def payout(legs):
    """Σύστημα 3-4-5-6: επιστροφή για 1 μονάδα ανά στήλη (αναβολή = απόδοση 1.00)."""
    w = [1.0 if l['r'] == 'void' else l['o'] for l in legs if l['r'] in ('hit', 'void')]
    return round(sum(prod(c) for k in SYS_K for c in combinations(w, k)), 2)

def cols():
    return sum(comb(SYS_N, k) for k in SYS_K)

KEYS = ('d', 'c', 't', 'h', 'a', 'l', 'x', 'o', 'px', 'g', 'sc', 'ko')

def sys_step(X, key, kind, pool, A, ts, now):
    """Συστήματα 3-4-5-6 (25/12). Το «επόμενο» (X[key]) αλλάζει μέχρι την πρώτη σέντρα του· τότε κλειδώνει και πάει σε όσα παίζονται (X['run']).
    Όταν τελειώσουν όλοι οι αγώνες του πάει στο ιστορικό (X['hist']). Κάθε Χ μπαίνει σε ένα μόνο σύστημα του ίδιου είδους (all / cp)."""
    RUN = X.setdefault('run', []); S = X.get(key)
    if S and any(l['ko'] <= ts for l in S['legs']): S['kind'] = kind; RUN.append(S); S = None
    for R in [r for r in RUN if r['kind'] == kind]:
        for l in R['legs']: l['r'] = res_of(A, l)
        if all(l['r'] or ts > l['ko'] + 36 * 3600 for l in R['legs']):
            for l in R['legs']: l['r'] = l['r'] or 'void'   # διακοπή / χωρίς αποτέλεσμα 36 ώρες μετά: απόδοση 1.00
            RUN.remove(R)
            X.setdefault('hist', []).append({**R, 'hits': sum(1 for l in R['legs'] if l['r'] == 'hit'), 'cols': cols(), 'ret': payout(R['legs']), 'end': now.strftime('%Y-%m-%dT%H:%M')})
    used = {(l['d'], str(l['c'])) for R in RUN + (X.get('hist') or []) if R['kind'] == kind for l in R['legs']}
    free = [r for r in pool if (r['d'], str(r['c'])) not in used]
    X[key] = {'id': now.strftime('%Y%m%d%H%M'), 'kind': kind, 'legs': [{**{k: r[k] for k in KEYS}, 'r': None} for r in free[:SYS_N]]} if len(free) >= SYS_N else None
    X['free_' + kind] = len(free)

def build(now=None):
    now = now or datetime.now(timezone.utc); ts = now.timestamp()
    CP = (load(f'{WWW}/data/cpl.json', {}) or {}).get('coupons') or {}
    A = load(f'{WWW}/data/arch.json', {}) or {}
    VETO = load(XAI, {}) or {}
    X = load(OUT, {}) or {}
    for S in [X.get('sys'), X.get('sysc')] + (X.get('run') or []):
        for l in (S or {}).get('legs') or []: relink(CP, l)
    for K in ('day', 'dayc'):
        for v in (X.get(K) or {}).values():
            if v: relink(CP, v)
    for l in X.get('all') or []: relink(CP, l)
    for d, M in (X.get('cl') or {}).items():
        for c in list(M):
            m = cur_of(CP, d, c, M[c].get('h'), M[c].get('a'))
            if m and str(m['c']) != c:
                e = M.pop(c); e['x'] = 1 if m.get('xo') else 0; e['t'] = m['t']; M.setdefault(str(m['c']), e)
    # διπλό σύστημα της 26/12 17:55 (ξανάπαιζε 1517 και 1519 που ήταν ήδη σε άλλο, επειδή είχαν μπει δύο φορές στο κουπόνι): σβήστηκε με έγκριση
    X['run'] = [S for S in X.get('run') or [] if not (S.get('id') == '202612261555' and S.get('kind') == 'all')]
    # ο ίδιος αγώνας μία φορά στη λίστα (όταν ένας «εκτός κουπονιού» πήρε κωδικό)
    seen = {}
    for l in X.get('all') or []: seen.setdefault((l['d'], str(l['c'])), l)
    X['all'] = list(seen.values())
    C = candidates(CP, now)
    vet = lambda r: ((VETO.get(r['d']) or {}).get(str(r['c'])) or [0])[0] == 1
    ok = [r for r in C if not vet(r)]
    up = [r for r in ok if r['ko'] > ts]
    # ---- Συστήματα 3-4-5-6: 'sys' από όλους τους αγώνες (και εκτός κουπονιού), 'sysc' μόνο από το κουπόνι ----
    for key, kind, pool in (('sys', 'all', up), ('sysc', 'cp', [r for r in up if not r['x']])): sys_step(X, key, kind, pool, A, ts, now)
    for k in ('alt', 'altc'): X.pop(k, None)   # οι «Εναλλακτικές» καταργήθηκαν (25/12)
    X['stake'] = STAKE
    X['cols'] = cols()
    # ---- Χ της ημέρας: ο καλύτερος κάθε μέρας· κλειδώνει στη σέντρα του ----
    D = X.get('day') or {}
    days = sorted({d for d in CP if d >= (now + timedelta(hours=2)).date().isoformat()})
    for d in days:
        cur = D.get(d)
        if cur and cur['ko'] <= ts: continue
        best = next((r for r in up if r['d'] == d), None)
        D[d] = {k: best[k] for k in KEYS} if best else None
    for d, v in D.items():
        if v: v['r'] = res_of(A, v)
    # ---- Χ της ημέρας μόνο από το κουπόνι του πρακτορείου (για «Με κωδικό»)· ίδιοι κανόνες ----
    DC = X.get('dayc') or {}
    upc = [r for r in up if not r['x']]
    for d in days:
        cur = DC.get(d)
        if cur and cur['ko'] <= ts: continue
        best = next((r for r in upc if r['d'] == d), None)
        DC[d] = {k: best[k] for k in KEYS} if best else None
    for d, v in DC.items():
        if v: v['r'] = res_of(A, v)
    # ---- Όλα τα πιθανά Χ όλου του κουπονιού (καρτέλα Χ): όσα δεν άρχισαν από τους τωρινούς, όσα άρχισαν μένουν όπως ήταν ----
    today = (now + timedelta(hours=2)).date().isoformat()
    old = [l for l in X.get('all') or [] if l['d'] >= today and l['ko'] <= ts]
    oldk = {(l['d'], l['c']) for l in old}
    AL = old + [{k: r[k] for k in KEYS} for r in up if (r['d'], r['c']) not in oldk]
    # πότε πρωτοβγήκε κάθε Χ, για το «ΝΕΟ» στην εφαρμογή
    N0 = X.get('n0') or {}; N1 = {}
    for l in AL:
        l['r'] = res_of(A, l); k = f"{l['d']}|{l['h']}|{l['a']}"; l['n'] = N1[k] = N0.get(k) or int(ts)
    X['n0'] = {**{k: v for k, v in N0.items() if k[:10] >= today}, **N1}; X['ts'] = int(ts)
    X['all'] = sorted(AL, key=lambda l: (-l['px'], -l['sc'], l['o']))
    # ---- Αρχείο όλων των υποψήφιων Χ (30%+): κλειδώνει στη σέντρα, για στατιστικά κουπόνι / εκτός ----
    CL = X.get('cl') or {}
    byd = {}
    for r in ok: byd.setdefault(r['d'], []).append(r)
    for d, L in byd.items():
        rc = 0
        for i, r in enumerate(L):
            if not r['x']: rc += 1
            if r['ko'] > ts: continue
            e = CL.setdefault(d, {}).get(str(r['c']))
            if not e:
                CL[d][str(r['c'])] = {'h': r['h'], 'a': r['a'], 't': r['t'], 'x': r['x'], 'o': r['o'], 'px': r['px'], 'g': r['g'], 'sc': r['sc'], 'ra': i + 1, 'rc': rc if not r['x'] else None}
    for d, M in CL.items():
        for c, e in M.items():
            if e.get('r') not in ('hit', 'miss', 'void'): e['r'] = res_of(A, {'d': d, 'c': c})
    keep = (now + timedelta(hours=2) - timedelta(days=120)).date().isoformat()
    X['day'] = {d: v for d, v in D.items() if d >= keep}
    X['dayc'] = {d: v for d, v in DC.items() if d >= keep}
    X['cl'] = {d: v for d, v in CL.items() if d >= keep}
    X['hist'] = [h for h in X.get('hist') or [] if h.get('end', '') >= keep]
    # για τον έλεγχο AI και τη σελίδα ελέγχου: οι καλύτεροι όλων και οι καλύτεροι του κουπονιού
    oc = [r for r in ok if not r['x']]
    T = ok[:AI_TOP] + oc[:AI_TOP] + ok[AI_TOP:AI_TOP * 2] + oc[AI_TOP:AI_TOP * 2]
    seen = set(); X['top'] = []
    for r in T:
        if (r['d'], r['c']) in seen: continue
        seen.add((r['d'], r['c'])); X['top'].append({k: r[k] for k in ('d', 'c', 'px', 'sc', 'o', 'x')})
    X['n'] = len(C)
    X['at'] = (now + timedelta(hours=2)).strftime('%Y-%m-%dT%H:%M')
    save(OUT, X)
    cleanup()
    return {'cand': len(C), 'sys': bool(X.get('sys')), 'sysc': bool(X.get('sysc')), 'days': sum(1 for d in days if D.get(d))}

def cleanup():
    """Σβήνει ό,τι έμεινε από τον παλιό κανόνα Χ στα αρχεία (xs, λίστα 'x', κρίσεις AI 'x')."""
    import glob
    for p in glob.glob(f'{WWW}/data/sb_*.json'):   # αναλύσεις παλιών ημερών (δεν ξαναγράφονται από την ανάλυση)
        D = load(p)
        if not isinstance(D, dict) or not os.access(p, os.W_OK): continue
        ch = False
        for e in (D.get('m') or {}).values():
            if not isinstance(e, dict): continue
            if 'xs' in e: e.pop('xs'); ch = True
            if isinstance(e.get('ls'), dict) and 'x' in e['ls']: e['ls'].pop('x'); ch = True
        if ch:
            try: save(p, D)
            except Exception as ex: print('xsys cleanup', p, ex)
    try: os.remove(f'{WWW}/data/aimark.json')   # η παλιά κρίση λιστών AI διαγράφηκε (23/12): τη θέση της πήραν οι 4 γραμμές του AI
    except Exception: pass
    for p, fix in ((f'{WWW}/data/arch.json', 'arch'),):
        D = load(p); ch = False
        if not isinstance(D, dict) or not os.access(p, os.W_OK): continue
        for day in D.values():
            if not isinstance(day, dict): continue
            for e in day.values():
                if not isinstance(e, dict): continue
                if fix == 'arch':
                    if 'xs' in e: e.pop('xs'); ch = True
                    if isinstance(e.get('ls'), dict) and 'x' in e['ls']: e['ls'].pop('x'); ch = True
                    if isinstance(e.get('ai'), dict) and 'x' in e['ai']: e['ai'].pop('x'); ch = True
        if ch:
            try: save(p, D)
            except Exception as e: print('xsys cleanup', p, e)

if __name__ == '__main__':
    print(json.dumps(build(), ensure_ascii=False))
