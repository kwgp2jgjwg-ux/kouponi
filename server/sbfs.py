#!/usr/bin/env python3
"""SmartBet – η μία ανάλυση, με τα στοιχεία του flashscore.com (fsd/<id>.json) και το κουπόνι του Agones.
Χωρίς αποδόσεις στην πρόβλεψη: οι αποδόσεις μπαίνουν ΜΟΝΟ για να κρυφτούν όσα είναι κάτω από 1.30.
Πηγές (ίδια βάρη με το SmartBet v2): σεζόν συνολικά 35%, σεζόν έδρα/εκτός 20%, φόρμα 8 τελευταίων πρωταθλήματος 30%,
8 τελευταίοι εντός (γηπεδούχος) / εκτός (φιλοξενούμενος) πρωταθλήματος 15%, και προϊστορία έως 20% (με 4+ αναμετρήσεις).
Γράφει /var/www/smartbet/data/sb_<D>.json = {"date","updated","m": {κωδικός: ανάλυση}}."""
import json, os, re, sys, time
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sbcore as C

WWW = '/var/www/smartbet'
DAY = 86400

def load(p, d=None):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return d

def league_of(bc):
    parts = [x.strip() for x in (bc or '').split('>') if x.strip()]
    if len(parts) < 3: return None, None
    return parts[1].upper(), re.split(r'\s+-\s+', parts[-1])[0].strip()

def team_rows(lst, team_id):
    """Από τη σκοπιά της ομάδας: (ts, comp, country, gf, ga, venue H/A, αντίπαλος)."""
    out = []
    for x in lst:
        home = x['hid'] == team_id if team_id else x.get('side') == 'home'
        if team_id and x['hid'] != team_id and x['aid'] != team_id: continue
        out.append({'ts': x['ts'], 'comp': x['comp'], 'cc': (x.get('cc') or '').upper(), 'gf': x['hg'] if home else x['ag'],
                    'ga': x['ag'] if home else x['hg'], 'v': 'H' if home else 'A', 'opp': x['a'] if home else x['h']})
    return sorted(out, key=lambda r: -r['ts'])

def season(rows):
    """Αγώνες της τρέχουσας σεζόν: σταματά στο πρώτο κενό 40+ ημερών (καλοκαιρινή διακοπή)."""
    out = []
    for i, r in enumerate(rows):
        if i and rows[i - 1]['ts'] - r['ts'] > 40 * DAY: break
        out.append(r)
    return out

def form_str(rows): return ''.join('Ν' if r['gf'] > r['ga'] else 'Ι' if r['gf'] == r['ga'] else 'Η' for r in rows)

