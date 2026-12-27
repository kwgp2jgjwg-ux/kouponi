"""ΔΟΚΙΜΗ (27/12, με έγκριση): 1-Χ-2 του Πάμε Στοίχημα από την υπηρεσία OddsPapi, για να μη χρειάζεται ο υπολογιστής.
Το κλειδί το βάζει ο διαχειριστής από τη σελίδα «Κωδικοί πρόσβασης», μένει μόνο στο KEY (0600) και δεν επιστρέφεται ούτε γράφεται πουθενά.
Δωρεάν 250 κλήσεις τον μήνα. Η δοκιμή κάνει έως 9 κλήσεις και γράφει μόνο data/oddsp_probe.json· η εφαρμογή δεν το διαβάζει."""
import gzip, json, os, re, threading, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from zoneinfo import ZoneInfo
WWW, LIB = '/var/www/smartbet', '/var/lib/smartbet'; KEY = f'{LIB}/oddsp.key'; CNT = f'{LIB}/oddsp_state.json'; RAW = f'{LIB}/oddsp_raw.json'
OUT = f'{WWW}/data/oddsp_probe.json'; CAP = 245; TESTMAX = 9; VER = 1; ATH = ZoneInfo('Europe/Athens'); LOCK = threading.Lock(); BM = 'pamestoixima.gr'

