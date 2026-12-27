"""ΔΟΚΙΜΗ (27/12, με έγκριση): 1-Χ-2 του Πάμε Στοίχημα από την υπηρεσία OddsPapi, για να μη χρειάζεται ο υπολογιστής.
Το κλειδί το βάζει ο διαχειριστής από τη σελίδα «Κωδικοί πρόσβασης», μένει μόνο στο KEY (0600) και δεν επιστρέφεται ούτε γράφεται πουθενά.
Δωρεάν 250 κλήσεις τον μήνα. Η δοκιμή κάνει έως 9 κλήσεις και γράφει μόνο data/oddsp_probe.json· η εφαρμογή δεν το διαβάζει."""
import gzip, json, os, re, threading, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
from zoneinfo import ZoneInfo
WWW, LIB = '/var/www/smartbet', '/var/lib/smartbet'; KEY = f'{LIB}/oddsp.key'; CNT = f'{LIB}/oddsp_state.json'; RAW = f'{LIB}/oddsp_raw.json'
OUT = f'{WWW}/data/oddsp_probe.json'; CAP = 245; VER = 2; ATH = ZoneInfo('Europe/Athens'); LOCK = threading.Lock(); BM = 'pamestoixima.gr'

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
    """2η δοκιμή (27/12, με έγκριση): αριθμοί Flashscore από το πρόγραμμα που έχει ήδη κατέβει + 2 κλήσεις για το πόσο φρέσκες είναι οι άλλες εταιρείες"""
    if not key() or not LOCK.acquire(blocking=False): return
    try:
        R = load(RAW, {}) or {}
        if R.get('v') == VER or 'fixtures' not in R: return
        k = key(); err = []; fx = {f['fixtureId']: f for f in rows(R['fixtures'])}; M = (load(OUT, {}) or {}).get('match') or R.get('match') or {}; R['match'] = M; B = {}
        for oid in ('13256205', '13744694'):
            f = M.get(oid)
            if not f: err.append([oid, 'χωρίς αγώνα']); continue
            if 'one' + oid not in R:
                j, er = ask('odds', k, fixtureId=f, verbosity=3)
                if er: err.append([oid, er[:250]]); continue
                R['one' + oid] = j; save(RAW, R, True); time.sleep(3)
            for b, v in ((R['one' + oid] or {}).get('bookmakerOdds') or {}).items():
                P = [[(list((o.get('players') or {}).values()) or [{}])[0].get(z) for z in ('price', 'active', 'changedAt')] for _, o in sorted(((v.get('markets') or {}).get('101') or {}).get('outcomes', {}).items())]
                T = [p.get('changedAt') or '' for x in (v.get('markets') or {}).values() for o in (x.get('outcomes') or {}).values() for p in (o.get('players') or {}).values()]
                B.setdefault(oid, {})[b] = [v.get('bookmakerIsActive'), v.get('suspended'), P, max(T or [''])]
        ids = {o: [f, (fx.get(f) or {}).get('externalProviders'), (fx.get(f) or {}).get('participant1Name'), (fx.get(f) or {}).get('participant2Name'), (fx.get(f) or {}).get('updatedAt')] for o, f in M.items()}
        save(OUT, {'at': datetime.now(ATH).strftime('%Y-%m-%dT%H:%M'), 'month': used()['n'], 'err': err, 'match': M, 'ids': ids, 'books': B})
        if not err: R['v'] = VER
        save(RAW, R, True); print('oddsp δοκιμή 2', len(ids), {a: len(b) for a, b in B.items()}, flush=True)
    except Exception as e: print('oddsp', type(e).__name__, str(e)[:200].replace(key() or '§', '***'), flush=True)
    finally: LOCK.release()
