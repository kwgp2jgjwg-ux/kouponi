"""Δοκιμή υπηρεσίας στοιχείων (API-Football), 24/12: ΜΟΝΟ σύγκριση, δεν αλλάζει τίποτα στην εφαρμογή.
Το κλειδί το βάζει ο διαχειριστής από τη σελίδα «Κωδικοί πρόσβασης», μένει μόνο στο KEY (0600) και δεν επιστρέφεται ποτέ.
Γράφει data/apif.json: πόσους αγώνες του κουπονιού έχει, τι στοιχεία δίνει και αν συμφωνούν τα σκορ."""
import json, os, re, sys, time, urllib.request, urllib.error, threading
from datetime import datetime, timedelta
from difflib import SequenceMatcher
WWW = '/var/www/smartbet'; KEY = '/var/lib/smartbet/apif.key'; OUT = f'{WWW}/data/apif.json'
API = 'https://v3.football.api-sports.io'
VER = 1          # νέα τιμή = ξανατρέχει η σύγκριση
LOCK = threading.Lock()

def load(p, d=None):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return d

def save(p, v):
    with open(p + '.tmp', 'w', encoding='utf-8') as f: json.dump(v, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(p + '.tmp', p)

def key():
    try: return open(KEY, encoding='utf-8').read().strip()
    except Exception: return ''

def get(path, k=None):
    """(response, errors). Η υπηρεσία γράφει τα λάθη μέσα στην απάντηση, με κωδικό 200."""
    req = urllib.request.Request(API + path, headers={'x-apisports-key': k or key(), 'Accept': 'application/json', 'User-Agent': 'SmartBet/1.0'})
    try: j = json.loads(urllib.request.urlopen(req, timeout=40).read().decode('utf-8'))
    except urllib.error.HTTPError as e: return None, f'HTTP {e.code}'
    except Exception as e: return None, type(e).__name__
    er = j.get('errors')
    return j.get('response'), (json.dumps(er, ensure_ascii=False)[:300] if er else '')

def save_key(b):
    if b.get('status'): return 200, {'set': bool(key()), 'rep': bool(load(OUT))}
    new = str(b.get('key', '')).strip()
    if not re.fullmatch(r'[A-Za-z0-9]{20,80}', new): return 400, {'err': 'Δεν μοιάζει με κλειδί. Αντέγραψέ το ολόκληρο, χωρίς κενά.'}
    r, er = get('/status', new)
    if er and re.search(r'token|key|HTTP 40[13]', er, re.I): return 400, {'err': 'Η υπηρεσία δεν δέχτηκε το κλειδί. Έλεγξε ότι το αντέγραψες ολόκληρο.'}
    if er or not isinstance(r, dict): return 502, {'err': 'Η υπηρεσία δεν απάντησε τώρα. Δοκίμασε ξανά σε λίγο.'}
    fd = os.open(KEY + '.tmp', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f: f.write(new)
    os.replace(KEY + '.tmp', KEY)
    threading.Thread(target=run, args=(True,), daemon=True).start()
    return 200, {'set': True}

def _n(s): return re.sub(r'[^a-z0-9 ]', ' ', (s or '').lower()).strip()
def _s(a, b): return SequenceMatcher(None, _n(a), _n(b)).ratio()

def _match(coupons, days):
    """1) ελληνικά ονόματα (ίδιος κανόνας με το Flashscore)· 2) για όσους μένουν, τα αγγλικά ονόματα του Flashscore με ίδια ώρα."""
    import fscollect as F
    M = F.mapping(coupons, days, {}); how = {k: 'gr' for k in M}
    FS = {r['id']: r for rows in ((load(f'{WWW}/live.json', {}) or {}).get('days') or {}).values() for r in rows}
    MAP = load(f'{WWW}/fsd/map.json', {}) or {}
    for d, c in coupons.items():
        for m in c.get('matches') or []:
            k = f"{d}|{m['c']}"; fr = FS.get(MAP.get(k))
            if k in M or not fr: continue
            best = None
            for r in days.get(d) or []:
                if r['t'] != m['t']: continue
                sh, sa = _s(r['h'], fr['h']), _s(r['a'], fr['a'])
                if max(sh, sa) >= .75 and min(sh, sa) >= .4 and (not best or sh + sa > best[0]): best = (sh + sa, r['id'])
            if best: M[k] = best[1]; how[k] = 'en'
    return M, how, FS, MAP

def run(force=False):
    if not key() or not LOCK.acquire(blocking=False): return
    try:
        old = load(OUT, {}) or {}
        if not force and old.get('v') == VER: return
        import fscollect as F
        now = F.ath_now().replace(tzinfo=None); t0 = now.date(); ER = {}
        st, _ = get('/status'); st = st if isinstance(st, dict) else {}
        plan = {'plan': (st.get('subscription') or {}).get('plan'), 'limit': (st.get('requests') or {}).get('limit_day')}   # τίποτα προσωπικό
        LG, e = get('/leagues?current=true'); time.sleep(7)
        if e: ER['leagues'] = e
        COV = {}
        for x in LG or []:
            s = next((y for y in x.get('seasons') or [] if y.get('current')), None)
            if s: c = s.get('coverage') or {}; COV[x['league']['id']] = {**{a: v for a, v in c.items() if a != 'fixtures'}, **(c.get('fixtures') or {})}
        CP = (load(f'{WWW}/data/cpl.json', {}) or {}).get('coupons') or {}
        days, info, used = {}, {}, []
        for i in range(-1, 7):
            d = (t0 + timedelta(days=i)).isoformat()
            r, e = get(f'/fixtures?date={d}&timezone=Europe/Athens'); time.sleep(7)
            if e: ER[d] = e
            if not r: continue
            used.append(d); days[d] = []
            for x in r:
                f = x['fixture']; T = x['teams']; g = (x.get('score') or {}).get('fulltime') or {}
                days[d].append({'id': f['id'], 'h': T['home']['name'], 'a': T['away']['name'], 't': (f.get('date') or '')[11:16]})
                info[f['id']] = {'lg': f"{x['league'].get('country')}: {x['league'].get('name')}", 'lid': x['league']['id'], 'st': f['status']['short'], 's': [g.get('home'), g.get('away')], 'h': T['home']['name'], 'a': T['away']['name'], 't': (f.get('date') or '')[11:16]}
        C = {d: CP[d] for d in used if CP.get(d)}
        M, how, FS, MAP = _match(C, days)
        out = {'v': VER, 'at': now.strftime('%Y-%m-%dT%H:%M'), 'plan': plan, 'err': ER, 'days': {}, 'miss': [], 'pairs': [], 'score': {'same': 0, 'diff': []}, 'cov': {}}
        LV = load(f'{WWW}/live.json', {}) or {}
        for d, c in C.items():
            ms = c.get('matches') or []; ok = 0
            for m in ms:
                k = f"{d}|{m['c']}"; x = info.get(M.get(k))
                if not x:
                    fr = FS.get(MAP.get(k)) or {}
                    out['miss'].append([k, m['t'], m['h'], m['a'], m['l'], fr.get('h'), fr.get('a'), [f"{r['h']} - {r['a']} ({info[r['id']]['lg']})" for r in days[d] if r['t'] == m['t']][:25]]); continue
                ok += 1; out['pairs'].append([k, m['t'], m['h'], m['a'], x['t'], x['h'], x['a'], x['lg'], how[k]])
                L = out['cov'].setdefault(x['lg'], {'n': 0, **(COV.get(x['lid']) or {'?': 1})}); L['n'] += 1
                fr = FS.get(MAP.get(k)) or ((LV.get('cp') or {}).get(d) or {}).get(str(m['c'])) or {}
                if x['st'] in ('FT', 'AET', 'PEN') and fr.get('st') == 'fin' and fr.get('hg') is not None:
                    if x['s'] == [fr['hg'], fr['ag']]: out['score']['same'] += 1
                    else: out['score']['diff'].append([k, m['h'], m['a'], x['s'], [fr['hg'], fr['ag']], x['st']])
            out['days'][d] = [len(ms), ok, len(days[d])]
        # τι δίνει στην πράξη: ένας τελειωμένος αγώνας ανά διοργάνωση (έως 12)
        out['real'] = []; seen = set()
        for k, mid in M.items():
            x = info[mid]
            if x['st'] not in ('FT', 'AET', 'PEN') or x['lg'] in seen or len(seen) >= 12: continue
            seen.add(x['lg']); r, e = get(f'/fixtures?id={mid}'); time.sleep(7)
            if e or not r: out['real'].append([x['lg'], e or 'κενό']); continue
            out['real'].append([x['lg'], {a: len(r[0].get(a) or []) for a in ('events', 'lineups', 'statistics', 'players')}])
        r, e = get(f'/injuries?date={t0.isoformat()}&timezone=Europe/Athens'); ids = {x['fixture']['id'] for x in r or []}
        out['inj'] = {'err': e, 'n': len(r or []), 'cp': sum(1 for k, v in M.items() if k[:10] == t0.isoformat() and v in ids)}
        save(OUT, out); print('apif ok', out['days'])
    except Exception as e:
        import traceback; traceback.print_exc()
        save(OUT, {'v': VER, 'fail': f'{type(e).__name__}: {e}'[:300]})
    finally: LOCK.release()

# ---- Δείγμα (24/12): αποδόσεις άλλων εταιρειών και στοιχεία πρόβλεψης για τους σημερινούς ✅. Μόνο για έλεγχο, δεν φαίνεται στην εφαρμογή. ----
OUT2 = f'{WWW}/data/apif_odds.json'; VER2 = 1
def sample():
    if not key() or (load(OUT2, {}) or {}).get('v') == VER2 or not LOCK.acquire(blocking=False): return
    try:
        import fscollect as F
        now = F.ath_now().replace(tzinfo=None); d = now.date().isoformat(); hm = now.strftime('%H:%M'); ER = []
        CP = ((load(f'{WWW}/data/cpl.json', {}) or {}).get('coupons') or {}).get(d) or {}
        SB = (load(f'{WWW}/data/sb_{d}.json', {}) or {}).get('m') or {}
        r, e = get(f'/fixtures?date={d}&timezone=Europe/Athens'); time.sleep(7)
        if e: ER.append(['fixtures', e])
        rows = [{'id': x['fixture']['id'], 'h': x['teams']['home']['name'], 'a': x['teams']['away']['name'], 't': (x['fixture'].get('date') or '')[11:16]} for x in r or []]
        M, _, _, _ = _match({d: CP}, {d: rows})
        ms = [m for m in CP.get('matches') or [] if m['t'] > hm and M.get(f"{d}|{m['c']}")]
        ok = lambda m: any(v and len(v) > 3 and v[3] for v in ((SB.get(str(m['c'])) or {}).get('L') or {}).values())
        ms.sort(key=lambda m: (not ok(m), m['t']))
        out = {'v': VER2, 'at': f'{d}T{hm}', 'm': [], 'pred': [], 'err': ER}
        for m in ms[:14]:
            r, e = get(f"/odds?fixture={M[d + '|' + str(m['c'])]}"); time.sleep(7)
            if e: ER.append([m['c'], e])
            B = {}
            for bk in (r[0].get('bookmakers') if r else None) or []:
                q = {}
                for b in bk.get('bets') or []:
                    v = {str(x.get('value')): x.get('odd') for x in b.get('values') or []}
                    if b.get('name') == 'Match Winner': q['1x2'] = [v.get('Home'), v.get('Draw'), v.get('Away')]
                    elif b.get('name') == 'Goals Over/Under': q['ou'] = [v.get('Over 2.5'), v.get('Under 2.5')]
                    elif b.get('name') == 'Both Teams Score': q['gg'] = [v.get('Yes'), v.get('No')]
                B[bk.get('name')] = q
            out['m'].append({'c': m['c'], 't': m['t'], 'h': m['h'], 'a': m['a'], 'l': m['l'], 'ok': ok(m), 'opap': m.get('o'), 'L': (SB.get(str(m['c'])) or {}).get('L'), 'upd': (r[0].get('update') if r else None), 'b': B})
        for m in ms[:3]:
            r, e = get(f"/predictions?fixture={M[d + '|' + str(m['c'])]}"); time.sleep(7)
            out['pred'].append([m['c'], e, r[0] if r else None])
        save(OUT2, out); print('apif sample ok', len(out['m']))
    except Exception as e:
        import traceback; traceback.print_exc(); save(OUT2, {'v': VER2, 'fail': f'{type(e).__name__}: {e}'[:300]})
    finally: LOCK.release()
