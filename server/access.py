# SmartBet – προσωπικοί κωδικοί πρόσβασης.
# Κάθε άτομο έχει δικό του κωδικό (όνομα + 6 ψηφία). Ο κωδικός μπαίνει μία φορά στο κινητό
# και μένει σε cookie (HttpOnly). Ο διαχειριστής φτιάχνει / κόβει / ξανανοίγει / σβήνει κωδικούς
# και βάζει όριο ερωτήσεων AI την ημέρα για τον καθένα.
# Το αρχείο των κωδικών είναι μόνο στον server (0600), έξω από τα αρχεία που σερβίρονται.
import json, os, re, secrets, threading, time, unicodedata
from datetime import datetime, timedelta, timezone

USERS = '/var/lib/smartbet/users.json'
LOCK = threading.Lock()
FAILS = {}                 # ip -> χρόνοι λάθος προσπαθειών
FAIL_MAX, FAIL_WIN = 8, 900
DEF_LIM = 25               # ερωτήσεις AI την ημέρα για κάθε άτομο (ο διαχειριστής το αλλάζει)
COOKIE = 'sbk'
AGE = 400 * 86400

GR = {'Α': 'A', 'Β': 'V', 'Γ': 'G', 'Δ': 'D', 'Ε': 'E', 'Ζ': 'Z', 'Η': 'I', 'Θ': 'TH', 'Ι': 'I', 'Κ': 'K', 'Λ': 'L', 'Μ': 'M',
      'Ν': 'N', 'Ξ': 'X', 'Ο': 'O', 'Π': 'P', 'Ρ': 'R', 'Σ': 'S', 'Τ': 'T', 'Υ': 'Y', 'Φ': 'F', 'Χ': 'CH', 'Ψ': 'PS', 'Ω': 'O'}

def day():
    return (datetime.now(timezone.utc) + timedelta(hours=2)).strftime('%Y-%m-%d')

def norm(s):
    """Ό,τι κι αν πληκτρολογηθεί (ελληνικά/λατινικά, μικρά/κεφαλαία, τόνοι, κενά) → ίδια μορφή."""
    s = unicodedata.normalize('NFD', str(s or '')).upper()
    s = ''.join(ch for ch in s if not unicodedata.combining(ch))
    s = ''.join(GR.get(ch, ch) for ch in s)
    return re.sub(r'[^A-Z0-9]', '', s)

def load():
    try:
        U = json.load(open(USERS, encoding='utf-8'))
        if isinstance(U, dict) and isinstance(U.get('codes'), dict): return U
    except Exception: pass
    return {'codes': {}}

def save(U):
    os.makedirs(os.path.dirname(USERS), exist_ok=True)
    tmp = USERS + '.tmp'
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f: json.dump(U, f, ensure_ascii=False)
    os.replace(tmp, USERS)

def cookie_val(headers):
    """cookie = ΚΩΔΙΚΟΣ.κλειδί-συσκευής → (κωδικός, κλειδί συσκευής ή '')"""
    for part in (headers.get('Cookie') or '').split(';'):
        k, _, v = part.strip().partition('=')
        if k == COOKIE:
            c, _, d = v.partition('.')
            return norm(c), re.sub(r'[^a-f0-9]', '', d)[:64]
    return '', ''

def cookie_code(headers):
    return cookie_val(headers)[0]

def dev_ok(r, d):
    """Ένας κωδικός = μία συσκευή. Παλιά σύνδεση χωρίς κλειδί συσκευής περνά μόνο αν ο κωδικός δεν έχει δεθεί ποτέ."""
    if r.get('dev'): return bool(d) and secrets.compare_digest(d, r['dev'])
    return not d and not r.get('bound')

def who(headers):
    """(κωδικός, στοιχεία) για ενεργό κωδικό από τη συσκευή του, αλλιώς (None, None)."""
    c, d = cookie_val(headers)
    if not c: return None, None
    r = load()['codes'].get(c)
    return (c, r) if r and r.get('on') and dev_ok(r, d) else (None, None)

