"""OddsPapi: κλειδί διαχειριστή (27/12). Η υπηρεσία δίνει τους αριθμούς Flashscore και ΟΠΑΠ κάθε αγώνα, για το ταίριασμα. Μένει μόνο στο KEY (0600), δεν επιστρέφεται ποτέ.
Δωρεάν 250 κλήσεις τον μήνα."""
import gzip, json, os, re, urllib.error, urllib.parse, urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo
LIB = '/var/lib/smartbet'; KEY = f'{LIB}/oddsp.key'; CNT = f'{LIB}/oddsp_state.json'; CAP = 245; ATH = ZoneInfo('Europe/Athens')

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
    os.replace(KEY + '.tmp', KEY)
    return 200, {'set': True}
