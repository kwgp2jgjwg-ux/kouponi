#!/usr/bin/env python3
"""SmartBet – δέκτης κουπονιού Agones. Τα στοιχεία τα στέλνει ο Chrome του χρήστη (από την ίδια τη σελίδα agones.gr).
Δέχεται μόνο με σωστό κλειδί (ελέγχεται το sha256 του) και μόνο κουπόνι που περνά τους ελέγχους. Γράφει /var/www/smartbet/data/agones.json."""
import hashlib, json, os, re, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer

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

def _odds(v, n):
    try: v = [round(float(x), 2) for x in (v or [])]
    except Exception: return []
    return v if len(v) == n and all(1.0 < x < 1000 for x in v) else []

def save_opap(days):
    """Επίσημα δεδομένα ΟΠΑΠ (Pamestoixima) ανά μέρα: κωδικός (ή εκτός κουπονιού), ώρα, ομάδες, όλες οι βασικές αγορές."""
    try: prev = json.load(open(OPAP, encoding='utf-8')).get('days') or {}
    except Exception: prev = {}
    now = ath_now(); res = {}
    for D, doc in (days or {}).items():
        if not re.fullmatch(r'\d{4}-\d\d-\d\d', D): continue
        out, seen = [], set()
        for e in (doc.get('matches') or [])[:400]:
            eid = str(e.get('id', ''))[:20]
            if not eid.isdigit() or eid in seen: continue
            t = str(e.get('t', ''))
            if not re.fullmatch(r'\d\d:\d\d', t) or not e.get('h') or not e.get('a'): continue
            seen.add(eid)
            c = int(e.get('c') or 0)
            o = _odds(e.get('o'), 3)
            if o and not (1.0 < sum(1 / x for x in o) < 1.25): o = []
            mk = e.get('mk') or {}
            mk = {'dc': _odds(mk.get('dc'), 3), 'gg': _odds(mk.get('gg'), 2), 'ou': _odds(mk.get('ou'), 2), 'ou15': _odds(mk.get('ou15'), 2),
                  'ou35': _odds(mk.get('ou35'), 2), 'g': _odds(mk.get('g'), 4), 'ht': _odds(mk.get('ht'), 9)}
            out.append({'id': eid, 'c': c if 0 < c < 10000 and not e.get('x') else 0, 'x': 1 if e.get('x') or not (0 < c < 10000) else 0,
                        't': t, 'st': str(e.get('st', ''))[:12], 'l': str(e.get('l', ''))[:80], 'h': str(e['h'])[:80], 'a': str(e['a'])[:80],
                        'he': str(e.get('he', ''))[:80], 'ae': str(e.get('ae', ''))[:80], 'o': o, 'mk': {k: v for k, v in mk.items() if v}})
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

def save_agm(x):
    """Agones: σελίδα κάθε αγώνα (κουπόνι + εκτός κουπονιού): βαθμολογία, τελευταίοι αγώνες των δύο ομάδων, προϊστορία."""
    import cplmerge
    try: prev = json.load(open(AGM, encoding='utf-8'))
    except Exception: prev = {}
    days = dict(prev.get('days') or {})
    S = lambda v, n=80: str(v or '')[:n]
    rowok = lambda r: isinstance(r, list) and len(r) == 5 and re.fullmatch(r'\d{1,2}/\d{1,2}/\d{4}', S(r[0]))
    for D, o in (x or {}).items():
        if not re.fullmatch(r'\d{4}-\d\d-\d\d', D): continue
        out = {}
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
                watch.append({'d': w['d'], 'c': int(w['c']), 'k': str(w.get('k', ''))[:20], 'slip': str(w.get('slip', ''))[:40]})
        pr = {k: bool((b.get('prefs') or {}).get(k, True)) for k in ('goals', 'slips', 'favs')}
        S[sid] = {'id': sid, 'sub': {'endpoint': ep, 'keys': {'p256dh': str(keys['p256dh'])[:200], 'auth': str(keys['auth'])[:100]}},
                  'prefs': pr, 'favs': [str(x)[:60] for x in (b.get('favs') or [])[:400]], 'watch': watch, 'at': int(time.time())}
    os.makedirs(os.path.dirname(SUBS), exist_ok=True)
    json.dump(S, open(SUBS + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False); os.replace(SUBS + '.tmp', SUBS)
    return {'id': sid, 'watch': len((S.get(sid) or {}).get('watch') or [])}

AIKEY = '/var/lib/smartbet/anthropic.key'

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
    def _send(self, code, msg):
        b = json.dumps(msg, ensure_ascii=False).encode()
        self.send_response(code); self.send_header('Content-Type', 'application/json'); self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_POST(self):
        try:
            n = int(self.headers.get('Content-Length') or 0)
            if n <= 0 or n > 3_000_000: return self._send(413, {'err': 'μέγεθος'})
            body = json.loads(self.rfile.read(n).decode('utf-8'))
            if self.path.startswith('/in/aikey'):  # το κλειδί της Anthropic για την ανάγνωση δελτίων από φωτογραφία
                if n > 4000: return self._send(413, {'err': 'μέγεθος'})
                code, msg = save_aikey(body)
                return self._send(code, msg)
            if self.path.startswith('/in/favs'):  # οι ομάδες που ακολουθεί ένα κινητό, για να βρίσκει ο server το πρόγραμμά τους
                if n > 40_000: return self._send(413, {'err': 'μέγεθος'})
                return self._send(200, {'ok': save_favs(body)})
            if self.path.startswith('/in/sub'):
                if n > 200_000: return self._send(413, {'err': 'μέγεθος'})
                return self._send(200, {'ok': save_sub(body)})
            if hashlib.sha256(str(body.get('token', '')).encode()).hexdigest() != SHA: return self._send(403, {'err': 'κλειδί'})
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

HTTPServer(('127.0.0.1', 8091), H).serve_forever()