def bind_legacy(c):
    """Παλιά σύνδεση (πριν από το δέσιμο): δένεται τώρα σε αυτή τη συσκευή."""
    with LOCK:
        U = load(); r = U['codes'].get(c)
        if not r or r.get('dev') or r.get('bound'): return None
        r['dev'] = secrets.token_hex(16); r['bound'] = True; r['devat'] = int(time.time())
        save(U); return r['dev']

def client_ip(handler):
    xf = (handler.headers.get('X-Forwarded-For') or '').split(',')
    ip = xf[-1].strip() if xf and xf[-1].strip() else handler.client_address[0]
    return ip[:64]

def limited(ip):
    now = time.time()
    L = [t for t in FAILS.get(ip, []) if now - t < FAIL_WIN]
    FAILS[ip] = L
    return len(L) >= FAIL_MAX

def set_cookie(code):
    return f'{COOKIE}={code}; Path=/; Max-Age={AGE}; HttpOnly; Secure; SameSite=Lax'

def clear_cookie():
    return f'{COOKIE}=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Lax'

def pub(c, r):
    return {'name': r.get('name', ''), 'admin': bool(r.get('admin'))}

def login(b, ip):
    """→ (http, απάντηση, κωδικός ή None)"""
    with LOCK:
        if limited(ip): return 429, {'err': 'Πολλές λάθος προσπάθειες. Δοκίμασε ξανά σε λίγα λεπτά.'}, None
        c = norm(b.get('code'))
        U = load(); r = U['codes'].get(c) if c else None
        if not r or not r.get('on'):
            FAILS.setdefault(ip, []).append(time.time())
            try: note_fail(c, U, 'κομμένος' if r else None)
            except Exception as e: print('note_fail', e)
            return 403, {'err': 'Ο κωδικός δεν είναι σωστός ή δεν ισχύει πια.'}, None
        d = re.sub(r'[^a-f0-9]', '', str(b.get('dev') or ''))[:64]
        if (r.get('dev') and not (d and secrets.compare_digest(d, r['dev']))) or (not r.get('dev') and d and d in (r.get('old') or [])):
            FAILS.setdefault(ip, []).append(time.time())
            try: note_fail(c, U, 'άλλη συσκευή')
            except Exception as e: print('note_fail', e)
            r['other'] = int(r.get('other', 0)) + 1; r['otherat'] = int(time.time()); save(U)
            return 403, {'err': 'Αυτός ο κωδικός χρησιμοποιείται ήδη σε άλλη συσκευή.', 'other': 1}, None
        if not r.get('dev'):   # πρώτη είσοδος (ή μετά από «νέα συσκευή»): δένεται εδώ
            r['dev'] = secrets.token_hex(16); r['bound'] = True; r['devat'] = int(time.time())
        r['seen'] = int(time.time()); r['logins'] = int(r.get('logins', 0)) + 1
        save(U)
        return 200, {'ok': True, **pub(c, r), 'dev': r['dev']}, f"{c}.{r['dev']}"

FAILLOG = '/var/lib/smartbet/login_fails.json'

def note_fail(c, U, why):
    """Για διάγνωση χωρίς μυστικά: κρατά μόνο τα γράμματα και πόσα ψηφία γράφτηκαν, ποτέ τα ψηφία."""
    m = re.fullmatch(r'([A-Z]*)(\d*)(.*)', c or '')
    let, dig, rest = (m.group(1), m.group(2), m.group(3)) if m else ('', '', c or '')
    pref = {re.fullmatch(r'([A-Z]*)\d{6}', k).group(1) for k in U['codes'] if re.fullmatch(r'([A-Z]*)\d{6}', k)}
    if not why:
        why = ('σωστό όνομα, λάθος ψηφία' if len(dig) == 6 and not rest else 'σωστό όνομα, λάθος μορφή') if let in pref else 'άγνωστο όνομα'
    try: L = json.load(open(FAILLOG, encoding='utf-8'))
    except Exception: L = []
    L = (L + [{'t': int(time.time()), 'letters': let[:20], 'digits': len(dig), 'extra': len(rest), 'why': why, 'codes': len(U['codes'])}])[-15:]
    tmp = FAILLOG + '.tmp'; fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f: json.dump(L, f, ensure_ascii=False)
    os.replace(tmp, FAILLOG)