def analyse(m, fd, now_ts, mk=None):
    hh = fd.get('hh') or {}
    ov = hh.get('Overall') or {}
    blocks = [k for k in ov if k.startswith('Last matches')]
    h2h = ov.get('Head-to-head matches') or []
    if len(blocks) < 2: return {'verdict': 'pending', 'why': 'χωρίς στοιχεία Flashscore'}
    lh_all, la_all = ov[blocks[0]], ov[blocks[1]]
    # ταυτότητες ομάδων: η ομάδα που υπάρχει σε όλους τους αγώνες της λίστας της
    def tid(lst):
        from collections import Counter
        c = Counter([x['hid'] for x in lst] + [x['aid'] for x in lst]); return c.most_common(1)[0][0] if c else None
    hid, aid = tid(lh_all), tid(la_all)
    cc, comp = league_of(fd.get('bc'))
    if not comp: return {'verdict': 'pending', 'why': 'άγνωστη διοργάνωση'}
    lg = lambda rows: [r for r in rows if r['comp'] == comp and r['cc'] == cc and r['ts'] < now_ts]
    H, A = lg(team_rows(lh_all, hid)), lg(team_rows(la_all, aid))
    if len(H) < 4 or len(A) < 4:
        return {'verdict': 'pending', 'why': f'λίγοι αγώνες πρωταθλήματος ({len(H)}/{len(A)})', 'league': f'{cc}: {comp}'}
    sH, sA = season(H), season(A)
    # στοιχεία σε μορφή που περιμένει το μοντέλο SmartBet v2
    def tot(rows): return {'p': len(rows), 'gf': sum(r['gf'] for r in rows), 'ga': sum(r['ga'] for r in rows)}
    def rec3(rows):
        w = sum(r['gf'] > r['ga'] for r in rows); d = sum(r['gf'] == r['ga'] for r in rows)
        return [w, d, len(rows) - w - d, sum(r['gf'] for r in rows), sum(r['ga'] for r in rows)]
    shH, saA = [r for r in sH if r['v'] == 'H'], [r for r in sA if r['v'] == 'A']
    rec = {'total': [{'name': m['h'], **tot(sH)}, {'name': m['a'], **tot(sA)}],
           'home': {m['h']: rec3(shH)}, 'away': {m['a']: rec3(saA)}} if len(sH) >= 3 and len(sA) >= 3 else None
    f8h, f8a = H[:8], A[:8]
    hl = [r for r in H if r['v'] == 'H'][:8]; al = [r for r in A if r['v'] == 'A'][:8]
    hs = [x for x in h2h if x['ts'] < now_ts and x['ts'] > now_ts - 6 * 365 * DAY and 'Friendly' not in (x['comp'] or '')][:10]
    h2hs = [((x['hg'], x['ag']) if x['hid'] == hid else (x['ag'], x['hg'])) for x in hs]
    st = {'hf': form_str(f8h), 'af': form_str(f8a), 'hfg': [sum(r['gf'] for r in f8h), sum(r['ga'] for r in f8h)],
          'afg': [sum(r['gf'] for r in f8a), sum(r['ga'] for r in f8a)],
          'hhl': [(r['gf'], r['ga']) for r in hl], 'ahl': [(r['gf'], r['ga']) for r in al], 'h2hs': h2hs}
    res = C.sb_predict(m, st, rec, None)
    if 'lh' in res:
        M0 = C.sb_matrix(res['lh'], res['la'])
        res['p']['Over 1.5'] = round(sum(M0[i][j] for i in range(len(M0)) for j in range(len(M0)) if i + j >= 2), 3)
    if res.get('pick') and 'lh' in res:
        # πιθανότερο σκορ ΜΕΣΑ στην πρόταση (π.χ. για Over 2.5 μόνο σκορ με 3+ γκολ), ώστε να μη δείχνει 1-1 δίπλα σε Over
        M = C.sb_matrix(res['lh'], res['la']); n = len(M)
        ok = [(M[i][j], i, j) for i in range(n) for j in range(n) if C.sb_grade(res['pick'], i, j)]
        ok.sort(reverse=True)
        res['tops'] = [f'{i}-{j}' for _, i, j in ok[:3]]
    ab = fd.get('absent') or {}
    res.update({'league': f'{cc}: {comp}', 'hf': st['hf'], 'af': st['af'],
                'hhf': form_str(hl), 'aaf': form_str(al), 'h2h': [f"{a}-{b}" for a, b in h2hs],
                'h2hr': [sum(a > b for a, b in h2hs), sum(a == b for a, b in h2hs), sum(a < b for a, b in h2hs)],
                'out': {s: [p['n'] for p in (ab.get('out') or {}).get(s, [])] for s in ('home', 'away')},
                'doubt': {s: [p['n'] for p in (ab.get('doubt') or {}).get(s, [])] for s in ('home', 'away')},
                'season': [len(sH), len(sA)], 'mid': fd.get('mid'), 'at': fd.get('at')})
    # αποδόσεις: ΜΟΝΟ για να κρυφτεί ό,τι είναι κάτω από 1.30 (ο άσσος/διπλός από το κουπόνι)
    if res.get('pick'):
        res['odd'] = C.sb_odd_of(m, mk, res['pick'])  # 1/Χ/2 από το κουπόνι, 1Χ/Χ2/Over/GG από τις αγορές του Agones
        res['verdict'] = 'low' if (res['odd'] and res['odd'] < 1.30) else 'play'
    return res

def coupons_merged(B):
    """Κουπόνι: το πιο πρόσφατο από (α) bundle (ενημέρωση Claude) και (β) agones.json (Chrome του χρήστη)."""
    out = {k[8:]: v for k, v in B.items() if k.startswith('coupons/')}
    A = (load(f'{WWW}/data/agones.json', {}) or {}).get('days') or {}
    for d, doc in A.items():
        if doc.get('matches') and (d not in out or str(doc.get('updated', '')) > str(out[d].get('updated', ''))):
            out[d] = doc
    return out

def run(now=None):
    B = (load(f'{WWW}/data/bundle.json', {}) or {}).get('docs') or {}
    M = load(f'{WWW}/fsd/map.json', {}) or {}
    now = now or datetime.now(timezone.utc)
    ath = now + timedelta(hours=2)
    out = {}
    CP = coupons_merged(B)
    for i in (0, 1):
        d = (ath.date() + timedelta(days=i)).isoformat()
        c = CP.get(d)
        if not c: continue
        MK = (B.get(f'markets/{d}') or {}).get('m') or {}
        R = {}
        for m in c.get('matches') or []:
            mid = M.get(f"{d}|{m['c']}")
            fd = load(f'{WWW}/fsd/{mid}.json') if mid else None
            ko = datetime.fromisoformat(f"{d}T{m['t']}:00+02:00").timestamp()
            R[str(m['c'])] = analyse(m, fd, ko, MK.get(str(m['c']))) if fd else {'verdict': 'pending', 'why': 'δεν βρέθηκε στο Flashscore' if not mid else 'αναμονή στοιχείων'}
        doc = {'date': d, 'updated': ath.strftime('%Y-%m-%dT%H:%M'), 'm': R}
        p = f'{WWW}/data/sb_{d}.json'
        json.dump(doc, open(p + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(p + '.tmp', p)
        out[d] = {k: sum(1 for v in R.values() if v.get('verdict') == k) for k in ('play', 'low', 'avoid', 'pending')}
    return out

if __name__ == '__main__':
    print(json.dumps(run(), ensure_ascii=False))