def load(p, d=None):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return d
def save(p, v, private=False):
    fd = os.open(p + '.tmp', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600 if private else 0o644)
    with os.fdopen(fd, 'w', encoding='utf-8') as f: json.dump(v, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(p + '.tmp', p)
def key():
    try: return open(KEY, encoding='utf-8').read().strip()
    except Exception: return ''
def used():
    S = load(CNT, {}) or {}; mo = datetime.now(ATH).strftime('%Y-%m')
    return S if S.get('mo') == mo else {'mo': mo, 'n': 0}

def ask(path, k, **q):
    """(απάντηση, λάθος) — το κλειδί δεν βγαίνει ποτέ σε μήνυμα"""
    S = used()
    if S['n'] >= CAP: return None, 'όριο μήνα'
    S['n'] += 1; save(CNT, S, True)
    req = urllib.request.Request(f'https://api.oddspapi.io/v4/{path}?' + urllib.parse.urlencode({**q, 'apiKey': k}), headers={'Accept-Encoding': 'gzip', 'User-Agent': 'SmartBet/1.0'})
    try:
        r = urllib.request.urlopen(req, timeout=90); b = r.read(80_000_000)
        return json.loads(gzip.decompress(b) if r.headers.get('Content-Encoding') == 'gzip' else b), ''
    except urllib.error.HTTPError as e:
        try: t = e.read(300).decode('utf-8', 'replace')
        except Exception: t = ''
        return None, f'HTTP {e.code} {t}'.replace(k, '***')
    except Exception as e: return None, type(e).__name__

def save_key(b):
    if b.get('status'): return 200, {'set': bool(key()), 'n': used()['n']}
    new = str(b.get('key', '')).strip()
    if not re.fullmatch(r'[A-Za-z0-9_\-.]{16,120}', new): return 400, {'err': 'Δεν μοιάζει με κλειδί. Αντέγραψέ το ολόκληρο, χωρίς κενά.'}
    _, er = ask('account', new)
    if er:
        print('oddsp key', er[:200], flush=True)
        if re.search(r'HTTP 40[13]', er): return 400, {'err': 'Η υπηρεσία δεν δέχτηκε το κλειδί. Έλεγξε ότι το αντέγραψες ολόκληρο.'}
        return 502, {'err': 'Η υπηρεσία δεν απάντησε τώρα. Δοκίμασε ξανά σε λίγο.'}
    fd = os.open(KEY + '.tmp', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f: f.write(new)
    os.replace(KEY + '.tmp', KEY); threading.Thread(target=probe, daemon=True).start()
    return 200, {'set': True}

def _n(s): return re.sub(r'\b(fc|sc|cf|ac|afc|cd|ud|sv|kv|rc|us|as)\b', ' ', re.sub(r'[^a-z0-9 ]', ' ', str(s or '').lower())).split()
def sim(a, b):
    a, b = _n(a), _n(b)
    if not a or not b: return 0
    if set(a) <= set(b) or set(b) <= set(a): return 1
    return SequenceMatcher(None, ' '.join(a), ' '.join(b)).ratio()
def rows(x): return x if isinstance(x, list) else next((v for v in (x or {}).values() if isinstance(v, list)), []) if isinstance(x, dict) else []

def probe():
    if not key() or not LOCK.acquire(blocking=False): return
    try:
        R = load(RAW, {}) or {}
        if R.get('v') == VER: return
        k = key(); left = lambda: TESTMAX - R.get('calls', 0); err = R.setdefault('err', [])
        def get(name, path, **q):
            if name in R: return R[name]
            if left() <= 0: return None
            R['calls'] = R.get('calls', 0) + 1; j, er = ask(path, k, **q)
            if er: err.append([name, er[:250]])
            else: R[name] = j
            save(RAW, R, True); time.sleep(2.5); return j
        now = datetime.now(ATH); D = [(now.date() + timedelta(days=i)).isoformat() for i in (0, 1)]
        fx = rows(get('fixtures', 'fixtures', sportId=10, **{'from': now.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'to': (now + timedelta(days=2)).astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}))
        O = (load(f'{WWW}/data/opap.json', {}) or {}).get('days') or {}; M, T, miss = {}, {}, []
        for d in D:
            for m in (O.get(d) or {}).get('matches') or []:
                if datetime.fromisoformat(f"{d}T{m['t']}:00").replace(tzinfo=ATH) <= now: continue
                best = None
                for f in fx:
                    try: t = datetime.fromisoformat(str(f.get('startTime')).replace('Z', '+00:00')).astimezone(ATH).strftime('%Y-%m-%dT%H:%M')
                    except ValueError: continue
                    if t != f"{d}T{m['t']}": continue
                    a, b = sim(f.get('participant1Name'), m['he']), sim(f.get('participant2Name'), m['ae'])
                    if a + b >= 1.2 and min(a, b) >= .45 and (not best or a + b > best[0]): best = (a + b, f)
                if best: M[m['id']] = best[1]['fixtureId']; x = best[1]['tournamentId']; T[x] = T.get(x, 0) + 1
                else: miss.append([d, m['t'], m['l'], m['he'], m['ae']])
        ids = [str(x) for x, _ in sorted(T.items(), key=lambda z: -z[1])]; od = []
        for i in range(0, len(ids), 5): od += rows(get('odds' + str(i), 'odds-by-tournaments', tournamentIds=','.join(ids[i:i + 5]), bookmaker=BM, verbosity=3))
        res = []
        for f in od:
            b = (f.get('bookmakerOdds') or {}).get(BM) or {}
            mk = {mi: {oi: [p.get('price'), p.get('active'), p.get('bookmakerOutcomeId'), p.get('changedAt')] for oi, o in (x.get('outcomes') or {}).items() for p in list((o.get('players') or {}).values())[:1]} for mi, x in (b.get('markets') or {}).items() if len(x.get('outcomes') or {}) == 3 or mi in ('101', '104')}
            res.append([f.get('fixtureId'), f.get('startTime'), f.get('tournamentId'), b.get('bookmakerFixtureId'), b.get('bookmakerIsActive'), dict(list(mk.items())[:6])])
        cut = lambda x, n=2: {a: cut(v, n) for a, v in list(x.items())[:30]} if isinstance(x, dict) else [cut(v, n) for v in x[:n]] if isinstance(x, list) else x
        save(OUT, {'at': now.strftime('%Y-%m-%dT%H:%M'), 'calls': R.get('calls'), 'month': used()['n'], 'err': err, 'fixtures': len(fx), 'fxs': cut(fx[:2]), 'match': M, 'T': T, 'miss': miss, 'n': len(od), 'sample': cut(od[:1]), 'rows': res})
        if fx: R['v'] = VER
        save(RAW, R, True); print('oddsp δοκιμή', len(fx), len(od), R.get('calls'), flush=True)
    except Exception as e: save(OUT, {'err': f'{type(e).__name__} {str(e)[:200]}'.replace(key() or '§', '***')})
    finally: LOCK.release()
