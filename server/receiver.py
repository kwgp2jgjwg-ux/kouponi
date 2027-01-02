#!/usr/bin/env python3
"""SmartBet – δέκτης κουπονιού Agones. Τα στοιχεία τα στέλνει ο Chrome του χρήστη (από την ίδια τη σελίδα agones.gr).
Δέχεται μόνο με σωστό κλειδί (ελέγχεται το sha256 του) και μόνο κουπόνι που περνά τους ελέγχους. Γράφει /var/www/smartbet/data/agones.json."""
import hashlib, json, os, re, sys, threading, time, unicodedata
import access
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer

OUT = '/var/www/smartbet/data/agones.json'
SHA = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'deploy', 'agones_token.sha256')).read().strip()

def ath_now():
    u = datetime.now(timezone.utc)
    def last_sun(y, m):
        d = datetime(y, m + 1, 1, 1, tzinfo=timezone.utc) - timedelta(days=1)
        return d - timedelta(days=(d.weekday() + 1) % 7)
    return u + timedelta(hours=3 if last_sun(u.year, 3) <= u < last_sun(u.year, 10) else 2)

def check_day(D, doc):
    if not re.fullmatch(r'\d{4}-\d\d-\d\d', D): return None, 'ημερομηνία'
    ms = doc.get('matches') or []
    seen, out = set(), []
    for m in ms:
        try:
            c = int(m['c']); t = str(m['t']); h = str(m['h'])[:80]; a = str(m['a'])[:80]; l = str(m.get('l') or '')[:80]
        except Exception: return None, 'γραμμή χωρίς στοιχεία'
        if not (1 <= c <= 9999) or c in seen or not re.fullmatch(r'\d\d:\d\d', t) or not h or not a: return None, f'λάθος γραμμή {c}'
        seen.add(c)
        o = [float(x) for x in (m.get('o') or [])]
        if o and (len(o) != 3 or min(o) <= 1.0 or not (1.02 < sum(1 / x for x in o) < 1.20)): o = []
        u = str(m.get('u') or '')
        out.append({'c': c, 't': t, 'l': l, 'h': h, 'a': a, 'o': o, 'u': u if u.startswith('https://agones.gr/') or u.startswith('https://www.agones.gr/') else ''})
    return sorted(out, key=lambda x: x['c']), None

STATS = '/var/www/smartbet/data/agstats.json'

def _rows(v, n=60):
    out = []
    for r in (v or [])[:n]:
        name, tid, pct, games, cnt = str(r[0])[:80], int(r[1] or 0), float(r[2]), int(r[3]), int(r[4])
        if not name or not (0 <= pct <= 100) or games < 0 or not (0 <= cnt <= games): raise ValueError('γραμμή ' + name)
        out.append([name, tid, pct, games, cnt])
    return out

