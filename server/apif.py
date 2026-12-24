"""API-Football (24/12): αποδόσεις bet365 δίπλα στα ✅. Δεν αλλάζει ποτέ τις προτάσεις ή τα ποσοστά.
Το κλειδί το βάζει ο διαχειριστής από τη σελίδα «Κωδικοί πρόσβασης», μένει μόνο στο KEY (0600) και δεν επιστρέφεται ποτέ."""
import json, os, re, sys, time, urllib.request, urllib.error, threading
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
WWW = '/var/www/smartbet'; KEY = '/var/lib/smartbet/apif.key'
API = 'https://v3.football.api-sports.io'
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
    if b.get('status'): return 200, {'set': bool(key()), 'n': _st()['n']}
    new = str(b.get('key', '')).strip()
    if not re.fullmatch(r'[A-Za-z0-9]{20,80}', new): return 400, {'err': 'Δεν μοιάζει με κλειδί. Αντέγραψέ το ολόκληρο, χωρίς κενά.'}
    r, er = get('/status', new)
    if er and re.search(r'token|key|HTTP 40[13]', er, re.I): return 400, {'err': 'Η υπηρεσία δεν δέχτηκε το κλειδί. Έλεγξε ότι το αντέγραψες ολόκληρο.'}
    if er or not isinstance(r, dict): return 502, {'err': 'Η υπηρεσία δεν απάντησε τώρα. Δοκίμασε ξανά σε λίγο.'}
    fd = os.open(KEY + '.tmp', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f: f.write(new)
    os.replace(KEY + '.tmp', KEY)
    threading.Thread(target=feed, daemon=True).start()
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

CNT = '/var/lib/smartbet/apif_state.json'; DAY_MAX = 95      # δωρεάν: 100 ερωτήματα την ημέρα (μηδενίζουν τα μεσάνυχτα UTC)
OUTB = f'{WWW}/data/b365.json'
def _st():
    """Κατάσταση: πόσα ερωτήματα έγιναν σήμερα (UTC) και αγώνας κουπονιού → αγώνας API."""
    S = load(CNT, {}) or {}; u = datetime.now(timezone.utc).date().isoformat()
    if S.get('u') != u: S = {**S, 'u': u, 'n': 72 if u == '2026-12-24' else 0}   # 24/12: είχαν ήδη γίνει οι δοκιμές
    return S
def ask(S, path):
    if S['n'] >= DAY_MAX: return None, 'όριο ημέρας'
    S['n'] += 1; save(CNT, S); r, e = get(path); time.sleep(7); return r, e

def _b365(r):
    """Αποδόσεις bet365 ανά σημείο, με τα ίδια σύμβολα με το κουπόνι."""
    o = {}
    for bk in (r[0].get('bookmakers') if r else None) or []:
        if bk.get('id') != 8: continue
        for b in bk.get('bets') or []:
            v = {str(x.get('value')): x.get('odd') for x in b.get('values') or []}
            for name, ks in (('Match Winner', (('Home', '1'), ('Draw', 'Χ'), ('Away', '2'))), ('Double Chance', (('Home/Draw', '1Χ'), ('Draw/Away', 'Χ2'))),
                             ('Goals Over/Under', (('Over 2.5', 'Over 2.5'), ('Under 2.5', 'Under 2.5'))), ('Both Teams Score', (('Yes', 'GG'), ('No', 'NG')))):
                if b.get('name') != name: continue
                for a, k in ks:
                    try: x = float(v.get(a) or 0)
                    except ValueError: x = 0
                    if x > 1: o[k] = x
    return o

def feed():
    """bet365 δίπλα στα ✅ (24/12). Σειρά: σημερινά ✅ που δεν έχουν ζητηθεί, σημερινά κοντά στην έναρξη (μία ανανέωση), και με ό,τι περισσεύει τα αυριανά.
    Πιο πέρα από αύριο το δωρεάν δεν δίνει πρόγραμμα αγώνων."""
    if not key() or not LOCK.acquire(blocking=False): return
    try:
        import fscollect as F
        now = F.ath_now().replace(tzinfo=None); D = [(now.date() + timedelta(days=i)).isoformat() for i in (0, 1)]; S = _st()
        CP = (load(f'{WWW}/data/cpl.json', {}) or {}).get('coupons') or {}
        O = {d: v for d, v in (load(OUTB, {}) or {}).items() if d >= D[0]}; ids = {k: v for k, v in (S.get('ids') or {}).items() if k[:10] >= D[0]}
        ko = lambda d, m: datetime.fromisoformat(f"{d}T{m['t']}:00")
        want = []
        for d in D:
            SB = (load(f'{WWW}/data/sb_{d}.json', {}) or {}).get('m') or {}
            for m in (CP.get(d) or {}).get('matches') or []:
                L = (SB.get(str(m['c'])) or {}).get('L') or {}; left = (ko(d, m) - now).total_seconds() / 3600
                if left <= 0.05 or not any(v and len(v) > 3 and v[3] for v in L.values()): continue
                e = (O.get(d) or {}).get(str(m['c'])); age = (now - datetime.fromisoformat(e['q'])).total_seconds() / 3600 if e else None
                if e is None: pr = 0 if d == D[0] else 2
                elif d == D[0] and left <= 2.5 and age > 2.5: pr = 1
                else: continue
                want.append((pr, d, m['t'], m))
        if not want: return
        tod = 0
        for m in (CP.get(D[0]) or {}).get('matches') or []:
            if ko(D[0], m) > now and (O.get(D[0]) or {}).get(str(m['c'])): tod += 1
        need = {d for _, d, _, m in want if f"{d}|{m['c']}" not in ids}; T = S.setdefault('fx', {})
        for d in sorted(need):   # το πρόγραμμα της μέρας ξαναζητείται το πολύ κάθε 3 ώρες
            if time.time() - T.get(d, 0) < 3 * 3600: continue
            r, e = ask(S, f'/fixtures?date={d}&timezone=Europe/Athens')
            if e or not r: print('b365 fixtures', d, e); continue
            T[d] = time.time()
            rows = [{'id': x['fixture']['id'], 'h': x['teams']['home']['name'], 'a': x['teams']['away']['name'], 't': (x['fixture'].get('date') or '')[11:16]} for x in r]
            M = _match({d: CP[d]}, {d: rows})[0]; TT = {x['id']: x['t'] for x in rows}; MT = {f"{d}|{m['c']}": m['t'] for m in CP[d]['matches']}
            ids.update({k: v for k, v in M.items() if TT.get(v) == MT.get(k)})   # μόνο με ίδια ώρα: ποτέ αποδόσεις άλλου αγώνα
        S['ids'] = ids; S['fx'] = {d: v for d, v in T.items() if d >= D[0]}; save(CNT, S); n = 0
        for pr, d, t, m in sorted(want, key=lambda x: x[:3]):
            fid = ids.get(f"{d}|{m['c']}")
            if not fid: continue
            if pr == 2 and S['n'] >= DAY_MAX - 5 - tod: break   # κρατάμε ερωτήματα για την ανανέωση των σημερινών
            r, e = ask(S, f'/odds?fixture={fid}&bookmaker=8')
            if e: print('b365', d, m['c'], e); break
            up = r[0].get('update') if r else None
            if up: up = (datetime.fromisoformat(up).astimezone(timezone.utc) + (now - datetime.now(timezone.utc).replace(tzinfo=None))).strftime('%Y-%m-%dT%H:%M')
            O.setdefault(d, {})[str(m['c'])] = {'o': _b365(r), 'at': up, 'q': now.strftime('%Y-%m-%dT%H:%M')}; save(OUTB, O); n += 1
        if n: print('b365 ok', n, 'ερωτήματα σήμερα', S['n'])
    finally: LOCK.release()

# ---- Στοιχεία για γνώμη AI μόνο από το API (δοκιμάστηκε 24/12, περιμένει απόφαση) ----
MIN_G = 6   # λιγότεροι από 6 αγώνες στη διοργάνωση για μία ομάδα = «δεν έχω γνώμη»
def facts(p, h, a):
    """Κείμενο για το AI από το /predictions: μόνο μετρημένα στοιχεία. Οι δικές τους προβλέψεις (percent, advice) ΔΕΝ δίνονται."""
    L, n = [], []
    for side, nm in (('home', h), ('away', a)):
        T = (p.get('teams') or {}).get(side) or {}; G = T.get('league') or {}; F = G.get('fixtures') or {}
        f = lambda k, w='total': ((F.get(k) or {}).get(w)) or 0
        n.append(f('played')); vs = 'home' if side == 'home' else 'away'; gr = 'εντός' if side == 'home' else 'εκτός'
        av = lambda k, w: (((G.get('goals') or {}).get(k) or {}).get('average') or {}).get(w)
        form = (G.get('form') or '')[-8:].translate(str.maketrans('WDL', 'ΝΙΗ'))
        cs, fs = G.get('clean_sheet') or {}, G.get('failed_to_score') or {}
        L += [f"{nm}, σε αυτή τη διοργάνωση φέτος: {f('played')} αγώνες, {f('wins')} νίκες, {f('draws')} ισοπαλίες, {f('loses')} ήττες, γκολ ανά αγώνα {av('for', 'total')} υπέρ και {av('against', 'total')} κατά, χωρίς να δεχτεί γκολ σε {cs.get('total')}, χωρίς να βάλει γκολ σε {fs.get('total')}.",
              f"  Μόνο {gr}: {f('played', vs)} αγώνες, {f('wins', vs)} νίκες, {f('draws', vs)} ισοπαλίες, {f('loses', vs)} ήττες, γκολ {av('for', vs)} υπέρ και {av('against', vs)} κατά, χωρίς να δεχτεί γκολ σε {cs.get(vs)}, χωρίς να βάλει σε {fs.get(vs)}.",
              f"  Τελευταίοι αγώνες (πιο πρόσφατος δεξιά): {form or 'άγνωστο'}."]
        l5 = ((T.get('last_5') or {}).get('goals') or {})
        if l5: L.append(f"  Τελευταίοι 5: γκολ {(l5.get('for') or {}).get('total')} υπέρ, {(l5.get('against') or {}).get('total')} κατά.")
    H = sorted((x for x in p.get('h2h') or [] if (x.get('goals') or {}).get('home') is not None), key=lambda x: x['fixture']['date'], reverse=True)[:8]
    hid = ((p.get('teams') or {}).get('home') or {}).get('id')
    L.append('Μεταξύ τους (πιο πρόσφατο πρώτο):' + ('' if H else ' κανένας αγώνας'))
    for x in H:
        g = (x.get('score') or {}).get('fulltime') or x['goals']; y = x['teams']['home']['id'] == hid
        L.append(f"  {x['fixture']['date'][8:10]}/{x['fixture']['date'][5:7]}/{x['fixture']['date'][:4]} {h if y else a} – {a if y else h} {g.get('home')}-{g.get('away')} ({x['league'].get('name')})")
    return '\n'.join(L), n

API_PROMPT = """Τα στοιχεία που παίρνεις είναι μετρημένα (σεζόν, εντός/εκτός, φόρμα, γκολ, μεταξύ τους αγώνες). Λίστα απουσιών και βαθμολογία ΔΕΝ σου δίνονται: ψάξε τες.
Βγάλε δική σου, ανεξάρτητη εκτίμηση."""