def ai_allowed(c):
    """Μπορεί να κάνει ακόμη μία ερώτηση AI σήμερα;"""
    r = load()['codes'].get(c) or {}
    if r.get('admin'): return True, None
    lim = int(r.get('lim', DEF_LIM))
    if lim <= 0: return True, None
    u = r.get('use') or {}
    n = u.get('n', 0) if u.get('d') == day() else 0
    if n >= lim: return False, f'Έφτασες το όριο των {lim} ερωτήσεων AI για σήμερα.'
    return True, None

def ai_count(c):
    with LOCK:
        U = load(); r = U['codes'].get(c)
        if not r: return
        u = r.get('use') or {}
        if u.get('d') != day(): u = {'d': day(), 'n': 0}
        u['n'] = u.get('n', 0) + 1; r['use'] = u; r['seen'] = int(time.time())
        r['tot'] = int(r.get('tot', 0)) + 1
        save(U)

def new_code(name, taken):
    base = norm(name)[:10] or 'SB'
    while True:
        c = f'{base}{secrets.randbelow(900000) + 100000}'
        if c not in taken: return c

def show(c):
    """Για εμφάνιση: ΓΙΩΡΓΟΣ → GIORGOS-482913"""
    m = re.fullmatch(r'([A-Z]*)(\d{6})', c)
    return f'{m.group(1)}-{m.group(2)}' if m and m.group(1) else c

def admin(b, is_admin, drop_subs):
    """Σελίδα διαχείρισης: list / add / off / on / del / lim / adm."""
    if not is_admin: return 403, {'err': 'Μόνο ο διαχειριστής.'}
    op = str(b.get('op', 'list'))
    with LOCK:
        U = load(); C = U['codes']
        if op == 'add':
            name = str(b.get('name', '')).strip()[:40]
            if not name: return 400, {'err': 'Γράψε όνομα.'}
            c = new_code(name, C)
            C[c] = {'name': name, 'on': True, 'admin': bool(b.get('admin')), 'lim': int(b.get('lim', DEF_LIM) or 0),
                    'created': int(time.time())}
            save(U)
        elif op in ('off', 'on', 'del', 'lim', 'adm', 'free'):
            c = norm(b.get('code'))
            if c not in C: return 404, {'err': 'Δεν υπάρχει αυτός ο κωδικός.'}
            if op == 'off': C[c]['on'] = False
            elif op == 'on': C[c]['on'] = True
            elif op == 'del': del C[c]
            elif op == 'lim': C[c]['lim'] = max(0, min(1000, int(b.get('lim', DEF_LIM) or 0)))
            elif op == 'adm': C[c]['admin'] = bool(b.get('admin'))
            elif op == 'free':
                if C[c].get('dev'): C[c]['old'] = (C[c].get('old') or [])[-9:] + [C[c]['dev']]   # το παλιό κινητό δεν ξαναδένεται μόνο του
                C[c]['dev'] = None; C[c]['bound'] = True; C[c].pop('devat', None)
            save(U)
            if op in ('off', 'del', 'free'):
                try: drop_subs(c)
                except Exception as e: print('drop_subs', e)
        today = day()
        L = [{'code': c, 'show': show(c), 'name': r.get('name', ''), 'on': bool(r.get('on')), 'admin': bool(r.get('admin')),
              'lim': int(r.get('lim', DEF_LIM)), 'today': (r.get('use') or {}).get('n', 0) if (r.get('use') or {}).get('d') == today else 0,
              'tot': int(r.get('tot', 0)), 'seen': r.get('seen'), 'created': r.get('created'),
              'dev': bool(r.get('dev')), 'devat': r.get('devat'), 'other': int(r.get('other', 0)), 'otherat': r.get('otherat')}
             for c, r in sorted(C.items(), key=lambda x: x[1].get('created', 0))]
        return 200, {'ok': True, 'codes': L, 'def': DEF_LIM}