def save_stats(st):
    """Στατιστικά Agones: 1-Χ-2 και Over/Under ανά ομάδα και πρωτάθλημα, Top Facts. Μόνο αριθμοί και κείμενο, με όρια."""
    doc = {'updated': ath_now().strftime('%Y-%m-%dT%H:%M:%S+02:00'), 'x12': {}, 'ou': {}, 'lg': {}, 'facts': {}}
    for sec in ('x12', 'ou', 'lg'):
        for k, v in (st.get(sec) or {}).items():
            if re.fullmatch(r'[a-z0-9_X12]{1,20}', k): doc[sec][k] = _rows(v)
    for k, v in (st.get('facts') or {}).items():
        if not re.fullmatch(r'\d{4}-\d\d-\d\d_[1-4]', k): continue
        rows = []
        for f in (v or [])[:120]:
            u = str(f[3] or '')
            rows.append([str(f[0])[:5], int(f[1] or 0), str(f[2])[:80], u if u.startswith('https://agones.gr/') else '', str(f[4])[:300], int(f[5] or 0), str(f[6])[:12]])
        doc['facts'][k] = rows
    if len(doc['x12']) < 9 or len(doc['ou']) < 10: raise ValueError('λίγα στατιστικά')
    json.dump(doc, open(STATS + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(STATS + '.tmp', STATS)
    return {'x12': len(doc['x12']), 'ou': len(doc['ou']), 'lg': len(doc['lg']), 'facts': {k: len(v) for k, v in doc['facts'].items()}}

OPAP = '/var/www/smartbet/data/opap.json'

def _dc(v):
    """διπλή [1Χ, 12, Χ2]· το 12 μπορεί να λείπει"""
    v = list(v or [])
    if len(v) == 3 and not v[1]: z = _odds([v[0], v[2]], 2); return [z[0], None, z[1]] if z else []
    return _odds(v, 3)
def _odds(v, n):
    try: v = [round(float(x), 2) for x in (v or [])]
    except Exception: return []
    return v if len(v) == n and all(1.0 < x < 1000 for x in v) else []

IN_LOCK = threading.Lock()
def heal_opap():
    """Χαλασμένο opap.json: κρατιέται κάθε αγώνας που διαβάζεται ολόκληρος, στη μέρα του. Επιστρέφει {μέρα: αγώνες} ή None αν το αρχείο είναι εντάξει."""
    try: raw = open(OPAP, encoding='utf-8', errors='replace').read()
    except Exception: return None
    try: json.loads(raw); return None
    except Exception: pass
    H = [(m.start(), m.group(1), m.group(2)) for m in re.finditer(r'"date":"(\d{4}-\d\d-\d\d)","updated":"([^"]+)"', raw)]; J = json.JSONDecoder(); days = {}
    for i, (p, d, up) in enumerate(H):
        part = raw[p:H[i + 1][0] if i + 1 < len(H) else len(raw)]; ms, seen = [], set()
        for x in re.finditer(r'\{"id":"', part):
            try: e = J.raw_decode(part[x.start():])[0]
            except Exception: continue
            if e.get('id') and e['id'] not in seen and re.fullmatch(r'\d\d:\d\d', str(e.get('t', ''))) and e.get('h') and e.get('a'): seen.add(e['id']); ms.append(e)
        if len(ms) > len((days.get(d) or {}).get('matches') or []): days[d] = {'date': d, 'updated': up, 'source': 'ΟΠΑΠ (Pamestoixima)', 'matches': ms}
    if not days: return None
    doc = {'updated': max(v['updated'] for v in days.values()), 'days': days}
    json.dump(doc, open(OPAP + '.heal', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(OPAP + '.heal', OPAP)
    return {d: len(v['matches']) for d, v in days.items()}

def save_opap(days):
    """Επίσημα δεδομένα ΟΠΑΠ (Pamestoixima) ανά μέρα: κωδικός (ή εκτός κουπονιού), ώρα, ομάδες, όλες οι βασικές αγορές."""
    try: prev = json.load(open(OPAP, encoding='utf-8')).get('days') or {}
    except Exception: prev = {}
    now = ath_now(); res = {}
    for D, doc in (days or {}).items():
        if not re.fullmatch(r'\d{4}-\d\d-\d\d', D): continue
        out, seen = [], set(); PV = {str(z.get('id')): z for z in (prev.get(D) or {}).get('matches') or []}
        for e in (doc.get('matches') or [])[:400]:
            eid = str(e.get('id', ''))[:20]
            if not eid.isdigit() or eid in seen: continue
            t = str(e.get('t', ''))
            if not re.fullmatch(r'\d\d:\d\d', t) or not e.get('h') or not e.get('a'): continue
            seen.add(eid)
            c = int(e.get('c') or 0); pv = PV.get(eid) or {}; k = int(e.get('k') or 0) or (c if 0 < c < 10000 and not e.get('x') else 0) or int(pv.get('k') or 0)
            if pv.get('x') and 0 < c < 10000 and not e.get('x'): c, e = 0, {**e, 'x': 1}   # μπήκε «εκτός» και πήρε κωδικό: ο αριθμός του μένει, ο κωδικός πάει στο k (27/12)
            o = _odds(e.get('o'), 3)
            if o and not (1.0 < sum(1 / x for x in o) < 1.25): o = []
            mk = e.get('mk') or {}
            mk = {'dc': _dc(mk.get('dc')), 'gg': _odds(mk.get('gg'), 2), 'ou': _odds(mk.get('ou'), 2), 'ou15': _odds(mk.get('ou15'), 2),
                  'ou35': _odds(mk.get('ou35'), 2), 'g': _odds(mk.get('g'), 4), 'ht': _odds(mk.get('ht'), 9)}
            out.append({'id': eid, 'c': c if 0 < c < 10000 and not e.get('x') else 0, 'x': 1 if e.get('x') or not (0 < c < 10000) else 0,
                        't': t, 'st': str(e.get('st', ''))[:12], 'l': str(e.get('l', ''))[:80], 'h': str(e['h'])[:80], 'a': str(e['a'])[:80],
                        'he': str(e.get('he', ''))[:80], 'ae': str(e.get('ae', ''))[:80], 'o': o, 'mk': {q: v for q, v in mk.items() if v}, **({'k': k} if 0 < k < 10000 else {})})
        old = (prev.get(D) or {}).get('matches') or []
        if old and len(out) < 0.6 * len(old): res[D] = f'λίγοι αγώνες ({len(out)}/{len(old)})'; continue
        prev[D] = {'date': D, 'updated': now.strftime('%Y-%m-%dT%H:%M:%S+02:00'), 'source': 'ΟΠΑΠ (Pamestoixima)', 'matches': out}
        res[D] = {'κουπόνι': sum(1 for x in out if not x['x']), 'εκτός': sum(1 for x in out if x['x'])}
    keep = (now.date() - timedelta(days=1)).isoformat()
    doc = {'updated': now.strftime('%Y-%m-%dT%H:%M:%S+02:00'), 'days': {k: v for k, v in prev.items() if k >= keep}}
    json.dump(doc, open(OPAP + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(OPAP + '.tmp', OPAP)
    return res

EXTRA = '/var/www/smartbet/data/agextra.json'

def save_extra(x):
    """Agones: τζίροι ανά κωδικό (1/Χ/2/Over/Under), προτάσεις των top tipsters, βαθμολογίες (συνολική/εντός/εκτός)."""
    try: prev = json.load(open(EXTRA, encoding='utf-8'))
    except Exception: prev = {}
    D_ok = lambda d: bool(re.fullmatch(r'\d{4}-\d\d-\d\d', d))
    tz = dict(prev.get('tz') or {}); tips = dict(prev.get('tips') or {}); st = dict(prev.get('st') or {})
    for D, o in (x.get('tz') or {}).items():
        if not D_ok(D): continue
        tz[D] = {str(int(c)): [[int(a), float(b)] for a, b in v[:5]] for c, v in list(o.items())[:400] if str(c).isdigit() and len(v) == 5}
    for D, o in (x.get('tips') or {}).items():
        if not D_ok(D): continue
        tips[D] = {str(int(c)): [[str(u)[:40], float(sc), str(pk)[:20], float(od)] for u, sc, pk, od in v[:30]] for c, v in list(o.items())[:400] if str(c).isdigit()}
    for L, o in list((x.get('st') or {}).items())[:200]:
        rows = {}
        for k in ('total', 'home', 'away'):
            rows[k] = [[int(r[0]), str(r[1])[:60]] + [int(v) for v in r[2:9]] for r in (o.get(k) or [])[:40] if len(r) == 9]
        if len(rows['total']) >= 4: st[str(L)[:80]] = rows
    now = ath_now(); keep = (now.date() - timedelta(days=1)).isoformat()
    doc = {'updated': now.strftime('%Y-%m-%dT%H:%M:%S+02:00'), 'tz': {k: v for k, v in tz.items() if k >= keep}, 'tips': {k: v for k, v in tips.items() if k >= keep}, 'st': st}
    json.dump(doc, open(EXTRA + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(EXTRA + '.tmp', EXTRA)
    return {'tz': {k: len(v) for k, v in doc['tz'].items()}, 'tips': {k: len(v) for k, v in doc['tips'].items()}, 'st': len(st)}

AGM = '/var/www/smartbet/data/agmatch.json'

def save_agm(x, merge=False):
    """Agones: σελίδα κάθε αγώνα (κουπόνι + εκτός κουπονιού): βαθμολογία, τελευταίοι αγώνες των δύο ομάδων, προϊστορία."""
    import cplmerge
    try: prev = json.load(open(AGM, encoding='utf-8'))
    except Exception: prev = {}
    days = dict(prev.get('days') or {})
    S = lambda v, n=80: str(v or '')[:n]
    rowok = lambda r: isinstance(r, list) and len(r) == 5 and re.fullmatch(r'\d{1,2}/\d{1,2}/\d{4}', S(r[0]))
    for D, o in (x or {}).items():
        if not re.fullmatch(r'\d{4}-\d\d-\d\d', D): continue
        out = dict(days.get(D) or {}) if merge else {}
        for k, g in list((o or {}).items())[:200]:
            if re.fullmatch(r'\d{1,4}', k): key = k
            elif re.fullmatch(r'o\d{1,15}', k): key = str(cplmerge.pseudo(k[1:]))
            else: continue
            st = {}
            for sk in ('total', 'home', 'away'):
                st[sk] = [[int(r[0]), S(r[1], 60)] + [int(v) for v in r[2:9]] for r in (g.get('st') or {}).get(sk) or [] if isinstance(r, list) and len(r) == 9][:40]
            tb = {t: [[S(c, 100) for c in r] for r in (g.get(t) or [])[:30] if rowok(r)] for t in ('hl', 'al', 'h2')}
            if not tb['hl'] or not tb['al']: continue
            out[key] = {'u': S(g.get('u'), 200), 'lg': S(g.get('lg'), 100), 'h': S(g.get('h'), 60), 'a': S(g.get('a'), 60), 'st': st, **tb}
        days[D] = out
    keep = (ath_now().date() - timedelta(days=1)).isoformat()
    doc = {'updated': ath_now().strftime('%Y-%m-%dT%H:%M:%S+02:00'), 'days': {k: v for k, v in days.items() if k >= keep}}
    json.dump(doc, open(AGM + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(AGM + '.tmp', AGM)
    return {k: len(v) for k, v in doc['days'].items()}

SUBS = '/var/lib/smartbet/subs.json'
PUSH_HOSTS = ('fcm.googleapis.com', 'updates.push.services.mozilla.com', 'web.push.apple.com', '.notify.windows.com', 'push.services.mozilla.com')

def push_test(b):
    """Δοκιμαστική ειδοποίηση σε αυτή τη συσκευή, σε 30 δευτερόλεπτα (για να κλείσει ο χρήστης την οθόνη)."""
    ep = str(((b.get('sub') or {}).get('endpoint')) or '')
    sid = hashlib.sha256(ep.encode()).hexdigest()[:16]
    try: S = json.load(open(SUBS, encoding='utf-8'))
    except Exception: S = {}
    sub = S.get(sid)
    if not sub: return 404, {'err': 'Η συσκευή δεν είναι γραμμένη για ειδοποιήσεις. Πάτα «Απενεργοποίηση» και ξανά «Ενεργοποίηση».'}
    json.dump({'sid': sid, 'at': time.time()}, open('/var/lib/smartbet/push_test_req.json', 'w'))
    return 200, {'ok': True}

def save_sub(b):
    """Συνδρομή ειδοποιήσεων ενός κινητού: ποια σημεία των δελτίων του και ποιες ομάδες παρακολουθεί, και τι θέλει να ειδοποιείται."""
    from urllib.parse import urlparse
    sub = b.get('sub') or {}; ep = str(sub.get('endpoint', ''))
    u = urlparse(ep)
    if u.scheme != 'https' or not any(u.hostname == h or (h.startswith('.') and (u.hostname or '').endswith(h)) for h in PUSH_HOSTS): raise ValueError('άκυρη συνδρομή')
    keys = sub.get('keys') or {}
    if not keys.get('p256dh') or not keys.get('auth'): raise ValueError('άκυρη συνδρομή')
    sid = hashlib.sha256(ep.encode()).hexdigest()[:16]
    try: S = json.load(open(SUBS, encoding='utf-8'))
    except Exception: S = {}
    if b.get('off'):
        S.pop(sid, None)
    else:
        watch = []
        for w in (b.get('watch') or [])[:200]:
            if re.fullmatch(r'\d{4}-\d\d-\d\d', str(w.get('d', ''))) and str(w.get('c', '')).isdigit():
                watch.append({'d': w['d'], 'c': int(w['c']), 'k': str(w.get('k', ''))[:20], 'slip': str(w.get('slip', ''))[:40], **({'mn': int(w['mn'])} if str(w.get('mn', '')).isdigit() else {})})
        pr = {k: bool((b.get('prefs') or {}).get(k, True)) for k in ('goals', 'slips', 'favs', 'comeback', 'sys', 'morning', 'odds')}
        follow = []   # 🔔 αγώνες που παρακολουθεί ο χρήστης, με τις ειδοποιήσεις που διάλεξε
        for f in (b.get('follow') or [])[:100]:
            if re.fullmatch(r'\d{4}-\d\d-\d\d', str(f.get('d', ''))) and str(f.get('c', '')).isdigit():
                ev = [e for e in ('goal', 'start', 'ht', 'fin', 'turn') if e in (f.get('ev') or [])]
                if ev: follow.append({'d': f['d'], 'c': int(f['c']), 'ev': ev})
        pins = [{'d': str(x)[:10], 'c': int(str(x)[11:])} for x in (b.get('pins') or [])[:100] if re.fullmatch(r'\d{4}-\d\d-\d\d\|\d+', str(x))]   # 📌 My Live
        S[sid] = {'id': sid, 'sub': {'endpoint': ep, 'keys': {'p256dh': str(keys['p256dh'])[:200], 'auth': str(keys['auth'])[:100]}}, 'pins': pins,
                  'prefs': pr, 'favs': [str(x)[:60] for x in (b.get('favs') or [])[:400]], 'watch': watch, 'follow': follow, 'at': int(time.time()), 'u': str(b.get('_u') or '')}
    os.makedirs(os.path.dirname(SUBS), exist_ok=True)
    json.dump(S, open(SUBS + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False); os.replace(SUBS + '.tmp', SUBS)
    return {'id': sid, 'watch': len((S.get(sid) or {}).get('watch') or []), 'follow': len((S.get(sid) or {}).get('follow') or [])}

AIKEY = '/var/lib/smartbet/anthropic.key'

def drop_subs(code):
    """Κομμένος/σβησμένος κωδικός: σταματούν και οι ειδοποιήσεις των κινητών του."""
    try: S = json.load(open(SUBS, encoding='utf-8'))
    except Exception: return
    S2 = {k: v for k, v in S.items() if v.get('u') != code}
    if len(S2) != len(S):
        json.dump(S2, open(SUBS + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False); os.replace(SUBS + '.tmp', SUBS)

def aikey():
    try: return open(AIKEY, encoding='utf-8').read().strip()
    except Exception: return ''

def save_aikey(b):
    """Το κλειδί μένει μόνο σε αυτό το αρχείο (0600). Μπαίνει μία φορά· για αλλαγή χρειάζεται το προηγούμενο κλειδί.
    Δεν επιστρέφεται ποτέ πίσω, μόνο τα 4 τελευταία του ψηφία."""
    if b.get('status'):
        k = aikey(); return 200, {'set': bool(k), 'last4': k[-4:] if k else ''}
    new = str(b.get('key', '')).strip()
    if not re.fullmatch(r'sk-ant-[A-Za-z0-9_\-]{20,200}', new): return 400, {'err': 'Δεν μοιάζει με κλειδί της Anthropic (ξεκινά με sk-ant-).'}
    cur = aikey()
    if cur and str(b.get('old', '')).strip() != cur: return 403, {'err': 'Υπάρχει ήδη κλειδί. Για αλλαγή βάλε και το παλιό.'}
    import urllib.request, urllib.error
    req = urllib.request.Request('https://api.anthropic.com/v1/messages/count_tokens', method='POST',
        data=json.dumps({'model': 'claude-haiku-5-5', 'messages': [{'role': 'user', 'content': 'ok'}]}).encode(),
        headers={'x-api-key': new, 'anthropic-version': '2023-06-01', 'content-type': 'application/json'})
    try:
        urllib.request.urlopen(req, timeout=20).read()
    except urllib.error.HTTPError as e:
        if e.code in (401, 403): return 400, {'err': 'Η Anthropic δεν δέχτηκε το κλειδί. Έλεγξε ότι το αντέγραψες ολόκληρο.'}
    except Exception:
        pass  # δεν φτάσαμε την Anthropic τώρα: το κλειδί αποθηκεύεται και ελέγχεται στην πρώτη φωτογραφία
    os.makedirs(os.path.dirname(AIKEY), exist_ok=True)
    fd = os.open(AIKEY + '.tmp', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f: f.write(new)
    os.replace(AIKEY + '.tmp', AIKEY)
    return 200, {'set': True, 'last4': new[-4:]}

SCAN_PROMPT = """Αυτή είναι φωτογραφία ή στιγμιότυπο οθόνης από δελτίο στοιχήματος ποδοσφαίρου (οποιασδήποτε εταιρείας: ΟΠΑΠ/Pamestoixima, Stoiximan, Novibet, bet365 κ.λπ.).
Διάβασε προσεκτικά ΜΟΝΟ ό,τι γράφει το δελτίο και απάντησε ΜΟΝΟ με JSON σε μία γραμμή, χωρίς άλλο κείμενο, σε αυτή τη μορφή:
{"ok": true, "company": "εταιρεία ή null", "stake": ποσό σε € ή null, "total_odds": συνολική απόδοση ή null, "potential": πιθανό κέρδος ή null,
 "system": "αν είναι σύστημα: κάθε σύστημα που παίζεται, ως σωστά/επιλογές, με + ανάμεσα, π.χ. 3/5 ή 4/5+5/5, αλλιώς null", "columns": σύνολο στηλών ή null, "mult": πολλαπλασιαστής ανά στήλη ή null,
 "sel": [{"home": "γηπεδούχος όπως γράφεται", "away": "φιλοξενούμενη όπως γράφεται", "home_gr": "γηπεδούχος στα ελληνικά όπως θα τη έγραφε το κουπόνι του ΟΠΑΠ", "away_gr": "φιλοξενούμενη στα ελληνικά",
          "code": "κωδικός αγώνα ΟΠΑΠ αν φαίνεται, αλλιώς null", "date": "YYYY-MM-DD αν φαίνεται, αλλιώς null", "time": "HH:MM αν φαίνεται, αλλιώς null",
          "pick": "η επιλογή όπως γράφεται", "k": "κανονικό σημείο", "odds": απόδοση ή null}]}
Για το "k" χρησιμοποίησε ακριβώς ένα από: "1","Χ","2","1Χ","Χ2","12","Over 1.5","Under 1.5","Over 2.5","Under 2.5","Over 3.5","Under 3.5","GG","NG","Γκολ 0-1","Γκολ 2-3","Γκολ 4-6","Γκολ 7+".
Το Χ είναι το ελληνικό κεφαλαίο Χ. «Goal/Goal», «Γκολ-Γκολ», «Both teams to score: Yes» = "GG"· «No Goal»/«Όχι» = "NG"· «Άσσος»/«Home» = "1"· «Ισοπαλία»/«Draw» = "Χ"· «Διπλό»/«Away» = "2"· «Διπλή ευκαιρία 1Χ» = "1Χ".
Αν η επιλογή δεν είναι κανένα από αυτά (π.χ. σκόρερ, κόρνερ, ημίχρονο, χάντικαπ), βάλε "k": "άλλο".
Δελτίο ΟΠΑΠ με «Πολλαπλά Συστήματα» και πίνακα «ΣΥΣΤΗΜΑ / ΣΤΗΛΕΣ / ΠΟΛ/ΗΣ ΣΤΗΛΩΝ / ΣΥΝ. ΣΤΗΛΩΝ»: κάθε γραμμή του πίνακα είναι ένα σύστημα. Με 6 αγώνες και γραμμές 3, 4, 5, 6 γράψε "system": "3/6+4/6+5/6+6/6", "columns" το «ΣΥΝΟΛΟ ΣΤΗΛΩΝ» (42) και "mult" τον πολλαπλασιαστή στήλης επί τον πολλαπλασιαστή δελτίου (1), ή null αν οι γραμμές έχουν διαφορετικό πολλαπλασιαστή. Ο αριθμός στηλών δεν είναι ποσό σε €.
Τα μέρη που δεν διαβάζονται καθαρά άφησέ τα null, μην τα μαντεύεις. Αν η εικόνα δεν είναι δελτίο στοιχήματος, απάντησε {"ok": false, "why": "σύντομη εξήγηση στα ελληνικά"}."""

def sys_norm(t, n, cols):
    """Σύστημα δελτίου πάντα στη μορφή «3/6+4/6+5/6+6/6» (02/01). Δέχεται και «3-4-5-6»· αν λείπει, το βρίσκει από τις στήλες μόνο όταν βγαίνει ένα συνεχόμενο σύστημα ως το n."""
    import math
    t = str(t or ''); K = {int(a) for a, b in re.findall(r'(\d+)\s*/\s*(\d+)', t) if int(b) == n}
    if not K and '/' not in t: K = {int(a) for a in re.findall(r'\d+', t)}
    if not K or min(K) < 1 or max(K) > n: K = set()
    if not K and not t and cols and n > 2:
        K = next((set(range(k, n + 1)) for k in range(1, n) if sum(math.comb(n, j) for j in range(k, n + 1)) == cols), set())
    return '+'.join(f'{k}/{n}' for k in sorted(K)) or t[:60] or None

def scan_slip(b):
    key = aikey()
    if not key: return 400, {'err': 'Δεν έχει μπει ακόμη το κλειδί της Anthropic (Δελτία → Ανάγνωση δελτίων από φωτογραφία).'}
    img = str(b.get('img', '')); mt = str(b.get('mt', 'image/jpeg'))
    if mt not in ('image/jpeg', 'image/png', 'image/webp', 'image/gif') or len(img) < 1000: return 400, {'err': 'Δεν ήρθε εικόνα.'}
    # όριο ασφαλείας: έως 80 φωτογραφίες τη μέρα
    cp = '/var/lib/smartbet/scan_count.json'; today = ath_now().date().isoformat()
    try: cnt = json.load(open(cp, encoding='utf-8'))
    except Exception: cnt = {}
    if cnt.get('d') != today: cnt = {'d': today, 'n': 0}
    if cnt['n'] >= 80: return 429, {'err': 'Έφτασε το όριο των 80 φωτογραφιών για σήμερα.'}
    if cost_today() >= DAY_LIMIT: return 429, {'err': LIMIT_ERR}
    cnt['n'] += 1; json.dump(cnt, open(cp, 'w', encoding='utf-8'))
    import urllib.request, urllib.error
    payload = {'model': 'claude-sonnet-5-5', 'max_tokens': 12000,   # 02/01: με 2000 κοβόταν η απάντηση σε δελτία με περίπου 8 αγώνες και πάνω
              
               'messages': [{'role': 'user', 'content': [{'type': 'image', 'source': {'type': 'base64', 'media_type': mt, 'data': img}},
                                                         {'type': 'text', 'text': SCAN_PROMPT + f"\nΣημερινή ημερομηνία: {today}."}]}]}
    req = urllib.request.Request('https://api.anthropic.com/v1/messages', method='POST', data=json.dumps(payload).encode(),
                                 headers={'x-api-key': key, 'anthropic-version': '2023-06-01', 'content-type': 'application/json'})
    try:
        r = json.loads(urllib.request.urlopen(req, timeout=170).read().decode())
        try:
            c = usd_of(r.get('usage')); cost_add(c); u = r.get('usage') or {}
            open('/var/lib/smartbet/ai_usage.log', 'a').write(json.dumps({'at': ath_now().strftime('%Y-%m-%dT%H:%M'), 'tool': 'deltio', 'in': u.get('input_tokens'), 'out': u.get('output_tokens'), 'search': 0, 'usd': round(c, 4)}) + '\n')
        except Exception: pass
    except urllib.error.HTTPError as e:
        try: msg = json.loads(e.read().decode()).get('error', {}).get('message', '')
        except Exception: msg = ''
        if e.code in (401, 403): return 502, {'err': 'Η Anthropic δεν δέχεται το κλειδί. Βάλε νέο κλειδί.'}
        if 'credit' in msg.lower(): return 502, {'err': 'Τελείωσαν οι μονάδες στον λογαριασμό της Anthropic.'}
        return 502, {'err': f'Η Anthropic απάντησε με σφάλμα ({e.code}). Δοκίμασε ξανά.'}
    except Exception:
        return 502, {'err': 'Δεν απάντησε η Anthropic. Δοκίμασε ξανά σε λίγο.'}
    txt = ''.join(c.get('text', '') for c in r.get('content') or [] if c.get('type') == 'text')
    m = re.search(r'\{.*\}', txt, re.S)
    try: out = json.loads(m.group(0)) if m else None
    except Exception: out = None
    if not out: return 502, {'err': 'Δεν μπόρεσα να διαβάσω το δελτίο. Δοκίμασε πιο καθαρή φωτογραφία.'}
    if not out.get('ok'): return 200, {'ok': False, 'why': str(out.get('why') or 'Η εικόνα δεν μοιάζει με δελτίο.')[:200]}
    sel = []
    for x in (out.get('sel') or [])[:40]:
        g = lambda k: (str(x.get(k)).strip()[:80] if x.get(k) not in (None, '') else None)
        try: od = float(str(x.get('odds')).replace(',', '.')) if x.get('odds') not in (None, '') else None
        except Exception: od = None
        sel.append({'home': g('home'), 'away': g('away'), 'home_gr': g('home_gr'), 'away_gr': g('away_gr'), 'code': g('code'),
                    'date': g('date'), 'time': g('time'), 'pick': g('pick'), 'k': g('k'), 'odds': od})
    num = lambda v: (float(str(v).replace(',', '.')) if v not in (None, '') and re.fullmatch(r'[\d.,]+', str(v)) else None)
    return 200, {'ok': True, 'slip': {'company': (str(out.get('company'))[:40] if out.get('company') else None), 'stake': num(out.get('stake')),
                                      'total_odds': num(out.get('total_odds')), 'potential': num(out.get('potential')),
                                      'system': sys_norm(out.get('system'), len(sel), int(num(out.get('columns')) or 0)), 'mult': num(out.get('mult')), 'sel': sel}}

AI_OUT = '/var/www/smartbet/data/ai.json'
AI_KEYS = ['1', 'Χ', '2', '1Χ', 'Χ2', 'Over 1.5', 'Under 1.5', 'Over 2.5', 'Under 2.5', 'Over 3.5', 'Under 3.5', 'GG', 'NG']
AI_LOCK = threading.Lock()
CRITERIA = """
Κριτήρια: κρίνε ΠΑΝΤΑ με τα ίδια 6 κριτήρια, με αυτή τη σειρά, και βαθμολόγησε το καθένα στο «crit» για το σημείο που διαλέγεις (+1 το στηρίζει, 0 ουδέτερο ή χωρίς στοιχεία, -1 είναι εναντίον):
1. «dyn» Δυναμική: θέση και βαθμοί ανά αγώνα στη βαθμολογία, διαφορά τερμάτων, επίπεδο πρωταθλήματος.
2. «forma» Φόρμα: τελευταίοι 5-10 αγώνες (βάρος στους πιο πρόσφατους), βαθμοί ανά αγώνα, γκολ υπέρ/κατά.
3. «edra» Έδρα: ρεκόρ του γηπεδούχου εντός και του φιλοξενούμενου εκτός.
4. «h2h» Προϊστορία: τα πιο πρόσφατα παιχνίδια μεταξύ τους (λιγότερο βάρος σε παλιά), συνολικά ΚΑΙ ξεχωριστά στην έδρα αυτού του αγώνα (στο γήπεδο του γηπεδούχου).
5. «plaisio» Πλαίσιο: τι διοργάνωση (κύπελλο, φιλικό, ομάδες νέων/Β' με αλλαγές), κίνητρο (τίτλος, υποβιβασμός, τίποτα), ξεκούραση (μέρες από τον προηγούμενο αγώνα, επόμενος σημαντικός αγώνας).
6. «gkol» Γκολ: μέσος όρος γκολ υπέρ/κατά, % Over 2.5 και GG στους πρόσφατους αγώνες και των δύο.
Κανόνες επιλογής:
- Δώσε σημείο μόνο όταν τουλάχιστον 4 κριτήρια είναι +1 και το «plaisio» δεν είναι -1. Αλλιώς «καμία».
- Για σημεία αποτελέσματος (1, Χ, 2, 1Χ, Χ2) κρίνουν κυρίως τα 1-5· για σημεία γκολ (Over/Under, GG/NG) κρίνουν κυρίως τα 2, 3, 4, 5, 6.
- Το «pc» να αντιστοιχεί στη δύναμη των κριτηρίων: όσα περισσότερα +1 και όσο πιο καθαρά, τόσο υψηλότερο· μην ξεπερνάς το 85 χωρίς πολύ ισχυρούς λόγους.
- Τα «Υπολογισμένοι δείκτες» και η «Προϊστορία σε αριθμούς» είναι μετρημένα από τα σκορ: εμπιστέψου τα.
- Στο «why» γράψε ΠΑΝΤΑ μία πρόταση για την προϊστορία με αριθμούς: συνολικά και στην έδρα αυτού του αγώνα (π.χ. «Μεταξύ τους 3 νίκες της Α, 2 ισοπαλίες, 1 νίκη της Β· στην έδρα της Α 2-1-0»), ακόμη κι αν δεν κρίνει το σημείο. Αν δεν έχουν παίξει μεταξύ τους (ή όχι σε αυτή την έδρα), γράψ' το."""
CRIT_KEYS = ['dyn', 'forma', 'edra', 'h2h', 'plaisio', 'gkol']
CRIT_PROP = {'type': 'object', 'description': 'βαθμός κάθε κριτηρίου για το σημείο: 1, 0 ή -1', 'properties': {k: {'type': 'integer', 'minimum': -1, 'maximum': 1} for k in CRIT_KEYS}}
def crit_clean(x):
    try: return {k: max(-1, min(1, int((x or {}).get(k, 0) or 0))) for k in CRIT_KEYS}
    except Exception: return None
# ===== Γνώμη AI, έκδοση 7 (24/12): δικές του 4 γραμμές, ΜΟΝΟ με στοιχεία από το API (apif.py)· δεν βλέπει το SmartBet ούτε αποδόσεις =====
AI7_PROMPT = """Είσαι Έλληνας αναλυτής ποδοσφαίρου. Σου δίνω μετρημένα στοιχεία ενός αγώνα: σεζόν, εντός/εκτός, φόρμα, γκολ, αγώνες χωρίς γκολ και τους μεταξύ τους αγώνες.
Δεν σου δίνω αποδόσεις ούτε γνώμη άλλου: η εκτίμηση είναι δική σου, μόνο από το ποδόσφαιρο.
Κρίνε μόνο από τα στοιχεία που σου δίνω· κάθε συμπέρασμα στηρίζεται σε ένα από αυτά. Μην μαντεύεις και μην αναφέρεις απουσίες, ενδεκάδες ή νέα: δεν τα ξέρεις.
Δώσε για ΚΑΘΕ ένα από τα 4 είδη την πιο πιθανή επιλογή και τη δική σου πιθανότητα (0-100) να βγει:
- «w» Νίκη: 1 ή 2 (η ομάδα που είναι πιο πιθανό να κερδίσει)
- «d» Διπλή ευκαιρία: 1Χ ή Χ2
- «o» Γκολ: Over 2.5 ή Under 2.5
- «g» Γκολ-Γκολ: GG (σκοράρουν και οι δύο) ή NG
Η πιθανότητα να είναι ρεαλιστική: η νίκη σπάνια ξεπερνά το 80%, η διπλή ευκαιρία το 92%.
Στο «why» γράψε 1-2 σύντομες προτάσεις με τα 2-3 πιο σημαντικά ποδοσφαιρικά στοιχεία. Μην αναφέρεις πηγές, αποδόσεις ή ότι είσαι AI.
Οι ομάδες είναι θηλυκού γένους: «η Έβερτον», «της Μπέρνλι», «είναι αήττητη»· εξαίρεση όσες είναι αρσενικές στα ελληνικά («ο Ολυμπιακός», «ο Άρης», «ο ΠΑΟΚ») και όσες λέγονται στον πληθυντικό («οι Ρέιντζερς»).
Δώσε την απάντηση ΠΑΝΤΑ καλώντας το εργαλείο «prognosi4» (χωρίς άλλο κείμενο)."""
def _ln(keys, what): return {'type': 'object', 'required': ['k', 'pc'], 'description': what, 'properties': {
    'k': {'type': 'string', 'enum': keys}, 'pc': {'type': 'integer', 'minimum': 0, 'maximum': 100}}}
AI4_TOOL = {'name': 'prognosi4', 'description': 'Οι 4 γραμμές του αγώνα.',
            'input_schema': {'type': 'object', 'required': ['w', 'd', 'o', 'g', 'why'], 'properties': {
                'w': _ln(['1', '2'], 'Νίκη'), 'd': _ln(['1Χ', 'Χ2'], 'Διπλή ευκαιρία'), 'o': _ln(['Over 2.5', 'Under 2.5'], 'Over/Under 2.5'), 'g': _ln(['GG', 'NG'], 'Γκολ-Γκολ'),
                'why': {'type': 'string', 'description': '1-2 σύντομες προτάσεις στα ελληνικά'}}}}
AI4_NEED = {'w': 60, 'd': 80, 'o': 62, 'g': 66}   # δικά του όρια (στο SmartBet από 28/12: νίκη 66, Under 68)
AI4_ODD = {'w': 1.20, 'd': 1.30, 'o': 1.30, 'g': 1.30}   # ελάχιστη απόδοση για ✅, ίδια με το SmartBet
AI4_ORDER = {'w': 0, 'o': 1, 'g': 1, 'd': 2}
def opap_odd(d, c, k):
    """Απόδοση ΟΠΑΠ μιας επιλογής από το κουπόνι (για τον κανόνα του 1.30)."""
    try: CPL = json.load(open('/var/www/smartbet/data/cpl.json', encoding='utf-8')) or {}
    except Exception: return None
    m = next((x for x in ((CPL.get('coupons') or {}).get(d) or {}).get('matches') or [] if str(x.get('c')) == str(c)), None) or {}
    x = (((CPL.get('markets') or {}).get(d) or {}).get('m') or {}).get(str(c)) or {}; o = m.get('o') or []
    if k in ('1', 'Χ', '2') and len(o) == 3: return o[('1', 'Χ', '2').index(k)]
    for key, a, b in (('dc', '1Χ', 'Χ2'), ('ou', 'Over 2.5', 'Under 2.5'), ('gg', 'GG', 'NG')):
        if k in (a, b) and x.get(key): return x[key][0] if k == a else x[key][-1]
    if k in ('1Χ', 'Χ2') and len(o) == 3 and all(v and v > 1 for v in o):   # χωρίς διπλή ευκαιρία: εκτίμηση από το 1Χ2 (ίδια με το SmartBet)
        u, w = (o[0], o[1]) if k == '1Χ' else (o[1], o[2])
        return round(1 / (1 / u + 1 / w), 2)
    return None
def ai_lines(d, c, j):
    """Οι 4 γραμμές του AI: [επιλογή, %, ✅] με τα δικά του όρια (AI4_NEED) και την ίδια ελάχιστη απόδοση με το SmartBet."""
    L = {}
    for x, keys in (('w', ('1', '2')), ('d', ('1Χ', 'Χ2')), ('o', ('Over 2.5', 'Under 2.5')), ('g', ('GG', 'NG'))):
        v = j.get(x) or {}
        if v.get('k') not in keys: continue
        try: pc = max(0, min(100, int(round(float(v.get('pc') or 0)))))
        except Exception: continue
        o = opap_odd(d, c, v['k'])
        L[x] = [v['k'], pc, 1 if pc >= AI4_NEED[x] and o and o >= AI4_ODD[x] else 0]   # ✅ μόνο με γνωστή απόδοση (νίκη 1.20+, τα άλλα 1.30+)
    return L

def ai_dossier(d, c):
    D = (json.load(open(f'/var/lib/smartbet/dos_{d}.json', encoding='utf-8')) or {}).get(c)
    if not D: return None, None
    D = {**D, '_d': d}
    L = [f"Αγώνας: {D['h']} (γηπεδούχος) – {D['a']} (φιλοξενούμενη), {D['league']}, ώρα {D['t']}."]
    if D.get('cup'):
        ci = cup_text(cupinfo_get(d, c))
        L.append("Αγώνας κυπέλλου. " + (f"Το σύστημα βρήκε για φάση και μορφή: «{ci or D.get('fmt')}». " if ci or D.get('fmt') else "Η φάση και η μορφή δεν έχουν βρεθεί ακόμη. ")
                 + "ΥΠΟΧΡΕΩΤΙΚΑ ψάξε ο ίδιος, ανεξάρτητα, τη φάση και τη μορφή της ΤΡΕΧΟΥΣΑΣ σεζόν (ένας αγώνας/διπλοί/όμιλος/τελικός, τι γίνεται σε ισοπαλία, σκορ 1ου αγώνα αν είναι ρεβάνς). "
                 "Γράψε στο «fmt» τι βρήκες και στο «fmtok» αν συμφωνεί με το παραπάνω. Χρησιμοποίησε στο κριτήριο Πλαίσιο αυτό που επιβεβαιώνεις εσύ.")
    MT = {'final': 'Τύπος αγώνα: τελικός / Σούπερ Καπ, ένας αγώνας για τρόπαιο' + (', σε ουδέτερο γήπεδο: το πλεονέκτημα έδρας δεν μετράει' if D.get('neutral') else '') + '. Οι τελικοί βγαίνουν συνήθως πιο κλειστοί.',
          'leg2': 'Τύπος αγώνα: ρεβάνς διπλών αγώνων' + (f" (1ος αγώνας {D['h']} {D['lead1'][0]}-{D['lead1'][1]} {D['a']}, από τη σκοπιά του σημερινού γηπεδούχου)" if D.get('lead1') else '') + '. Λάβε υπόψη τι χρειάζεται κάθε ομάδα.',
          'leg1': 'Τύπος αγώνα: 1ος αγώνας διπλών αγώνων (οι ομάδες συχνά παίζουν πιο προσεκτικά).',
          'cup': 'Τύπος αγώνα: κύπελλο, ένας αγώνας νοκ άουτ.'}
    if D.get('mt') in MT: L.append(MT[D['mt']] + ' Τα 1/Χ/2 αφορούν την κανονική διάρκεια (90΄)· στα σκορ των παλιών αγώνων γράφεται το σκορ του 90λέπτου.')
    if D.get('basis'): L.append(f"Προσοχή: οι ομάδες παίζουν σε διαφορετικά πρωταθλήματα ({D['basis'][0]} / {D['basis'][1]})."
                                + (f" Μεγαλύτερη κατηγορία: {D['tier']} ({D.get('tgap', 1)} κατηγορία/ες πάνω). Στο κριτήριο Δυναμική μετράει πρώτα η διαφορά κατηγορίας." if D.get('tier') else ''))
    L.append(f"{D['h']} σεζόν: {D['hs']} · εντός: {D['hh']}")
    L.append(f"{D['a']} σεζόν: {D['as']} · εκτός: {D['aa']}")
    L.append(f"Τελευταίοι αγώνες {D['h']}:"); L += ['  ' + x for x in D['hl']]
    L.append(f"Τελευταίοι αγώνες {D['a']}:"); L += ['  ' + x for x in D['al']]
    L.append('Μεταξύ τους (πιο πρόσφατο πρώτο):' + ('' if D['h2h'] else ' κανένας αγώνας')); L += ['  ' + x for x in D['h2h']]
    try: L += h2h_lines(D)
    except Exception as e: print('h2h_lines', e)
    try:   # βαθμολογία (συνολική, εντός για τον γηπεδούχο, εκτός για τον φιλοξενούμενο)
        XS = ((json.load(open('/var/www/smartbet/data/agextra.json', encoding='utf-8')) or {}).get('st') or {}).get(D.get('l') or '')
        if XS and XS.get('total'):
            T = XS['total']; row = lambda rows, nm: next((r for r in rows or [] if r[1] == nm), None)
            def fmt(r, what): return f"{r[0]}η θέση, {r[3]} βαθμοί σε {r[2]} αγώνες, Ν{r[4]}-Ι{r[5]}-Η{r[6]}, γκολ {r[7]}-{r[8]}" + (f" ({what})" if what else '')
            L.append(f"Βαθμολογία ({len(T)} ομάδες, πρώτος με {T[0][3]} β., τελευταίος με {T[-1][3]} β.):")
            for nm, tab, what in ((D['h'], 'home', 'εντός'), (D['a'], 'away', 'εκτός')):
                r = row(T, nm)
                if r: L.append(f"  {nm}: {fmt(r, '')}")
                r2 = row(XS.get(tab), nm)
                if r2: L.append(f"  {nm} μόνο {what}: {fmt(r2, '')}")
    except Exception: pass
    for side, nm in (('home', D['h']), ('away', D['a'])):
        o, q = D['out'].get(side) or [], D['doubt'].get(side) or []
        if o or q: L.append(f"Απουσίες {nm}: " + ' · '.join(x for x in (('δεν παίζουν: ' + ', '.join(o)) if o else '', ('αμφίβολοι: ' + ', '.join(q)) if q else '') if x))
    try: L += derived_lines(D)
    except Exception as e: print('derived', e)
    return D, '\n'.join(L)

H2H_RE = re.compile(r'^(\d\d/\d\d/\d{4}) (.+) – (.+) (\d+)-(\d+) \((.*)\)$')
def h2h_lines(D):
    """Προϊστορία σε αριθμούς: συνολικά και μόνο στην έδρα αυτού του αγώνα (γήπεδο του γηπεδούχου)."""
    R = [m.groups() for m in (H2H_RE.match(x) for x in D.get('h2h') or []) if m]
    if not R: return ['Προϊστορία σε αριθμούς: δεν έχουν παίξει μεταξύ τους (στα διαθέσιμα στοιχεία).']
    h, a = D['h'], D['a']
    def summ(rows):
        w = d_ = l = gs = o25 = gg = 0
        for _, hh, aa, x, y, _c in rows:
            x, y = int(x), int(y); gH, gA = (x, y) if hh == h else (y, x)
            w += gH > gA; d_ += gH == gA; l += gH < gA; gs += x + y; o25 += x + y > 2; gg += x > 0 and y > 0
        n = len(rows)
        return f"{n} αγ.: {w} νίκες {h}, {d_} ισοπαλίες, {l} νίκες {a}, γκολ {gs / n:.1f} ανά αγώνα, Over 2.5 {round(100 * o25 / n)}%, GG {round(100 * gg / n)}%"
    V = [r for r in R if r[1] == h]
    return ['Προϊστορία σε αριθμούς:', f'  Συνολικά: {summ(R)}',
            f'  Στην έδρα αυτού του αγώνα (γήπεδο {h}): ' + (summ(V) if V else 'δεν έχουν παίξει εκεί (στα διαθέσιμα στοιχεία).')]

ROW_RE = re.compile(r'^(\d\d)/(\d\d)/(\d\d) (εντός|εκτός) με (.+) (\d+)-(\d+) \((.*)\)$')
def derived_lines(D):
    """Δείκτες μετρημένοι από τα σκορ των πρόσφατων αγώνων (όχι εκτιμήσεις)."""
    out = ['Υπολογισμένοι δείκτες (από τους πρόσφατους αγώνες, πιο πρόσφατος πρώτος):']
    try: FX = (json.load(open('/var/www/smartbet/data/fx.json', encoding='utf-8')) or {}).get('teams') or {}
    except Exception: FX = {}
    def nrm(x): return re.sub(r'[^a-z0-9α-ω]+', ' ', ''.join(c for c in unicodedata.normalize('NFD', str(x or '')) if not unicodedata.combining(c)).lower().replace('ς', 'σ')).strip()
    day = datetime.strptime(D['_d'], '%Y-%m-%d') if D.get('_d') else None
    for nm, rows in ((D['h'], D.get('hl') or []), (D['a'], D.get('al') or [])):
        R = [m.groups() for m in (ROW_RE.match(x) for x in rows) if m][:10]
        if not R: continue
        gf = [int(r[5]) for r in R]; ga = [int(r[6]) for r in R]; n = len(R)
        pts = sum(3 if a > b else 1 if a == b else 0 for a, b in zip(gf, ga))
        f5 = ''.join('Ν' if a > b else 'Ι' if a == b else 'Η' for a, b in list(zip(gf, ga))[:5])
        txt = (f"  {nm} ({n} αγ.): φόρμα 5 {f5}, {pts / n:.2f} β./αγ., γκολ {sum(gf) / n:.1f}-{sum(ga) / n:.1f}, Over 2.5 {round(100 * sum(a + b > 2 for a, b in zip(gf, ga)) / n)}%, "
               f"GG {round(100 * sum(a > 0 and b > 0 for a, b in zip(gf, ga)) / n)}%, χωρίς παθητικό {sum(b == 0 for b in ga)}, χωρίς γκολ {sum(a == 0 for a in gf)}")
        if day:
            last = datetime.strptime(f'{R[0][0]}/{R[0][1]}/20{R[0][2]}', '%d/%m/%Y')
            if last < day: txt += f", ξεκούραση {(day - last).days} μέρες"
            nx = [m for m in (FX.get(nrm(nm)) or {}).get('fx') or [] if m.get('d') and m['d'] > D['_d']]
            if nx: txt += f", επόμενος αγώνας {nx[0]['d'][8:10]}/{nx[0]['d'][5:7]} ({nx[0].get('c', '')})"
        if re.search(r'(^| )(u\d\d|υ\d\d|β|b|ii|νεων)( |$)', nrm(nm)): txt += ', ομάδα νέων/Β\''
        out.append(txt)
    return out if len(out) > 1 else []

AIV = 7   # έκδοση γνώμης AI: 7 = μόνο με στοιχεία από το API, με μία κρίση, χωρίς internet, αυτόματα για όλους τους αγώνες σήμερα και αύριο (24/12)
AI_NEED = {'1': 60, 'Χ': 60, '2': 60, '1Χ': 80, 'Χ2': 80, 'GG': 66, 'NG': 66}   # όρια του AI (νίκη 60%, γκολ 62%, διπλή ευκαιρία 80%)
def ai_need(k): return AI_NEED.get(k, 62)
def ai_gate(k, pc):
    """Σημείο κάτω από το όριο δεν προτείνεται: μένει ως «κλίση» (για να φαίνεται τι έκρινε το AI)."""
    if k and pc is not None and pc < ai_need(k): return None, {'k': k, 'pc': pc, 'need': ai_need(k)}
    return k, None

def ai_src(d, c):
    """Αγώνας κουπονιού και τα στοιχεία του για το AI (μόνο από το API)."""
    import apif
    try: M = ((json.load(open('/var/www/smartbet/data/cpl.json', encoding='utf-8')) or {}).get('coupons') or {}).get(d) or {}
    except Exception: return None, None
    m = next((x for x in M.get('matches') or [] if str(x['c']) == str(c)), None)
    if not m: return None, None
    st, txt = apif.source(d, m)
    return ({'h': m['h'], 'a': m['a'], 't': m['t'], 'league': m['l']}, txt) if st == 'ok' else (None, None)

def ai_save(d, c, e, xc=None):
    with AI_LOCK:
        try: ALL = json.load(open(AI_OUT, encoding='utf-8')) or {}
        except Exception: ALL = {}
        G = ALL.setdefault(d, {})
        if xc: G.pop(str(xc), None)
        G[str(c)] = e; keep = (ath_now().date() - timedelta(days=60)).isoformat()
        ALL = {k: v for k, v in ALL.items() if k >= keep}
        json.dump(ALL, open(AI_OUT + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(AI_OUT + '.tmp', AI_OUT)

AI_RESERVE = 0.70   # $ που μένουν για ό,τι ζητάει ο χρήστης (δελτία, φωτογραφίες)
def ai_auto():
    """Γνώμη AI για κάθε αγώνα σήμερα και αύριο, μόνη της: μία κρίση, μόνο από τα στοιχεία του API, χωρίς internet.
    Σειρά: σήμερα, μετά αύριο· πρώτα όσοι έχουν ✅ του SmartBet, μετά όσοι έχουν κωδικό."""
    import apif, artho
    J = lambda p: (json.load(open(p, encoding='utf-8')) or {}) if os.path.exists(p) else {}
    CP = J('/var/www/smartbet/data/cpl.json').get('coupons') or {}; now = ath_now().replace(tzinfo=None); T = []
    left = lambda d, t: (datetime.strptime(f'{d} {t}', '%Y-%m-%d %H:%M') - now).total_seconds() / 60
    with AI_LOCK:   # γνώμες παλιάς έκδοσης για αγώνες που δεν άρχισαν: σβήνονται
        ALL = J(AI_OUT); n = 0
        for d in [x for x in ALL if x >= now.date().isoformat()]:
            for c, e in list(ALL[d].items()):
                if (e or {}).get('v', 0) < AIV and left(d, (e or {}).get('t') or '23:59') > 0: del ALL[d][c]; n += 1; continue
                if e and e.get('why') and not e.get('na'):   # σωστό άρθρο στις ομάδες, και σε όσα γράφτηκαν ήδη
                    w = artho.fix(e['why'], e.get('h'), e.get('a'))
                    if w != e['why']: e['why'] = w; n += 1
        if n: json.dump(ALL, open(AI_OUT + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(AI_OUT + '.tmp', AI_OUT)
    for i in (0, 1):
        d = (now.date() + timedelta(days=i)).isoformat(); SB = J(f'/var/www/smartbet/data/sb_{d}.json').get('m') or {}; G = ALL.get(d) or {}
        for m in (CP.get(d) or {}).get('matches') or []:
            c, xc = str(m['c']), str(m.get('xc') or ''); mins = left(d, m['t'])
            e = G.get(c)
            if xc in G and not (e or {}).get('L'): e = {**G[xc], 'h': m['h'], 'a': m['a'], 'l': m['l']}; ai_save(d, c, e, xc)   # πήρε κωδικό: ίδια γνώμη, και αν άρχισε ήδη (26/12)
            if mins < 3: continue
            st, txt = apif.source(d, m)
            if st is None: continue
            if st == 'na':
                if not e: ai_save(d, c, {'v': AIV, 'na': 1, 'why': txt, 'h': m['h'], 'a': m['a'], 't': m['t'], 'l': m['l'], 'at': now.strftime('%Y-%m-%dT%H:%M')})
                continue
            if e and not e.get('na'): continue
            ok = any(v and len(v) > 3 and v[3] for v in ((SB.get(c) or {}).get('L') or {}).values())
            T.append(((i, not ok, bool(m.get('xo')), m['t']), d, c, m, txt))
    for _, d, c, m, txt in sorted(T, key=lambda x: x[0]):
        now = ath_now().replace(tzinfo=None); mins = (datetime.strptime(f"{d} {m['t']}", '%Y-%m-%d %H:%M') - now).total_seconds() / 60
        if mins < 3: continue
        if cost_today() >= DAY_LIMIT - AI_RESERVE: break   # τέλος τα χρήματα της ημέρας
        j, err = claude_call(AI7_PROMPT, txt, AI4_TOOL, 1200)
        L = ai_lines(d, c, j) if j else {}
        if err or len(L) < 4: print('ai-auto', d, c, err or 'ελλιπής απάντηση'); continue
        top = sorted((AI4_ORDER[x], -v[1], x) for x, v in L.items() if v[2])
        r = {'L': L, 'k': L[top[0][2]][0] if top else None, 'pc': L[top[0][2]][1] if top else None, 'why': artho.fix(str(j.get('why') or '')[:400], m['h'], m['a']),
             'h': m['h'], 'a': m['a'], 't': m['t'], 'l': m['l'], 'v': AIV, 'at': now.strftime('%Y-%m-%dT%H:%M')}
        ai_save(d, c, r)
    return len(T)

STYLE = '''
Γλώσσα: γράψε σε σωστά, φυσικά ελληνικά, όπως ένας Έλληνας αναλυτής ποδοσφαίρου. Σύντομες, καθαρές προτάσεις. Όχι μεταφράσεις λέξη προς λέξη, όχι αργκό ή εκφράσεις όπως «γκολ-φεστιβάλ».
- Κάθε ισχυρισμός στηρίζεται σε συγκεκριμένο νούμερο από τα στοιχεία (π.χ. «2.1 γκολ ανά αγώνα», «Over 2.5 σε 7 από τους 10»). Όχι γενικόλογα («βάζει πολλά γκολ»).
- Σε αγώνα κυπέλλου ανέφερε στο σκεπτικό τη φάση και τη μορφή (ένας αγώνας/ρεβάνς, τι γίνεται σε ισοπαλία) αν τις ξέρεις.'''

COST = '/var/lib/smartbet/ai_cost.json'
DAY_LIMIT = 5.0   # $ την ημέρα για όλο το AI (Sonnet 5.5: $2/εκατ. εισόδου, $10/εκατ. εξόδου, $10/1000 αναζητήσεις)
COST_LOCK = threading.Lock()
def usd_of(u):
    u = u or {}
    return (u.get('input_tokens') or 0) * 2e-6 + (u.get('cache_creation_input_tokens') or 0) * 2.5e-6 + (u.get('cache_read_input_tokens') or 0) * 2e-7 \
        + (u.get('output_tokens') or 0) * 1e-5 + ((u.get('server_tool_use') or {}).get('web_search_requests') or 0) * 0.01
def cost_get():
    now = ath_now(); d, m = now.date().isoformat(), now.strftime('%Y-%m')
    try: C = json.load(open(COST, encoding='utf-8'))
    except Exception: C = {}
    if C.get('m') != m: C = {'m': m, 'musd': 0.0, 'days': {}}
    C.setdefault('days', {}); C['days'] = {k: v for k, v in C['days'].items() if k[:7] == m}
    return C, d
def cost_add(usd):
    with COST_LOCK:
        C, d = cost_get(); C['days'][d] = round(C['days'].get(d, 0) + usd, 4); C['musd'] = round(C.get('musd', 0) + usd, 4)
        json.dump(C, open(COST + '.tmp', 'w'), separators=(',', ':')); os.replace(COST + '.tmp', COST)
def cost_today():
    C, d = cost_get(); return C['days'].get(d, 0)
LIMIT_ERR = f'Έφτασε το ημερήσιο όριο κόστους του AI (${DAY_LIMIT:.0f}). Ξαναδουλεύει αύριο.'

def claude_call(system, text, tool, max_tokens=1200, search=0):
    """Κλήση στην Anthropic με εργαλείο (απάντηση JSON)· με search>0 ψάχνει στο internet (μόνο για τη φάση κυπέλλου).
    Επιστρέφει (dict ή None, σφάλμα ή None)."""
    import urllib.request, urllib.error
    key = aikey()
    if not key: return None, 'Δεν έχει μπει το κλειδί της Anthropic.'
    if cost_today() >= DAY_LIMIT: return None, LIMIT_ERR
    UT = {'in': 0, 'out': 0, 'search': 0, 'usd': 0.0}
    def call(msgs, use_search):
        tools = [tool] + ([{'type': 'web_search_20250305', 'name': 'web_search', 'max_uses': search}] if use_search else [])
        payload = {'model': 'claude-sonnet-5-5', 'max_tokens': max_tokens, 'system': system + (STYLE + (lessons_text() if tool['name'] != 'kypello' else '') if tool['name'] not in ('mathimata', 'kanonesai') else ''),
                   'messages': msgs, 'tools': tools, 'tool_choice': {'type': 'auto'}}
        req = urllib.request.Request('https://api.anthropic.com/v1/messages', method='POST', data=json.dumps(payload).encode(),
                                     headers={'x-api-key': key, 'anthropic-version': '2023-06-01', 'content-type': 'application/json'})
        rr = json.loads(urllib.request.urlopen(req, timeout=420 if max_tokens > 4000 else 180).read().decode())
        u = rr.get('usage') or {}; c = usd_of(u); cost_add(c)   # κάθε κλήση χρεώνεται (και οι συνέχειες μεγάλης αναζήτησης)
        UT['in'] += (u.get('input_tokens') or 0) + (u.get('cache_read_input_tokens') or 0) + (u.get('cache_creation_input_tokens') or 0)
        UT['out'] += u.get('output_tokens') or 0; UT['search'] += (u.get('server_tool_use') or {}).get('web_search_requests') or 0; UT['usd'] += c
        return rr
    msgs = [{'role': 'user', 'content': text}]; use = search > 0; r = None
    for _ in range(4):
        try: r = call(msgs, use)
        except urllib.error.HTTPError as e:
            try: msg = json.loads(e.read().decode()).get('error', {}).get('message', '')
            except Exception: msg = ''
            if 'credit' in msg.lower(): return None, 'Τελείωσαν οι μονάδες στον λογαριασμό της Anthropic.'
            if use and e.code == 400 and ('web_search' in msg or 'tool' in msg.lower()):   # χωρίς αναζήτηση αν δεν επιτρέπεται στον λογαριασμό
                use = False; msgs = [{'role': 'user', 'content': text}]; continue
            return None, f'Η Anthropic απάντησε με σφάλμα ({e.code}). Δοκίμασε ξανά.'
        except Exception: return None, 'Δεν απάντησε η Anthropic. Δοκίμασε ξανά σε λίγο.'
        if r.get('stop_reason') == 'pause_turn':   # μεγάλη αναζήτηση: συνέχεια από εκεί που σταμάτησε
            msgs = msgs + [{'role': 'assistant', 'content': r.get('content') or []}]; continue
        break
    try:
        open('/var/lib/smartbet/ai_usage.log', 'a').write(json.dumps({'at': ath_now().strftime('%Y-%m-%dT%H:%M'), 'tool': tool['name'], 'in': UT['in'], 'out': UT['out'],
                                                                     'search': UT['search'], 'usd': round(UT['usd'], 4)}) + '\n')
    except Exception: pass
    if (r or {}).get('stop_reason') == 'max_tokens' and tool['name'] in ('mathimata', 'epiloges'): return None, 'Η απάντηση του AI κόπηκε στη μέση. Δοκίμασε ξανά.'   # μισή απάντηση δεν κρατιέται ποτέ (27/12)
    j = next((x.get('input') for x in (r or {}).get('content') or [] if x.get('type') == 'tool_use'), None)
    if not isinstance(j, dict):
        out = ''.join(x.get('text', '') for x in (r or {}).get('content') or [] if x.get('type') == 'text')
        m = re.search(r'\{.*\}', out, re.S)
        try: j = json.loads(m.group(0)) if m else None
        except Exception: j = None
    return (j, None) if isinstance(j, dict) else (None, 'Η απάντηση δεν διαβάστηκε. Δοκίμασε ξανά.')

def ai_budget(up=False):
    """Κοινό ημερήσιο όριο ερωτήσεων AI (60)· οι αυτόματες ενημερώσεις σε νέα έκδοση έχουν δικό τους όριο (150)."""
    cp = '/var/lib/smartbet/ai_count.json'; today = ath_now().date().isoformat()
    try: cnt = json.load(open(cp, encoding='utf-8'))
    except Exception: cnt = {}
    if cnt.get('d') != today: cnt = {'d': today, 'n': 0}
    k, lim = ('up', 150) if up else ('n', 60)
    if cnt.get(k, 0) >= lim: return False
    cnt[k] = cnt.get(k, 0) + 1; json.dump(cnt, open(cp, 'w', encoding='utf-8')); return True

CHECK_PROMPT = """Είσαι αναλυτής ποδοσφαίρου. Ο χρήστης παίζει «σκάλα»: βάζει όλο του το ποσό σε ένα δελτίο χαμηλής απόδοσης (περίπου 1.25) με σχεδόν σίγουρες επιλογές, και αν χαθεί έστω μία επιλογή τα χάνει όλα.
Σου δίνω τις επιλογές του δελτίου και τα στοιχεία κάθε αγώνα (φόρμα με σκορ, ρεκόρ σεζόν, εντός/εκτός, γκολ, μεταξύ τους αγώνες).
Για ΚΑΘΕ επιλογή κρίνε πόσο ασφαλής είναι, με τη δική σου πιθανότητα (0-100) να βγει, και πες αν θα την κρατούσες. Κρίνε μόνο από τα στοιχεία που σου δίνω· μην αναφέρεις απουσίες ή νέα. Επισήμανε κινδύνους (π.χ. κακή φόρμα, ματς χωρίς κίνητρο, ντέρμπι).
Στο τέλος δώσε συνολική γνώμη για το δελτίο. Γράψε στα ελληνικά, σύντομα. Μην αναφέρεις πηγές ή ότι είσαι AI.
Απάντησε καλώντας το εργαλείο «elegxos» (χωρίς άλλο κείμενο).""" + CRITERIA
CHECK_TOOL = {'name': 'elegxos', 'description': 'Κρίση για κάθε επιλογή και για όλο το δελτίο.',
              'input_schema': {'type': 'object', 'required': ['legs', 'overall'], 'properties': {
                  'legs': {'type': 'array', 'items': {'type': 'object', 'required': ['c', 'keep', 'pc', 'why'], 'properties': {
                      'c': {'type': 'integer', 'description': 'ο κωδικός του αγώνα'},
                      'keep': {'type': 'boolean', 'description': 'θα την κρατούσες στη σκάλα;'},
                      'pc': {'type': 'integer', 'minimum': 0, 'maximum': 100},
                      'why': {'type': 'string', 'description': '1-2 σύντομες προτάσεις'}, 'crit': CRIT_PROP}}},
                  'overall': {'type': 'string', 'description': '1-2 προτάσεις για όλο το δελτίο'}}}}

def ai_check(b):
    legs = []
    for x in (b.get('legs') or [])[:5]:
        d, c, k = str(x.get('d', '')), str(x.get('c', '')), str(x.get('k', ''))
        if re.fullmatch(r'\d{4}-\d\d-\d\d', d) and c.isdigit() and k in AI_KEYS: legs.append((d, c, k))
    if not legs: return 400, {'err': 'Δεν υπάρχουν επιλογές στο δελτίο.'}
    ck = '/var/lib/smartbet/aicheck.json'; key = f'v{AIV};' + ';'.join(sorted('|'.join(l) for l in legs))
    try: CA = json.load(open(ck, encoding='utf-8'))
    except Exception: CA = {}
    if key in CA: return 200, {'ok': True, 'check': CA[key]}
    parts, none = [], []
    for d, c, k in legs:
        try: D, txt = ai_src(d, c)
        except Exception: D, txt = None, None
        if not D: none.append(c); continue   # το API δεν έχει (ακόμη) στοιχεία: το λέει, δεν μαντεύει
        pr = prior_ai(d, c)
        parts.append(f"=== Επιλογή: κωδικός {c}, σημείο «{k}» ({D['h']} – {D['a']}) ===\n{txt}" + (f"\nΗ γνώμη που έχεις ήδη δώσει γι' αυτόν τον αγώνα: «{pr['k']}» {pr['pc']}% ({pr['why']})" + ". Μείνε συνεπής με αυτήν." if pr and pr.get('k') else ''))
    if not parts: return 400, {'err': 'Το AI δεν έχει ακόμη στοιχεία για αυτούς τους αγώνες (βγαίνουν μία μέρα πριν).'}
    if not ai_budget(): return 429, {'err': 'Έφτασε το όριο των 60 ερωτήσεων AI για σήμερα.'}
    with AI_LOCK: pass
    j, err = claude_call(CHECK_PROMPT, '\n\n'.join(parts), CHECK_TOOL, 2500)
    if err: return 502, {'err': err}
    out = {'legs': [], 'overall': str(j.get('overall') or '')[:500], 'at': ath_now().strftime('%Y-%m-%dT%H:%M')}
    for x in j.get('legs') or []:
        try: out['legs'].append({'c': int(x.get('c')), 'keep': bool(x.get('keep')), 'pc': max(0, min(100, int(x.get('pc') or 0))), 'why': str(x.get('why') or '')[:300], 'crit': crit_clean(x.get('crit'))})
        except Exception: pass
    out['legs'] += [{'c': int(c), 'na': 1} for c in none]
    if none: return 200, {'ok': True, 'check': out}   # δεν κρατιέται: όταν έρθουν τα στοιχεία, ξαναβγαίνει ολόκληρο
    CA[key] = out
    CA = dict(list(CA.items())[-300:])
    json.dump(CA, open(ck + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False); os.replace(ck + '.tmp', ck)
    return 200, {'ok': True, 'check': out}

FAV_OUT = '/var/www/smartbet/data/aifav.json'
FAV_PROMPT = """Είσαι αναλυτής ποδοσφαίρου και βοηθάς έναν παίκτη να διαλέξει τι θα παίξει από τους αγώνες των ομάδων που ακολουθεί.
Σου δίνω τα στοιχεία κάθε αγώνα (φόρμα με σκορ, ρεκόρ σεζόν Ν-Ι-Η, εντός/εκτός, γκολ, μεταξύ τους αγώνες). Δεν σου δίνω αποδόσεις: κρίνε μόνο από αυτά τα στοιχεία, χωρίς αναφορά σε απουσίες ή νέα.
Χώρισε τους αγώνες:
- «play»: οι πιο καθαροί, το πολύ 5. Για τον καθένα ΕΝΑ σημείο από: 1, Χ, 2, 1Χ, Χ2, Over 1.5, Under 1.5, Over 2.5, Under 2.5, Over 3.5, Under 3.5, GG, NG. Όταν μια ομάδα είναι καθαρό φαβορί διάλεξε τη νίκη της, όχι διπλή ευκαιρία. Βάλε μόνο ό,τι πιστεύεις πραγματικά (pc 60+). Μη διαλέγεις κάτι σχεδόν σίγουρο και άχρηστο (π.χ. Over 1.5 σε ομάδες με πολλά γκολ) όταν ένα πιο συγκεκριμένο σημείο είναι πιθανό.
- «trap»: αγώνες που φαίνονται εύκολοι (συνήθως φαβορί) αλλά έχουν κίνδυνο: κακή φόρμα, δύσκολη έδρα, κούραση, προϊστορία που δεν ταιριάζει. Πες σύντομα γιατί.
- Οι υπόλοιποι δεν χρειάζεται να αναφερθούν.
- «slip»: 2 ή 3 από τους «play» με τη μεγαλύτερη σιγουριά για ένα μικρό δελτίο, με μία πρόταση σχολίου. Το σχόλιο αναφέρει ΜΟΝΟ τα σημεία που έβαλες στο «play» γι' αυτούς τους αγώνες, ακριβώς όπως τα έγραψες.
Τα κείμενα στα ελληνικά, σύντομα (1-2 προτάσεις), χωρίς πηγές, αποδόσεις ή αναφορά ότι είσαι AI. Χρησιμοποίησε τους κωδικούς των αγώνων.
Δώσε την απάντηση ΠΑΝΤΑ καλώντας το εργαλείο «epiloges» (χωρίς άλλο κείμενο).""" + CRITERIA
FAV_TOOL = {'name': 'epiloges', 'description': 'Τι παίζεται από τους αγώνες.',
            'input_schema': {'type': 'object', 'required': ['play', 'trap', 'slip'], 'properties': {
                'play': {'type': 'array', 'items': {'type': 'object', 'required': ['c', 'k', 'pc', 'why'], 'properties': {
                    'c': {'type': 'integer'}, 'k': {'type': 'string', 'enum': AI_KEYS}, 'pc': {'type': 'integer', 'minimum': 0, 'maximum': 100}, 'why': {'type': 'string'}, 'crit': CRIT_PROP}}},
                'trap': {'type': 'array', 'items': {'type': 'object', 'required': ['c', 'why'], 'properties': {'c': {'type': 'integer'}, 'why': {'type': 'string'}}}},
                'slip': {'type': 'object', 'required': ['cs', 'note'], 'properties': {'cs': {'type': 'array', 'items': {'type': 'integer'}}, 'note': {'type': 'string'}}}}}}

def prior_ai(d, c):
    """Η γνώμη που έχει ήδη δώσει το AI για τον αγώνα (μία ερώτηση ανά αγώνα ή από τις «ομάδες μου»)."""
    try: e = ((json.load(open(AI_OUT, encoding='utf-8')) or {}).get(d) or {}).get(str(c))
    except Exception: e = None
    if not e or e.get('v', 0) < AIV or e.get('na'):
        try: e = next((x for x in ((json.load(open(FAV_OUT, encoding='utf-8')) or {}).get(d) or {}).get('play') or [] if str(x['c']) == str(c)), None)
        except Exception: e = None
    return e if e and e.get('v', 0) >= AIV else None   # παλιότερη έκδοση γνώμης δεν δεσμεύει τη νέα

def ai_fav(b):
    """Το AI διαλέγει τι παίζεται από τους αγώνες των ομάδων που ακολουθεί ο χρήστης (μία ερώτηση για όλους)."""
    d = str(b.get('d', ''))
    if not re.fullmatch(r'\d{4}-\d\d-\d\d', d): return 400, {'err': 'άκυρη ημέρα'}
    cs = sorted({str(x) for x in (b.get('cs') or []) if str(x).isdigit()}, key=int)[:14]
    with AI_LOCK:
        try: ALL = json.load(open(FAV_OUT, encoding='utf-8'))
        except Exception: ALL = {}
        old = ALL.get(d)
        now = ath_now()
        parts, keep = [], []
        for c in cs:
            try: D, txt = ai_src(d, c)
            except Exception: D, txt = None, None
            if not D: continue
            if now.replace(tzinfo=None) >= datetime.strptime(f"{d} {D['t']}", '%Y-%m-%d %H:%M'): continue
            keep.append((c, D)); pr = prior_ai(d, c)
            parts.append(f"=== Κωδικός {c}: {D['h']} – {D['a']} ===\n{txt}" + (f"\nΗ γνώμη που έχεις ήδη δώσει γι' αυτόν τον αγώνα: «{pr['k']}» {pr['pc']}% ({pr['why']})" + ". Μείνε συνεπής: αν τον βάλεις στα «play» κράτα το ίδιο σημείο." if pr and pr.get('k') else ''))
        fresh = old and all(x.get('v', 0) >= AIV for x in old.get('play') or []) and set(old.get('cs') or []) >= {c for c, _ in keep} and (now.replace(tzinfo=None) - datetime.strptime(old['at'], '%Y-%m-%dT%H:%M')).total_seconds() < 3 * 3600
        if old and (b.get('peek') or fresh or not keep): return 200, {'ok': True, 'fav': old}
        if b.get('peek'): return 200, {'ok': True, 'fav': None}
        if not keep: return 400, {'err': 'Το AI δεν έχει ακόμη στοιχεία για αγώνες των ομάδων σου αυτής της ημέρας (βγαίνουν μία μέρα πριν).'}
        if not ai_budget(bool(b.get('_up'))): return 429, {'err': 'Έφτασε το όριο των 60 ερωτήσεων AI για σήμερα.'}
        j, err = claude_call(FAV_PROMPT, '\n\n'.join(parts), FAV_TOOL, 12000)
        if err: return 502, {'err': err}
        M = {c: D for c, D in keep}
        def row(x, need_k):
            c = str(x.get('c', ''))
            if c not in M: return None
            e = {'c': int(c), 'h': M[c]['h'], 'a': M[c]['a'], 't': M[c]['t'], 'l': M[c].get('league', ''), 'why': str(x.get('why') or '')[:600]}
            if need_k:
                if x.get('k') not in AI_KEYS: return None
                try: e['pc'] = max(0, min(100, int(x.get('pc') or 0)))
                except Exception: e['pc'] = 0
                e['k'] = x['k']; e['crit'] = crit_clean(x.get('crit')); e['v'] = AIV
                if ai_gate(e['k'], e['pc'])[0] is None: return None   # κάτω από το όριο: δεν μπαίνει στα «Παίξ' το»
            return e
        play = [e for e in (row(x, True) for x in (j.get('play') or [])[:6]) if e]
        play = [e for e in play if not ((lambda pr: pr and not pr.get('k'))(prior_ai(d, e['c'])))]   # η γνώμη του αγώνα είναι «χωρίς πρόταση»: δεν μπαίνει στα «Παίξ' το»
        for e in play:   # ίδια γνώμη με πριν για τον ίδιο αγώνα (δεν αλλάζει γνώμη από ερώτηση σε ερώτηση)
            pr = prior_ai(d, e['c'])
            if pr and pr.get('k'): e.update({'k': pr['k'], 'pc': pr['pc'], 'why': pr['why'] or e['why'], 'crit': pr.get('crit') or e.get('crit')})
        pc_ = {e['c'] for e in play}
        trap = [e for e in (row(x, False) for x in (j.get('trap') or [])[:6]) if e and e['c'] not in pc_]
        sl = j.get('slip') or {}
        scs = [int(c) for c in (sl.get('cs') or []) if str(c).isdigit() and int(c) in pc_][:3]
        out = {'at': now.strftime('%Y-%m-%dT%H:%M'), 'cs': [c for c, _ in keep], 'play': play, 'trap': trap,
               'slip': {'cs': scs, 'note': str(sl.get('note') or '')[:300]}}
        if old:   # κρατάμε τις επιλογές αγώνων που έχουν ήδη αρχίσει (για τον Απολογισμό)
            done = [e for e in old.get('play') or [] if str(e['c']) not in M and e['c'] not in pc_]
            out['play'] = done + out['play']
        ALL[d] = out
        lim = (now.date() - timedelta(days=60)).isoformat()
        ALL = {k: v for k, v in ALL.items() if k >= lim}
        json.dump(ALL, open(FAV_OUT + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(FAV_OUT + '.tmp', FAV_OUT)
        return 200, {'ok': True, 'fav': out}

def save_favs(b):
    dev = str(b.get('dev', ''))
    if not re.fullmatch(r'[a-z0-9]{8,32}', dev): raise ValueError('άκυρη συσκευή')
    p = '/var/lib/smartbet/favs_dev.json'
    try: F = json.load(open(p, encoding='utf-8'))
    except Exception: F = {}
    F[dev] = {'favs': [str(x)[:60] for x in (b.get('favs') or [])[:400] if str(x).strip()], 'at': int(time.time())}
    F = dict(sorted(F.items(), key=lambda kv: -kv[1]['at'])[:50])
    json.dump(F, open(p + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False); os.replace(p + '.tmp', p)
    return len(F[dev]['favs'])

def rebuild():
    try:
        import cplmerge; cplmerge.build()
    except Exception as e:
        print('cpl', e)

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _send(self, code, msg, cookie=None):
        b = json.dumps(msg, ensure_ascii=False).encode()
        self.send_response(code); self.send_header('Content-Type', 'application/json'); self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Cache-Control', 'no-store')
        if cookie: self.send_header('Set-Cookie', cookie)
        self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_POST(self):
        try:
            n = int(self.headers.get('Content-Length') or 0)
            if n <= 0 or n > 3_000_000: return self._send(413, {'err': 'μέγεθος'})
            body = json.loads(self.rfile.read(n).decode('utf-8'))
            # ── προσωπικοί κωδικοί πρόσβασης ──
            if self.path.startswith('/in/login'):
                if n > 2000: return self._send(413, {'err': 'μέγεθος'})
                code, msg, c = access.login(body, access.client_ip(self))
                return self._send(code, msg, access.set_cookie(c) if c else None)
            if self.path.startswith('/in/logout'):
                return self._send(200, {'ok': True}, access.clear_cookie())
            if self.path.startswith('/in/me'):
                c, r = access.who(self.headers)
                if not c: return self._send(401, {'err': 'Χρειάζεται κωδικός.', 'login': 1})
                if not r.get('dev'):
                    d = access.bind_legacy(c)
                    if d: return self._send(200, {'ok': True, **access.pub(c, r), 'dev': d}, access.set_cookie(f'{c}.{d}'))
                return self._send(200, {'ok': True, **access.pub(c, r)})
            if self.path.startswith('/in/users'):   # διαχείριση: με κωδικό διαχειριστή ή με το κλειδί της επέκτασης του υπολογιστή
                c, r = access.who(self.headers)
                tok = str(body.get('token', ''))
                ok = bool(r and r.get('admin')) or (bool(tok) and hashlib.sha256(tok.encode()).hexdigest() == SHA)
                if not ok and tok: time.sleep(1)
                code, msg = access.admin(body, ok, drop_subs)
                if ok and code == 200 and isinstance(msg, dict):
                    try: C, dd = cost_get(); msg['cost'] = {'today': round(C['days'].get(dd, 0), 2), 'month': round(C.get('musd', 0), 2), 'limit': DAY_LIMIT}
                    except Exception: pass
                return self._send(code, msg)
            if self.path.startswith('/in/kapif'):   # κλειδί υπηρεσίας στοιχείων (δοκιμή): μόνο ο διαχειριστής
                if n > 4000: return self._send(413, {'err': 'μέγεθος'})
                c, r = access.who(self.headers); tok = str(body.get('token', ''))
                if not (bool(r and r.get('admin')) or (bool(tok) and hashlib.sha256(tok.encode()).hexdigest() == SHA)):
                    time.sleep(1); return self._send(403, {'err': 'Μόνο ο διαχειριστής.'})
                import apif; code, msg = apif.save_key(body); return self._send(code, msg)
            if self.path.startswith('/in/karb'):   # κλειδί RapidAPI (αποδόσεις Stoiximan, Novibet): μόνο ο διαχειριστής
                if n > 4000: return self._send(413, {'err': 'μέγεθος'})
                c, r = access.who(self.headers); tok = str(body.get('token', ''))
                if not (bool(r and r.get('admin')) or (bool(tok) and hashlib.sha256(tok.encode()).hexdigest() == SHA)):
                    time.sleep(1); return self._send(403, {'err': 'Μόνο ο διαχειριστής.'})
                import arb; code, msg = arb.save_key(body); return self._send(code, msg)
            if self.path.startswith('/in/kodds'):   # κλειδί OddsPapi (1-Χ-2 του Πάμε Στοίχημα): μόνο ο διαχειριστής
                if n > 4000: return self._send(413, {'err': 'μέγεθος'})
                c, r = access.who(self.headers); tok = str(body.get('token', ''))
                if not (bool(r and r.get('admin')) or (bool(tok) and hashlib.sha256(tok.encode()).hexdigest() == SHA)):
                    time.sleep(1); return self._send(403, {'err': 'Μόνο ο διαχειριστής.'})
                import oddsp; code, msg = oddsp.save_key(body); return self._send(code, msg)
            GATED = ('/in/scan', '/in/aicheck', '/in/aifav', '/in/ai', '/in/favs', '/in/sub')
            if self.path.startswith(GATED) and not self.path.startswith('/in/aikey'):
                uc, ur = access.who(self.headers)
                if not uc: return self._send(401, {'err': 'Χρειάζεται κωδικός πρόσβασης.', 'login': 1})
                body['_u'] = uc
                costly = self.path.startswith(('/in/scan', '/in/aicheck', '/in/aifav')) or (self.path.startswith('/in/ai') and not self.path.startswith(('/in/aikey',)) and not body.get('peek'))
                if costly:
                    okk, why = access.ai_allowed(uc)
                    if not okk: return self._send(429, {'err': why})
            if self.path.startswith('/in/aikey'):  # το κλειδί της Anthropic για την ανάγνωση δελτίων από φωτογραφία
                if n > 4000: return self._send(413, {'err': 'μέγεθος'})
                code, msg = save_aikey(body)
                return self._send(code, msg)
            if self.path.startswith('/in/scan'):  # φωτογραφία δελτίου → επιλογές (διαβάζει η Anthropic με το κλειδί του server)
                if n > 3_000_000: return self._send(413, {'err': 'Η φωτογραφία είναι πολύ μεγάλη.'})
                code, msg = scan_slip(body)
                if code == 200: access.ai_count(uc)
                return self._send(code, msg)
            if self.path.startswith('/in/aicheck'):  # το AI κρίνει ένα δελτίο της Σκάλας
                code, msg = ai_check(body)
                if code == 200: access.ai_count(uc)
                return self._send(code, msg)
            if self.path.startswith('/in/aifav'):  # το AI διαλέγει από τους αγώνες των ομάδων μου
                code, msg = ai_fav(body)
                if code == 200: access.ai_count(uc)
                return self._send(code, msg)
            if self.path.startswith('/in/ai'): return self._send(400, {'err': 'Η γνώμη του AI βγαίνει πλέον αυτόματα. Κλείσε και άνοιξε ξανά την εφαρμογή.'})
            if self.path.startswith('/in/favs'):  # οι ομάδες που ακολουθεί ένα κινητό, για να βρίσκει ο server το πρόγραμμά τους
                if n > 40_000: return self._send(413, {'err': 'μέγεθος'})
                return self._send(200, {'ok': save_favs(body)})
            if self.path.startswith('/in/subtest'):
                code, msg = push_test(body); return self._send(code, msg)
            if self.path.startswith('/in/sub'):
                if n > 200_000: return self._send(413, {'err': 'μέγεθος'})
                return self._send(200, {'ok': save_sub(body)})
            if hashlib.sha256(str(body.get('token', '')).encode()).hexdigest() != SHA: return self._send(403, {'err': 'κλειδί'})
            with IN_LOCK:   # μία αποστολή τη φορά: δύο μαζί έγραψαν το ένα πάνω στο άλλο και χάλασε το κουπόνι (27/12, 02:17)
                if body.get('stats'):
                    return self._send(200, {'ok': save_stats(body['stats'])})
                if body.get('agm'):
                    return self._send(200, {'ok': save_agm(body['agm'])})
                if body.get('extra'):
                    return self._send(200, {'ok': save_extra(body['extra'])})
                if body.get('opap'):
                    r = save_opap(body['opap']); rebuild()
                    return self._send(200, {'ok': r})
                try: prev = json.load(open(OUT, encoding='utf-8'))
                except Exception: prev = {'days': {}}
                now = ath_now(); res = {}
                days = dict(prev.get('days') or {})
                for D, doc in (body.get('days') or {}).items():
                    ms, err = check_day(D, doc)
                    if err: res[D] = err; continue
                    old = (days.get(D) or {}).get('matches') or []
                    if old and len(ms) < 0.7 * len(old): res[D] = f'λίγοι αγώνες ({len(ms)}/{len(old)})'; continue
                    have = {m['c'] for m in ms}
                    for m in old:  # όσοι έχουν ξεκινήσει και έφυγαν από τη λίστα μένουν (χρειάζονται για αποτελέσματα)
                        if m['c'] not in have and datetime.fromisoformat(f"{D}T{m['t']}:00") <= now.replace(tzinfo=None):
                            ms.append(m)
                    days[D] = {'date': D, 'updated': now.strftime('%Y-%m-%dT%H:%M:%S+02:00'), 'source': 'agones.gr (Chrome χρήστη)', 'matches': sorted(ms, key=lambda x: x['c'])}
                    res[D] = len(ms)
                keep = (now.date() - timedelta(days=1)).isoformat()
                days = {k: v for k, v in days.items() if k >= keep}
                doc = {'updated': now.strftime('%Y-%m-%dT%H:%M:%S+02:00'), 'days': days}
                json.dump(doc, open(OUT + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(OUT + '.tmp', OUT)
                rebuild()
                self._send(200, {'ok': res})
        except Exception as e:
            self._send(400, {'err': str(e)[:200]})

# ===== Το AI μαθαίνει από τα αποτελέσματά του =====
LESSONS = '/var/www/smartbet/data/ai_lessons.json'
def settle(k, h, a):
    t = h + a; R = '1' if h > a else '2' if h < a else 'Χ'
    M = {'1': R == '1', 'Χ': R == 'Χ', '2': R == '2', '1Χ': R != '2', 'Χ2': R != '1', 'Over 1.5': t > 1, 'Under 1.5': t < 2,
         'Over 2.5': t > 2, 'Under 2.5': t < 3, 'Over 3.5': t > 3, 'Under 3.5': t < 4, 'GG': h > 0 and a > 0, 'NG': not (h > 0 and a > 0)}
    return M.get(k)

def ai_graded():
    """Όλες οι γνώμες του AI που έχουν κριθεί (μία ανά αγώνα), με το αποτέλεσμα."""
    def J(p):
        try: return json.load(open(p, encoding='utf-8')) or {}
        except Exception: return {}
    A, F, RS = J(AI_OUT), J(FAV_OUT), J('/var/www/smartbet/data/ai_res.json')
    out = {}
    for d, G in A.items():
        for c, e in G.items():
            if e.get('k') and e.get('v') == AIV: out[f'{d}|{c}'] = (d, c, e)
    for d, G in F.items():
        for e in G.get('play') or []:
            if e.get('v') == AIV: out.setdefault(f"{d}|{e['c']}", (d, str(e['c']), e))
    rows = []
    for key, (d, c, e) in sorted(out.items()):
        sc = (RS.get(d) or {}).get(c)
        if not sc: continue
        ok = settle(e['k'], sc[0], sc[1])
        if ok is None: continue
        rows.append({'d': d, 'c': c, 'h': e.get('h', ''), 'a': e.get('a', ''), 'l': e.get('l', ''), 'k': e['k'], 'pc': e.get('pc') or 0,
                     'why': (e.get('why') or '')[:160], 'crit': e.get('crit'), 'sc': sc, 'ok': ok})
    return rows

def ai_stats(rows):
    """Μετρήσεις που βγάζουμε εμείς από τα αποτελέσματα (όχι εκτιμήσεις του AI)."""
    grp = {'Νίκη (1/2)': ('1', '2'), 'Διπλή ευκαιρία': ('1Χ', 'Χ2'), 'Ισοπαλία (Χ)': ('Χ',), 'Over': ('Over 1.5', 'Over 2.5', 'Over 3.5'),
           'Under': ('Under 1.5', 'Under 2.5', 'Under 3.5'), 'GG/NG': ('GG', 'NG')}
    st = {'n': len(rows), 'ok': sum(r['ok'] for r in rows), 'markets': [], 'buckets': []}
    for name, ks in grp.items():
        R = [r for r in rows if r['k'] in ks]
        if R: st['markets'].append({'m': name, 'n': len(R), 'ok': sum(r['ok'] for r in R)})
    for lo, hi in ((0, 64), (65, 74), (75, 84), (85, 100)):
        R = [r for r in rows if lo <= r['pc'] <= hi]
        if R: st['buckets'].append({'b': f'{lo}-{hi}%', 'n': len(R), 'said': round(sum(r['pc'] for r in R) / len(R)), 'ok': sum(r['ok'] for r in R)})
    st['crit'] = []
    names = {'dyn': 'Δυναμική', 'forma': 'Φόρμα', 'edra': 'Έδρα', 'h2h': 'Προϊστορία', 'plaisio': 'Πλαίσιο', 'gkol': 'Γκολ'}
    for k in CRIT_KEYS:
        for v, lbl in ((1, 'υπέρ'), (-1, 'κατά')):
            R = [r for r in rows if r.get('crit') and r['crit'].get(k) == v]
            if len(R) >= 4: st['crit'].append({'k': k, 'name': names[k], 'v': lbl, 'n': len(R), 'ok': sum(r['ok'] for r in R)})
    return st

LEARN_PROMPT = """Είσαι αναλυτής ποδοσφαίρου και ελέγχεις τις δικές σου προηγούμενες προβλέψεις, που έχουν πια κριθεί, για να βελτιωθείς.
Σου δίνω μετρήσεις (πόσες βγήκαν ανά είδος σημείου και ανά ποσοστό σιγουριάς) και τη λίστα των προβλέψεων με το σκεπτικό και το αποτέλεσμα.
Γράψε έως 8 σύντομα, συγκεκριμένα «μαθήματα» για τις επόμενες προβλέψεις σου. Κανόνες:
- Κάθε μάθημα να στηρίζεται σε αριθμούς από τα δεδομένα (π.χ. «Over 2.5 σε αγώνες με ομάδες U21: 5/6 σωστά»). Ποτέ σε 1-2 περιπτώσεις μόνο· χρειάζονται τουλάχιστον 4 όμοιες.
- Επισήμανε τι λειτουργεί (να το κρατήσεις) και τι αποτυγχάνει (να το αποφεύγεις ή να βάζεις χαμηλότερο ποσοστό).
- Δες ποια από τα 6 κριτήρια προβλέπουν καλά και ποια σε παραπλανούν, και πες πόσο βάρος να τους δίνεις.
- Για τη βαθμονόμηση: αν τα ποσοστά που δίνεις είναι πιο ψηλά ή πιο χαμηλά από όσα βγαίνουν, γράψ' το με αριθμούς.
- Όχι γενικόλογα («να είμαι προσεκτικός»). Όχι αποδόσεις. Στα ελληνικά, μία πρόταση το καθένα.
Δώσε την απάντηση ΠΑΝΤΑ καλώντας το εργαλείο «mathimata» (χωρίς άλλο κείμενο)."""
LEARN_TOOL = {'name': 'mathimata', 'description': 'Τα μαθήματα από τα αποτελέσματα.',
              'input_schema': {'type': 'object', 'required': ['lessons'], 'properties': {
                  'lessons': {'type': 'array', 'items': {'type': 'string'}, 'maxItems': 8},
                  'calibration': {'type': 'string', 'description': 'μία πρόταση για το αν τα ποσοστά σου είναι σωστά, με αριθμούς'}}}}

def lessons_text():
    try: L = json.load(open(LESSONS, encoding='utf-8'))
    except Exception: return ''
    if not L or L.get('v') != AIV or L.get('n', 0) < 15 or not L.get('lessons'): return ''   # μαθήματα παλιάς έκδοσης δεν ισχύουν
    st = L.get('stats') or {}
    b = '; '.join(f"όταν λες {x['b']} (μέσος όρος {x['said']}%) βγαίνει {round(100 * x['ok'] / x['n'])}% ({x['ok']}/{x['n']})" for x in st.get('buckets') or [] if x['n'] >= 4)
    return ("\n\nΜαθήματα από τα αποτελέσματα των προηγούμενων προβλέψεών σου (" + str(L['n']) + " κριμένες, " + str(L.get('ok')) + " σωστές). Λάβε τα υπόψη στις ΝΕΕΣ προβλέψεις:\n- "
            + '\n- '.join(L['lessons']) + (f"\nΒαθμονόμηση: {b}. Προσάρμοσε ανάλογα το «pc»." if b else ''))

def ai_learn(force=False):
    """Μία φορά την ημέρα, όταν έχουν κριθεί αρκετές νέες προβλέψεις: το AI ξαναδιαβάζει τα αποτελέσματά του και γράφει μαθήματα."""
    rows = ai_graded()
    try: old = json.load(open(LESSONS, encoding='utf-8'))
    except Exception: old = {}
    if old.get('v') != AIV: old = {}
    if len(rows) < 10: return None
    if not force and len(rows) - (old.get('n') or 0) < 5 and old.get('lessons'): return None
    tp, today = '/var/lib/smartbet/ai_learn.json', ath_now().date().isoformat()   # μία φορά την ημέρα· αν αποτύχει, άλλη μία και μετά αύριο
    try: tr = json.load(open(tp, encoding='utf-8'))
    except Exception: tr = {}
    if tr.get('d') != today: tr = {'d': today, 'n': 0, 'ok': 0}
    if not force and (tr['ok'] or tr['n'] >= 2): return None
    st = ai_stats(rows)
    lines = [f"Σύνολο: {st['ok']}/{st['n']} σωστές."] + [f"{x['m']}: {x['ok']}/{x['n']}" for x in st['markets']] + \
            [f"Σιγουριά {x['b']} (μέσος όρος {x['said']}%): βγήκαν {x['ok']}/{x['n']}" for x in st['buckets']] + \
            [f"Όταν το κριτήριο «{x['name']}» ήταν {x['v']}: βγήκαν {x['ok']}/{x['n']}" for x in st['crit']]
    lst = [f"{r['d']} {r['h']} – {r['a']} ({r['l']}): {r['k']} {r['pc']}% → {r['sc'][0]}-{r['sc'][1]} {'ΣΩΣΤΟ' if r['ok'] else 'ΛΑΘΟΣ'} · {r['why']}" + (' · κριτήρια ' + ' '.join(f"{k}{'+' if v > 0 else '-' if v < 0 else '0'}" for k, v in r['crit'].items()) if r.get('crit') else '') for r in rows[-120:]]
    if not ai_budget(): return None
    tr['n'] += 1; json.dump(tr, open(tp, 'w', encoding='utf-8'))
    j, err = claude_call(LEARN_PROMPT, 'Μετρήσεις:\n' + '\n'.join(lines) + '\n\nΠροβλέψεις:\n' + '\n'.join(lst), LEARN_TOOL, 12000)
    if err or not [x for x in (j.get('lessons') or []) if str(x).strip()]: print('learn', err or 'χωρίς μαθήματα'); return None   # κρατιούνται τα προηγούμενα
    tr['ok'] = 1; json.dump(tr, open(tp, 'w', encoding='utf-8'))
    out = {'v': AIV, 'at': ath_now().strftime('%Y-%m-%dT%H:%M'), 'n': st['n'], 'ok': st['ok'], 'stats': st,
           'lessons': [str(x)[:240] for x in (j.get('lessons') or [])[:8] if str(x).strip()], 'calibration': str(j.get('calibration') or '')[:300]}
    json.dump(out, open(LESSONS + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False); os.replace(LESSONS + '.tmp', LESSONS)
    return out

# ===== Φάση και μορφή αγώνων κυπέλλου (με αναζήτηση, ανά διοργάνωση και ημέρα) =====
CUPINFO = '/var/www/smartbet/data/cupinfo.json'
CUP_PROMPT = """Είσαι ερευνητής ποδοσφαίρου. Σου δίνω αγώνες μιας διοργάνωσης κυπέλλου (εθνικό κύπελλο, σούπερ καπ, ευρωπαϊκή ή διεθνής διοργάνωση) σε συγκεκριμένη ημερομηνία.
Ψάξε στο internet τον επίσημο κανονισμό και το πρόγραμμα της ΤΡΕΧΟΥΣΑΣ σεζόν (οι μορφές αλλάζουν από χρονιά σε χρονιά — μη βασίζεσαι σε όσα ίσχυαν παλιότερα) και για ΚΑΘΕ αγώνα βρες:
- τη φάση (π.χ. «3ος γύρος», «16οι», «Προημιτελικός», «Ημιτελικός», «Τελικός», «Όμιλος Β – 3η αγωνιστική», «Φάση πρωταθλήματος – 6η αγωνιστική»)
- τη μορφή: single (ένας αγώνας νοκ άουτ), final (τελικός), two_legs (διπλοί αγώνες) με leg 1 ή 2 και, αν είναι ο 2ος, το σκορ του 1ου, group (όμιλος), league_phase (φάση πρωταθλήματος με κοινή βαθμολογία)
- τι γίνεται σε ισοπαλία: et_pens (παράταση και πέναλτι), pens (κατευθείαν πέναλτι), agg_et_pens (μετράει το σύνολο, μετά παράταση/πέναλτι), agg_pens (σύνολο, μετά κατευθείαν πέναλτι), points (απλώς βαθμός, όμιλος), replay (επαναληπτικός)
- αν ο αγώνας γίνεται σε ουδέτερο γήπεδο (neutral=true, π.χ. τελικός σε εθνικό στάδιο ή Σούπερ Καπ στο εξωτερικό) ή στο γήπεδο του γηπεδούχου (neutral=false)
- σε όμιλο ή φάση πρωταθλήματος: σύντομα πώς προκρίνονται (π.χ. «8 ομάδες, 4 αγώνες, οι 2 πρώτοι στους 16») και, αν βρίσκεται, τι χρειάζεται κάθε ομάδα
Κανόνες: γράψε ΜΟΝΟ ό,τι επιβεβαιώνεις από επίσημη ή έγκυρη πηγή της τρέχουσας σεζόν. Ό,τι δεν επιβεβαιώνεις άφησέ το «unknown» ή κενό και βάλε confirmed=false. Σωστά, φυσικά ελληνικά, χωρίς πηγές στο κείμενο."""
CUP_TOOL = {'name': 'kypello', 'description': 'Φάση και μορφή κάθε αγώνα της διοργάνωσης',
            'input_schema': {'type': 'object', 'properties': {'matches': {'type': 'array', 'items': {'type': 'object', 'properties': {
                'c': {'type': 'string'}, 'phase': {'type': 'string'},
                'fmt': {'type': 'string', 'enum': ['single', 'final', 'two_legs', 'group', 'league_phase', 'unknown']},
                'leg': {'type': 'integer'}, 'leg1': {'type': 'string', 'description': 'σκορ 1ου αγώνα αν είναι ο 2ος, π.χ. «Α 2-1 Β»'},
                'draw': {'type': 'string', 'enum': ['et_pens', 'pens', 'agg_et_pens', 'agg_pens', 'points', 'replay', 'unknown']},
                'groups': {'type': 'string', 'description': 'σε όμιλο/φάση πρωταθλήματος: πώς προκρίνονται, τι χρειάζεται κάθε ομάδα'},
                'neutral': {'type': 'boolean', 'description': 'true αν ο αγώνας γίνεται σε ουδέτερο γήπεδο'},
                'confirmed': {'type': 'boolean'}}, 'required': ['c', 'fmt', 'draw', 'confirmed']}}}, 'required': ['matches']}}
DRAW_T = {'et_pens': 'Αν είναι ισόπαλο στο 90΄, ακολουθούν παράταση και πέναλτι.', 'pens': 'Αν είναι ισόπαλο στο 90΄, πάνε κατευθείαν στα πέναλτι, χωρίς παράταση.',
          'agg_et_pens': 'Μετράει το σύνολο των δύο αγώνων· αν είναι ισόπαλο, παράταση και πέναλτι.', 'agg_pens': 'Μετράει το σύνολο των δύο αγώνων· αν είναι ισόπαλο, κατευθείαν πέναλτι.',
          'points': 'Η ισοπαλία δίνει απλώς βαθμό.', 'replay': 'Αν είναι ισόπαλο, ξαναπαίζεται.'}
FMT_T = {'single': 'Ένας αγώνας, νοκ άουτ.', 'final': 'Τελικός, ένας αγώνας.', 'group': 'Αγώνας ομίλου.', 'league_phase': 'Φάση πρωταθλήματος (κοινή βαθμολογία).'}
def short_phase(p):
    """Φάση κυπέλλου σύντομη (π.χ. «5ος γύρος»): χωρίς περιγραφή μετά την παύλα και χωρίς κομμένες λέξεις."""
    p = str(p or '').strip()
    if len(p) > 50: p = re.split(r'\s[–—-]\s', p)[0]   # μακριά περιγραφή μετά την παύλα: έξω
    p = re.sub(r'\s*\([^)]*$', '', p).strip()
    if len(p) > 50:
        p = p[:50]; sp = p.rfind(' ')
        if sp > 20: p = p[:sp]
    return p.rstrip(' ,;:·')
def cup_text(e):
    if not e or not e.get('confirmed'): return ''
    ph = short_phase(e.get('phase'))
    t = [ph.rstrip('.') + '.'] if ph else []
    if e.get('fmt') == 'two_legs':
        t.append(f"Διπλοί αγώνες, {e.get('leg') or '?'}ος αγώνας." + (f" 1ος αγώνας: {e['leg1']}." if e.get('leg') == 2 and e.get('leg1') else ''))
    elif e.get('fmt') == 'final' and 'τελικ' in (e.get('phase') or '').lower(): t.append('Ένας αγώνας, ο νικητής παίρνει το τρόπαιο.')
    elif e.get('fmt') in FMT_T: t.append(FMT_T[e['fmt']])
    if e.get('neutral') is True: t.append('Ουδέτερο γήπεδο.')
    if e.get('draw') in DRAW_T: t.append(DRAW_T[e['draw']])
    if e.get('groups'): t.append(e['groups'].strip().rstrip('.') + '.')
    return ' '.join(t)
def cupinfo_get(d, c):
    try: return ((json.load(open(CUPINFO, encoding='utf-8')) or {}).get(d) or {}).get(str(c))
    except Exception: return None
CUP_ALT = """
Δεύτερος, ανεξάρτητος έλεγχος: ξεκίνα από τον επίσημο κανονισμό της ομοσπονδίας ή της διοργάνωσης για τη φετινή σεζόν και το επίσημο πρόγραμμα, όχι από άρθρα για προηγούμενες χρονιές."""
def agree(a, b):
    if not a or not b or not a.get('confirmed') or not b.get('confirmed'): return False
    return a.get('fmt') == b.get('fmt') and a.get('draw') == b.get('draw') and (a.get('leg') or 0) == (b.get('leg') or 0)
def cupinfo_recheck(d, c):
    """Διαγράφει την καταχώριση ώστε η επόμενη σάρωση να την ξαναψάξει (με διπλό έλεγχο)."""
    try:
        CI = json.load(open(CUPINFO, encoding='utf-8')) or {}
        if str(c) in (CI.get(d) or {}):
            CI[d][str(c)] = {'recheck': 1}   # ξαναψάχνεται με δική του αναζήτηση (όχι από άλλον αγώνα της διοργάνωσης)
            json.dump(CI, open(CUPINFO + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(CUPINFO + '.tmp', CUPINFO)
    except Exception as ex: print('recheck', ex)
def cup_scan():
    """Για κάθε διοργάνωση κυπέλλου σήμερα/αύριο: μία αναζήτηση για όλους τους αγώνες της (αποθηκεύεται, δεν ξαναγίνεται)."""
    try: CI = json.load(open(CUPINFO, encoding='utf-8')) or {}
    except Exception: CI = {}
    now = ath_now(); done = 0
    st = '/var/lib/smartbet/cup_count.json'
    try: cnt = json.load(open(st, encoding='utf-8'))
    except Exception: cnt = {}
    if cnt.get('d') != now.date().isoformat(): cnt = {'d': now.date().isoformat(), 'n': 0}
    ch = False
    for dd, M in CI.items():   # κείμενα παλιών καταχωρίσεων με τον ίδιο (σύντομο) τρόπο
        for e in (M or {}).values():
            if isinstance(e, dict) and e.get('phase') is not None:
                sp = short_phase(e['phase']); tx = cup_text({**e, 'phase': sp})
                if sp != e['phase'] or ('txt' in e and tx != e.get('txt')): e['phase'] = sp; e['txt'] = tx; ch = True
    if ch:
        json.dump(CI, open(CUPINFO + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(CUPINFO + '.tmp', CUPINFO)
    for d in [(now.date() + timedelta(days=i)).isoformat() for i in (0, 1)]:
        try: DOS = json.load(open(f'/var/lib/smartbet/dos_{d}.json', encoding='utf-8')) or {}
        except Exception: continue
        day = CI.setdefault(d, {})
        groups = {}
        for c, D in DOS.items():
            if not D.get('cup') or (day.get(str(c)) or {}).get('dv'): continue   # dv: ελέγχθηκε με διπλή αναζήτηση
            if now.replace(tzinfo=None) >= datetime.strptime(f"{d} {D['t']}", '%Y-%m-%d %H:%M'): continue
            # ίδια διοργάνωση, ίδιος γύρος (έως 3 μέρες πριν/μετά), ήδη επιβεβαιωμένος σε άλλον αγώνα και όχι διπλοί αγώνες: παίρνει τα ίδια, χωρίς νέα αναζήτηση
            sib = None
            for dd, DD in CI.items():
                try: near = abs((datetime.fromisoformat(dd) - datetime.fromisoformat(d)).days) <= 3
                except Exception: near = False
                if not near: continue
                sib = next((x for x in DD.values() if isinstance(x, dict) and x.get('lg') == D['league'] and x.get('dv') and x.get('confirmed') and x.get('fmt') not in ('two_legs', 'unknown')), None)
                if sib: break
            if sib and not (day.get(str(c)) or {}).get('recheck'):
                day[str(c)] = {k: sib[k] for k in ('phase', 'fmt', 'draw', 'groups', 'confirmed') if k in sib} | {'leg': None, 'leg1': '', 'lg': D['league'], 'reuse': 1, 'at': now.strftime('%Y-%m-%dT%H:%M')}
                day[str(c)]['txt'] = cup_text(day[str(c)]); day[str(c)]['dv'] = 1
                json.dump(CI, open(CUPINFO + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(CUPINFO + '.tmp', CUPINFO)
                continue
            groups.setdefault(D['league'], []).append((str(c), D))
        for lg, ms in groups.items():
            if cnt['n'] >= 80 or done >= 4: break
            txt = f"Διοργάνωση: {lg}. Ημερομηνία: {d}.\n" + '\n'.join(f"Κωδικός {c}: {D['h']} – {D['a']}, ώρα Ελλάδας {D['t']}" + (f" (στοιχεία: {D['fmt']})" if D.get('fmt') else '') for c, D in ms)
            runs = []
            for k in range(3):
                if k == 2 and all(agree(runs[0].get(c), runs[1].get(c)) for c, _ in ms): break   # οι δύο ανεξάρτητες αναζητήσεις συμφωνούν
                j, err = claude_call(CUP_PROMPT + (CUP_ALT if k == 1 else ''), txt, CUP_TOOL, 2000, search=3)
                cnt['n'] += 1; json.dump(cnt, open(st, 'w', encoding='utf-8'))
                if err or not j: print('cupinfo', lg, err); break
                runs.append({str(x.get('c')): x for x in j.get('matches') or [] if isinstance(x, dict)})
            done += 1
            if len(runs) < 2: continue
            for c, D in ms:
                vs = [r.get(c) for r in runs if r.get(c) and r[c].get('confirmed')]
                x = next((a for a in vs if sum(agree(a, b) for b in vs) >= 2), None) or {}   # κρατάμε μόνο ό,τι βρήκαν τουλάχιστον δύο αναζητήσεις
                day[c] = {'phase': short_phase(x.get('phase')), 'fmt': x.get('fmt') if x.get('fmt') in FMT_T or x.get('fmt') == 'two_legs' else 'unknown',
                          'leg': x.get('leg') if x.get('leg') in (1, 2) else None, 'leg1': str(x.get('leg1') or '')[:60],
                          'draw': x.get('draw') if x.get('draw') in DRAW_T else 'unknown', 'groups': str(x.get('groups') or '')[:240],
                          'confirmed': bool(x.get('confirmed')) and bool(x), 'at': now.strftime('%Y-%m-%dT%H:%M')}
                nv = [r[c].get('neutral') for r in runs if isinstance((r.get(c) or {}).get('neutral'), bool)]
                if len(nv) >= 2 and len(set(nv)) == 1: day[c]['neutral'] = nv[0]   # ουδέτερο γήπεδο: μόνο αν συμφωνούν δύο αναζητήσεις
                day[c]['txt'] = cup_text(day[c]); day[c]['dv'] = 1; day[c]['lg'] = lg
            lim = (now.date() - timedelta(days=7)).isoformat()
            CI = {k: v for k, v in CI.items() if k >= lim}
            json.dump(CI, open(CUPINFO + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(CUPINFO + '.tmp', CUPINFO)

def cup_loop():
    time.sleep(60)
    while True:
        try: cup_scan()
        except Exception as e: print('cup', e)
        time.sleep(900)

def ai_upgrade():
    """«Ομάδες μου»: επιλογές παλιότερης έκδοσης για αγώνες που δεν άρχισαν ξαναζητούνται αυτόματα. (Οι γνώμες ανά αγώνα βγαίνουν από το ai_auto.)"""
    now = ath_now(); today = now.date().isoformat()
    # «ομάδες μου»: οι επιλογές για αγώνες που δεν έχουν αρχίσει ξαναζητούνται με την τρέχουσα έκδοση
    try: FA = json.load(open(FAV_OUT, encoding='utf-8')) or {}
    except Exception: FA = {}
    for d in sorted(k for k in FA if k >= today):
        out = FA.get(d) or {}
        def notstarted(e):
            try: return now.replace(tzinfo=None) < datetime.strptime(f"{d} {e.get('t') or '00:00'}", '%Y-%m-%d %H:%M')
            except Exception: return False
        if not any(e.get('v', 0) < AIV and notstarted(e) for e in out.get('play') or []): continue
        if time.time() - AIUP.get(f'fav|{d}', 0) < 1800: continue
        AIUP[f'fav|{d}'] = time.time()
        code, r = ai_fav({'d': d, 'cs': out.get('cs') or [], '_up': 1})
        print('ai-upgrade fav', d, code, (r or {}).get('err', 'ok'))

# ===== Χ: το AI ελέγχει τους καλύτερους υποψήφιους (xsys.py) και ΜΟΝΟ αφαιρεί όσους έχουν σοβαρό λόγο εναντίον =====
XAI_OUT = '/var/www/smartbet/data/xai.json'
XAI_LOCK = threading.Lock()
XAI_PROMPT = """Είσαι αναλυτής ποδοσφαίρου. Το πρόγραμμα διάλεξε αυτόν τον αγώνα ως πιθανή ισοπαλία (Χ στο 90΄) από τις αποδόσεις, την ισορροπία των ομάδων,
τις ισοπαλίες τους στη σεζόν και την προϊστορία. Η δουλειά σου είναι ΜΟΝΟ να βρεις αν υπάρχει ΣΟΒΑΡΟΣ λόγος να ΜΗΝ μπει:
- μια ομάδα πρέπει οπωσδήποτε να κερδίσει (π.χ. τελευταία αγωνιστική για άνοδο/παραμονή, ρεβάνς όπου χρειάζεται νίκη, όμιλος που θέλει νίκη),
- σοβαρές απουσίες που χαλάνε την ισορροπία (πολλοί βασικοί εκτός στη μία ομάδα· αν δεν ξέρεις τη θέση του παίκτη, μην βγάζεις συμπέρασμα),
- κάτι άλλο συγκεκριμένο και επιβεβαιωμένο από τα στοιχεία (π.χ. μία ομάδα παίζει με ρεζέρβες).
Αν δεν υπάρχει τέτοιος λόγος, veto = false. Μην αφαιρείς για γενικούς λόγους ή επειδή «μπορεί να κερδίσει κάποιος».
Το «why» είναι ΜΙΑ σύντομη πρόταση στα ελληνικά. Μην αναφέρεις πηγές, αποδόσεις ή ότι είσαι AI.
Απάντησε ΠΑΝΤΑ καλώντας το εργαλείο «xelegxos» (χωρίς άλλο κείμενο)."""
XAI_TOOL = {'name': 'xelegxos', 'description': 'Υπάρχει σοβαρός λόγος να μην μπει ο αγώνας ως Χ;',
            'input_schema': {'type': 'object', 'required': ['veto', 'why'], 'properties': {
                'veto': {'type': 'boolean', 'description': 'true ΜΟΝΟ με σοβαρό, συγκεκριμένο λόγο εναντίον της ισοπαλίας'},
                'why': {'type': 'string', 'description': 'μία σύντομη πρόταση'}}}}
XAI_LIM = 30   # έλεγχοι την ημέρα, δικό τους όριο
XAIUP = {}

def xai_check(maxn=4):
    """Ελέγχει τους 10 καλύτερους υποψήφιους Χ (όλων και του κουπονιού) που δεν έχουν αρχίσει και δεν έχουν ελεγχθεί."""
    if not aikey(): return
    try: XS = json.load(open('/var/www/smartbet/data/xsys.json', encoding='utf-8')) or {}
    except Exception: return
    try: V = json.load(open(XAI_OUT, encoding='utf-8')) or {}
    except Exception: V = {}
    now = ath_now().replace(tzinfo=None); done = 0; checked = 0
    for r in XS.get('top') or []:
        if checked >= 20: break   # 10 καλύτεροι όλων + 10 καλύτεροι του κουπονιού
        d, c = r['d'], str(r['c'])
        if c in (V.get(d) or {}): checked += 1; continue
        try: CP = {str(m['c']): m for m in (((json.load(open('/var/www/smartbet/data/cpl.json', encoding='utf-8')) or {}).get('coupons') or {}).get(d) or {}).get('matches') or []}
        except Exception: CP = {}
        m = CP.get(c)
        if not m: continue
        try:
            if now >= datetime.strptime(f"{d} {m['t']}", '%Y-%m-%d %H:%M') - timedelta(minutes=5): continue
        except Exception: continue
        checked += 1
        if done >= maxn or time.time() - XAIUP.get(f'{d}|{c}', 0) < 1800: continue
        cp = '/var/lib/smartbet/ai_count.json'; today = ath_now().date().isoformat()
        try: cnt = json.load(open(cp, encoding='utf-8'))
        except Exception: cnt = {}
        if cnt.get('d') != today: cnt = {'d': today, 'n': 0}
        if cnt.get('xai', 0) >= XAI_LIM or cost_today() >= DAY_LIMIT: print('xai: όριο ημέρας'); return
        cnt['xai'] = cnt.get('xai', 0) + 1; json.dump(cnt, open(cp, 'w', encoding='utf-8'))
        XAIUP[f'{d}|{c}'] = time.time(); done += 1
        D, txt = ai_dossier(d, c)
        if not D: continue
        j, err = claude_call(XAI_PROMPT, txt, XAI_TOOL, 500, search=0)
        print('xai', d, c, err or j)
        if err or not isinstance((j or {}).get('veto'), bool): continue
        with XAI_LOCK:
            try: V = json.load(open(XAI_OUT, encoding='utf-8')) or {}
            except Exception: V = {}
            V.setdefault(d, {})[c] = [1 if j['veto'] else 0, str(j.get('why') or '')[:300]]
            keep = (ath_now().date() - timedelta(days=3)).isoformat()
            V = {k: v for k, v in V.items() if k >= keep}
            json.dump(V, open(XAI_OUT + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(XAI_OUT + '.tmp', XAI_OUT)

# ===== 🎯 Δελτίο ημέρας (24/12): ΜΟΝΟ από το SmartBet — οι πιο δυνατές ✅, 2-3 επιλογές, συνολική απόδοση 1.80-2.60, ο πιο πιθανός συνδυασμός =====
DAILY_OUT = '/var/www/smartbet/data/daily.json'
def daily_results(DL):
    """Γράφει στο δελτίο κάθε μέρας το τελικό σκορ κάθε επιλογής (sc) ή ότι δεν παίχτηκε (off), για να μένει ο απολογισμός έναν χρόνο (25/12)."""
    import xsys
    A = json.load(open('/var/www/smartbet/data/arch.json', encoding='utf-8')) or {}
    CP = (json.load(open('/var/www/smartbet/data/cpl.json', encoding='utf-8')) or {}).get('coupons') or {}; n = 0
    for d, S in DL.items():
        for l in (S.get('legs') or []) + ((S.get('cp') or {}).get('legs') or []):
            if l.get('sc'): continue
            m = xsys.cur_of(CP, d, l['c'], l.get('h'), l.get('a')) or {}
            e = (A.get(d) or {}).get(str(m.get('c'))) or (A.get(d) or {}).get(str(l['c'])) or {}
            if e.get('s'): l['sc'] = e['s']; l.pop('off', None); n += 1
            elif e.get('off') in ('post', 'canc') and not l.get('off'): l['off'] = e['off']; n += 1
    if n: json.dump(DL, open(DAILY_OUT + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(DAILY_OUT + '.tmp', DAILY_OUT)

def daily_build():
    from itertools import combinations
    now = ath_now(); d = now.date().isoformat()
    try: DL = json.load(open(DAILY_OUT, encoding='utf-8')) or {}
    except Exception: DL = {}
    try: daily_results(DL)
    except Exception as e: print('daily_results', e)
    old = DL.get(d) or {}
    began = lambda S: bool(S and S.get('legs') and any(now.replace(tzinfo=None) >= datetime.strptime(f"{d} {l['t']}", '%Y-%m-%d %H:%M') for l in S['legs']))
    # ξεκίνησε ήδη κάποια επιλογή: το δελτίο μένει όπως ήταν (για να κριθεί) — χωριστά για «όλοι» και «μόνο κουπόνι»
    lock_all, lock_cp = began(old), began(old.get('cp'))
    try:
        CPL = json.load(open('/var/www/smartbet/data/cpl.json', encoding='utf-8')) or {}
        R = (json.load(open(f'/var/www/smartbet/data/sb_{d}.json', encoding='utf-8')) or {}).get('m') or {}
    except Exception: return
    MS = {str(m['c']): m for m in ((CPL.get('coupons') or {}).get(d) or {}).get('matches') or []}
    MK = ((CPL.get('markets') or {}).get(d) or {}).get('m') or {}
    try: OPS = {str(x.get('id')): str(x.get('st') or '').upper() for x in ((json.load(open(OPAP, encoding='utf-8')) or {}).get('days') or {}).get(d, {}).get('matches') or []}
    except Exception: OPS = {}
    # βγαίνει μία φορά, λίγο πριν τις 13:00 (26/12), και δεν αλλάζει· μόνο αν ακυρώθηκε ή έφυγε από το κουπόνι κάποια επιλογή του
    if (now.hour, now.minute) < (12, 55) and not old: return
    if old:
        fixed = lambda S: bool(S and S.get('legs') and all(str(l['c']) in MS and OPS.get(str(MS[str(l['c'])].get('oid')), '') != 'CANCELLED' for l in S['legs']))
        lock_all, lock_cp = lock_all or fixed(old), lock_cp or fixed(old.get('cp'))
    if lock_all and lock_cp: return
    def odd(c, k):
        m = MS.get(c) or {}; x = MK.get(c) or {}; o = m.get('o') or []
        if k in ('1', 'Χ', '2') and len(o) == 3: return o[('1', 'Χ', '2').index(k)]
        if k in ('1Χ', 'Χ2') and x.get('dc'): return x['dc'][0 if k == '1Χ' else 2]
        for key, a1, b1 in (('ou', 'Over 2.5', 'Under 2.5'), ('gg', 'GG', 'NG')):
            if k in (a1, b1) and x.get(key): return x[key][0] if k == a1 else x[key][-1]
        return None
    cands = {}
    for c, a in R.items():
        m = MS.get(c)
        if not m or now.replace(tzinfo=None) >= datetime.strptime(f"{d} {m['t']}", '%Y-%m-%d %H:%M') - timedelta(minutes=15): continue
        if a.get('mv'): continue   # άλλαξε πολύ η απόδοση από όταν κλείδωσε η πρόταση (27/12): όχι στο δελτίο ημέρας
        if OPS.get(str(m.get('oid')), 'ACTIVE') not in ('ACTIVE', ''): continue   # ο ΟΠΑΠ τον έχει παγώσει/ακυρώσει: όχι στο δελτίο ημέρας
        opts = [(v[0], v[1], '', x) for x, v in (a.get('L') or {}).items() if v[3]]   # όλες οι ✅ γραμμές του SmartBet (χωρίς AI)
        for k, p, why, x in opts:
            o = odd(c, k) or opap_odd(d, c, k)   # διπλή χωρίς απόδοση: εκτίμηση από το 1Χ2
            if o and o >= AI4_ODD.get(x, 1.30) and p: cands.setdefault(c, []).append({'c': int(c), 'k': k, 'p': round(p, 3), 'o': o, 't': m['t'], 'h': m['h'], 'a': m['a'], 'why': why})
    pool = [max(v, key=lambda x: x['p']) for v in cands.values()]   # μία επιλογή ανά αγώνα (η πιο σίγουρη)
    def slip(pool):
        best = None
        for n in (2, 3):
            for comb in combinations(pool, n):
                od = 1.0; pr = 1.0
                for l in comb: od *= l['o']; pr *= l['p']
                if not (1.80 <= od <= 2.60): continue
                sc = pr - 0.02 * abs(od - 2.0)
                if not best or sc > best[0]: best = (sc, comb, od, pr)
        return {'legs': [dict(l) for l in best[1]], 'odd': round(best[2], 2), 'p': round(best[3], 3), 'at': now.strftime('%Y-%m-%dT%H:%M')} if best else {'legs': [], 'at': now.strftime('%Y-%m-%dT%H:%M')}
    def in_cp(l):
        m = MS.get(str(l['c'])) or {}
        return not m.get('xo') and (int(l['c']) < 100000 or bool(m.get('kc')))
    # δύο δελτία: από όλους τους αγώνες και μόνο από το κουπόνι του πρακτορείου («Με κωδικό»)
    if lock_all: new = {k: v for k, v in old.items() if k != 'cp'}
    else: new = slip(pool)
    if lock_cp: new['cp'] = old['cp']
    elif all(in_cp(l) for l in new['legs']) and new['legs']: new['cp'] = {k: v for k, v in new.items() if k != 'cp'}
    else: new['cp'] = slip([l for l in pool if in_cp(l)])
    DL[d] = new
    DL = {k: v for k, v in DL.items() if k >= (now.date() - timedelta(days=365)).isoformat()}
    json.dump(DL, open(DAILY_OUT + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(DAILY_OUT + '.tmp', DAILY_OUT)

AIUP = {}

def ai_reok():
    """Κανόνας 1.30 και στις γνώμες που ήδη υπάρχουν (αγώνες που δεν άρχισαν): ✅ μόνο με γνωστή απόδοση 1.30+· ξαναβγαίνει και η κύρια ✅.
    Και στις κριμένες του νέου τρόπου, για να μη μετράει ποτέ στον απολογισμό ✅ κάτω από 1.30."""
    try: CP = (json.load(open('/var/www/smartbet/data/cpl.json', encoding='utf-8')) or {}).get('coupons') or {}
    except Exception: return
    import cplmerge
    have = {(d, str(m.get('c'))) for d, v in CP.items() for m in (v or {}).get('matches') or []}
    with AI_LOCK:
        try: ALL = json.load(open(AI_OUT, encoding='utf-8')) or {}
        except Exception: return
        ch = 0
        for d, day in ALL.items():
            for c, e in (day or {}).items():
                if not isinstance(e, dict) or e.get('v') != AIV or not isinstance(e.get('L'), dict) or (d, str(c)) not in have: continue   # αγώνας που δεν είναι πια στο κουπόνι: μένει όπως κρίθηκε
                try: locked = ath_now().replace(tzinfo=None) >= cplmerge.lock_at(d, e.get('t') or '12:00')
                except Exception: locked = False
                for x, v in e['L'].items():
                    if not (isinstance(v, list) and len(v) >= 3) or x not in AI4_NEED: continue
                    o = opap_odd(d, c, v[0]); ok = 1 if v[1] >= AI4_NEED[x] and o and o >= AI4_ODD[x] else 0
                    if v[2] != ok and locked and v[2] in (0, 1): continue   # κλειδωμένη πρόταση: δεν αλλάζει επειδή άλλαξε η απόδοση
                    if v[2] != ok: v[2] = ok; ch += 1
                top = sorted((AI4_ORDER[x], -v[1], x) for x, v in e['L'].items() if isinstance(v, list) and len(v) >= 3 and v[2])
                k, pc = (e['L'][top[0][2]][0], e['L'][top[0][2]][1]) if top else (None, None)
                if e.get('k') != k or e.get('pc') != pc: e['k'], e['pc'] = k, pc; ch += 1
        if ch:
            json.dump(ALL, open(AI_OUT + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(AI_OUT + '.tmp', AI_OUT)
            print('ai-reok', ch)

# ===== Βιβλίο κανόνων του AI (23/12): το AI μελετά 7,5 χρόνια αγώνων (πίνακες «τι πραγματικά έγινε») και γράφει ΜΟΝΟ ΤΟΥ τα κριτήριά του.
# Γράφεται μία φορά (ή όταν αλλάξει η έκδοση)· δεν χρησιμοποιείται ακόμη στην εφαρμογή — πρώτα δοκιμή στην κρυφή σεζόν 2025/26 και έγκριση.
AIRULES_OUT, AIRULES_V = '/var/www/smartbet/data/airules.json', 2
AIRULES_PROMPT = """Είσαι αναλυτής ποδοσφαίρου και στατιστικής. Σου δίνω πίνακες από χιλιάδες πραγματικούς αγώνες (σεζόν 2019/20–2024/25): για κάθε ζώνη πιθανότητας των αποδόσεων και για κάθε κριτήριο, πόσοι αγώνες ήταν, πόσο ΒΓΗΚΕ στην πράξη και πόσο ΕΛΕΓΑΝ οι αποδόσεις.
Δουλειά σου: να φτιάξεις ΜΟΝΟΣ ΣΟΥ το δικό σου βιβλίο κανόνων για να διαβάζεις σωστά κάθε αγώνα, στα 4 είδη: νίκη φαβορί (w), διπλή ευκαιρία φαβορί (d), Over/Under 2.5 (o), Γκολ-Γκολ (g).
Αρχές:
- Οι αποδόσεις είναι ήδη πολύ καλές. Κράτα ΜΟΝΟ κριτήρια όπου το «βγήκε» ξεφεύγει σταθερά από το «έλεγαν» (όχι τυχαία: αρκετοί αγώνες, ίδια κατεύθυνση σε γειτονικές ζώνες). Αν ένα κριτήριο δεν προσθέτει τίποτα, γράψ' το στα «απορρίπτω» και μην το χρησιμοποιείς.
- Κάθε κανόνας: σε ποιο είδος, ποιοι όροι (μόνο με τα κριτήρια της λίστας), και μία «διόρθωση» σε ποσοστιαίες μονάδες πάνω στην πιθανότητα των αποδόσεων (π.χ. +3 ή -4). Για το Γκολ-Γκολ, όπου δεν υπάρχουν αποδόσεις, δώσε κανόνες «βάσης» με απόλυτη πιθανότητα και μετά διορθώσεις.
- Μην επινοείς νούμερα: κάθε κανόνας να στηρίζεται σε συγκεκριμένες γραμμές των πινάκων (γράψε πόσους αγώνες).
- Γράψε και μια σύντομη σύνοψη στα ελληνικά, απλά, για έναν παίκτη που δεν είναι τεχνικός: τι έμαθες, ποια κριτήρια μετράνε και ποια όχι.
Κριτήρια που μπορείς να χρησιμοποιήσεις (ακριβώς με αυτά τα ονόματα):
pF = πιθανότητα νίκης φαβορί από τις αποδόσεις (0–1) · pFD = πιθανότητα διπλής φαβορί (0–1) · pO = πιθανότητα Over 2.5 από τις αποδόσεις (0–1)
fdiff = φόρμα φαβορί μείον αντιπάλου (πόντοι/αγώνα, τελευταίοι 8) · fav_home = 1 αν το φαβορί είναι εντός, 0 εκτός
vF = πόντοι/αγώνα φαβορί στους τελευταίους 5 στην ίδια έδρα · vO = το ίδιο για τον αντίπαλο
h2n = αναμετρήσεις μεταξύ τους (έως 6) · h2F_share = μερίδιο νικών φαβορί σε αυτές · h2O_share = μερίδιο Over · h2B_share = μερίδιο Γκολ-Γκολ
posdiff = θέση αντιπάλου μείον θέση φαβορί · top = 1 αν είναι κορυφαίο πρωτάθλημα (Αγγλία/Ισπανία/Ιταλία/Γερμανία/Γαλλία 1η κατηγορία)
o25 = μέσο ποσοστό Over των δύο ομάδων (τελευταίοι 8) · btts = μέσο ποσοστό Γκολ-Γκολ των δύο (τελευταίοι 8) · gsum = μέσος όρος γκολ στα ματς τους (τελευταίοι 8) · absfdiff = απόλυτη διαφορά φόρμας
Όροι: για κάθε κριτήριο «από» (μεγαλύτερο ή ίσο) και/ή «έως» (μικρότερο).
Σύντομα: έως 30 κανόνες, «γιατί» έως 15 λέξεις ο καθένας, σύνοψη έως 10 γραμμές. Απάντησε ΜΟΝΟ με το εργαλείο kanonesai."""
AIRULES_TOOL = {'name': 'kanonesai', 'description': 'Το βιβλίο κανόνων του AI', 'input_schema': {'type': 'object', 'properties': {
    'synopsi': {'type': 'string', 'description': 'Σύνοψη στα ελληνικά, απλή, έως 12 γραμμές'},
    'kanones': {'type': 'array', 'items': {'type': 'object', 'properties': {
        'eidos': {'type': 'string', 'enum': ['w', 'd', 'o', 'g']},
        'typos': {'type': 'string', 'enum': ['diorthosi', 'vasi'], 'description': 'diorthosi: μονάδες πάνω στην πιθανότητα των αποδόσεων· vasi: απόλυτη πιθανότητα (μόνο για g)'},
        'oroi': {'type': 'array', 'items': {'type': 'object', 'properties': {'k': {'type': 'string'}, 'apo': {'type': 'number'}, 'eos': {'type': 'number'}}, 'required': ['k']}},
        'timi': {'type': 'number', 'description': 'διόρθωση σε μονάδες (π.χ. 3 ή -4) ή απόλυτη πιθανότητα % για vasi'},
        'agones': {'type': 'integer', 'description': 'πόσοι αγώνες των πινάκων στηρίζουν τον κανόνα'},
        'giati': {'type': 'string'}}, 'required': ['eidos', 'typos', 'oroi', 'timi', 'agones', 'giati']}},
    'aporripto': {'type': 'array', 'items': {'type': 'string'}, 'description': 'κριτήρια που δεν προσθέτουν τίποτα και γιατί'}},
    'required': ['synopsi', 'kanones', 'aporripto']}}
def airules_build():
    try: cur = json.load(open(AIRULES_OUT, encoding='utf-8'))
    except Exception: cur = {}
    if cur.get('v') == AIRULES_V and cur.get('kanones'): return
    if cur.get('v') == AIRULES_V and time.time() - (cur.get('try') or 0) < 3600: return   # αποτυχία: ξαναδοκιμάζει σε μία ώρα
    T = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ai_tables.json'), encoding='utf-8'))
    json.dump({'v': AIRULES_V, 'try': time.time()}, open(AIRULES_OUT, 'w', encoding='utf-8'))
    j, err = claude_call(AIRULES_PROMPT, json.dumps(T, ensure_ascii=False), AIRULES_TOOL, 16000)
    if err or not j or not j.get('kanones'):
        json.dump({'v': AIRULES_V, 'try': time.time(), 'err': err or 'χωρίς κανόνες'}, open(AIRULES_OUT, 'w', encoding='utf-8'), ensure_ascii=False); print('airules', err); return
    j.update(v=AIRULES_V, at=ath_now().strftime('%Y-%m-%dT%H:%M'), from_matches=T.get('σύνολο_αγώνων'))
    json.dump(j, open(AIRULES_OUT + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, indent=1); os.replace(AIRULES_OUT + '.tmp', AIRULES_OUT)
    print('airules ok', len(j['kanones']))

# Δεύτερος γύρος (23/12): ουρά εργασιών. Κάθε εργασία = πίνακες εκπαίδευσης + (προαιρετικά) οι προηγούμενοι κανόνες και πώς πήγαν στη σεζόν ελέγχου.
AIR_JOBS = 'ai_rules_jobs.json'
AIR_EXTRA = """
ΜΑΘΗΜΑ ΑΠΟ ΤΟΝ ΠΡΩΤΟ ΓΥΡΟ: οι πολλές μικρές διορθώσεις έβγαζαν διπλάσιες ✅ νίκες που έβγαιναν λιγότερο συχνά, και στη δοκιμή σε κρυφή σεζόν έχασαν από το SmartBet. Οι διορθώσεις ΔΕΝ αθροίζονται: σε κάθε αγώνα μετράει ΜΟΝΟ η μεγαλύτερη (σε απόλυτη τιμή) διόρθωση που ταιριάζει, με όριο ±15. Κράτα λίγους, δυνατούς κανόνες (έως 12), με πολλούς αγώνες και ίδια κατεύθυνση σε όλες τις σεζόν. Πρόσεξε ότι ✅ γίνεται μια νίκη από 60%, ένα Over/Under από 62%, ένα Γκολ-Γκολ από 66%: μια λάθος θετική διόρθωση κοντά στο όριο κοστίζει."""
def airules_jobs():
    base = os.path.dirname(os.path.abspath(__file__))
    try: Q = json.load(open(os.path.join(base, AIR_JOBS), encoding='utf-8'))
    except Exception: return
    for job in Q:
        out = f"/var/www/smartbet/data/airules_{job['id']}.json"
        try: cur = json.load(open(out, encoding='utf-8'))
        except Exception: cur = {}
        if cur.get('kanones') or time.time() - (cur.get('try') or 0) < 3600: continue
        txt = {'πίνακες_εκπαίδευσης': json.load(open(os.path.join(base, job['tables']), encoding='utf-8'))}
        if job.get('prev'): txt['οι_κανόνες_σου_μέχρι_τώρα'] = json.load(open(os.path.join(base, job['prev']), encoding='utf-8')).get('kanones')
        if job.get('feedback'): txt['πώς_πήγαν_στη_σεζόν_ελέγχου'] = json.load(open(os.path.join(base, job['feedback']), encoding='utf-8'))
        json.dump({'try': time.time()}, open(out, 'w', encoding='utf-8'))
        j, err = claude_call(AIRULES_PROMPT + AIR_EXTRA + (job.get('extra') or ''), json.dumps(txt, ensure_ascii=False), AIRULES_TOOL, 16000)
        if err or not j or not j.get('kanones'):
            json.dump({'try': time.time(), 'err': err or 'χωρίς κανόνες'}, open(out, 'w', encoding='utf-8'), ensure_ascii=False); print('airules job', job['id'], err); return
        j.update(id=job['id'], at=ath_now().strftime('%Y-%m-%dT%H:%M'))
        json.dump(j, open(out + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, indent=1); os.replace(out + '.tmp', out)
        print('airules job ok', job['id'], len(j['kanones'])); return   # μία εργασία ανά γύρο

def ai_upgrade_loop():
    time.sleep(90)
    try:   # ο παλιός κανόνας Χ δεν υπάρχει πια: σβήνονται οι παλιές κρίσεις AI για «Χ»
        import xsys; xsys.cleanup()
    except Exception as e: print('x-cleanup', e)
    while True:
        try: airules_build()
        except Exception as e: print('airules', e)
        try: airules_jobs()
        except Exception as e: print('airules-jobs', e)
        try: ai_reok()
        except Exception as e: print('ai-reok', e)
        try: ai_upgrade()
        except Exception as e: print('ai-upgrade', e)
        try: xai_check()
        except Exception as e: print('xai', e)
        time.sleep(300)

def learn_loop():
    while True:
        try: ai_learn()
        except Exception as e: print('learn', e)
        time.sleep(1800)

def ai_auto_loop():
    time.sleep(75)
    while True:
        try: ai_auto()
        except Exception as e: print('ai-auto', type(e).__name__, e)
        time.sleep(120)

def b365_loop():
    time.sleep(40)
    while True:
        try: import arb; arb.feed()
        except Exception as e: print('arb', e)
        try: import apif; apif.feed()
        except Exception as e: print('b365', type(e).__name__, e)
        time.sleep(300)

def coupon_loop():
    """Το κουπόνι χωρίς υπολογιστή (27/12): spb.py κύρια πηγή, opst.py συμπλήρωμα και εφεδρεία. Κάθε 2 λεπτά κοιτά αν είναι ώρα."""
    import spb, opst
    for f in ('spb_probe', 'opst_probe', 'oddsp_probe', 'spb_p2'):
        try: os.remove(f'/var/www/smartbet/data/{f}.json')   # τέλος δοκιμών (27/12)
        except OSError: pass
    def days():
        try: return json.load(open(OPAP, encoding='utf-8')).get('days') or {}
        except Exception: return {}
    def write(D):
        with IN_LOCK: r = save_opap(D); rebuild(); return r
    time.sleep(15)
    while True:
        try:
            t = ath_now(); v = (days().get(t.date().isoformat()) or {}).get('updated') or ''
            old = (t.replace(tzinfo=None) - datetime.fromisoformat(v[:19])).total_seconds() / 60 if v else 999
            new = opst.feed(old > 75)
            ok = spb.step(write, days, opst.data)
            if new and old > 75 and not ok:
                B = opst.backup(days(), t.replace(tzinfo=None))
                if B: write(B); print('κουπόνι: εφεδρεία', list(B), flush=True)
        except Exception as e: print('κουπόνι', type(e).__name__, str(e)[:200], flush=True)
        time.sleep(120)

def xg_loop():
    """xG των τελευταίων αγώνων κάθε ομάδας (27/12): xg.py, λίγες σελίδες κάθε φορά"""
    import xg
    time.sleep(60)
    while True:
        left = 0
        try: left = xg.feed()
        except Exception as e: print('xg', type(e).__name__, str(e)[:200], flush=True)
        time.sleep(20 if left > 0 else 1800)

def agst_loop():
    """Στατιστικά, Top Facts, τζίροι, tipsters Agones κάθε ώρα από τον server (27/12): agst.py, με τους ίδιους ελέγχους όπως όταν στέλνει η επέκταση."""
    import agst
    def put(k, v):
        with IN_LOCK: return rebuild() if k == 'links' else save_stats(v) if k == 'stats' else save_extra(v) if k == 'extra' else save_agm(v, True)
    time.sleep(90)
    while True:
        try: agst.feed(put)
        except Exception as e: print('agst', type(e).__name__, str(e)[:200], flush=True)
        time.sleep(60)

def daily_loop():
    time.sleep(20)
    while True:
        try: daily_build()
        except Exception as e: print('daily', type(e).__name__, e)
        time.sleep(60)

if __name__ == '__main__':
    try:
        r = heal_opap()
        if r: print('opap: επισκευή', r); rebuild()
    except Exception as e: print('opap', type(e).__name__, e)
    try: os.remove('/var/www/smartbet/data/apif_probe.json')   # τέλος δοκιμής API (27/12)
    except OSError: pass
    threading.Thread(target=daily_loop, daemon=True).start()
    threading.Thread(target=coupon_loop, daemon=True).start()
    threading.Thread(target=agst_loop, daemon=True).start()
    threading.Thread(target=xg_loop, daemon=True).start()
    threading.Thread(target=b365_loop, daemon=True).start()
    threading.Thread(target=ai_auto_loop, daemon=True).start()
    threading.Thread(target=learn_loop, daemon=True).start()
    for p in ('/var/www/smartbet/data/aitest.json', '/var/www/smartbet/data/aitest.json.tmp'):   # τέλος δοκιμής 28/12
        if os.path.exists(p): os.remove(p)
    threading.Thread(target=cup_loop, daemon=True).start()
    threading.Thread(target=ai_upgrade_loop, daemon=True).start()
    ThreadingHTTPServer(('127.0.0.1', 8091), H).serve_forever()
