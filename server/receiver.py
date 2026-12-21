#!/usr/bin/env python3
"""SmartBet – δέκτης κουπονιού Agones. Τα στοιχεία τα στέλνει ο Chrome του χρήστη (από την ίδια τη σελίδα agones.gr).
Δέχεται μόνο με σωστό κλειδί (ελέγχεται το sha256 του) και μόνο κουπόνι που περνά τους ελέγχους. Γράφει /var/www/smartbet/data/agones.json."""
import hashlib, json, os, re, time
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
            if hashlib.sha256(str(body.get('token', '')).encode()).hexdigest() != SHA: return self._send(403, {'err': 'κλειδί'})
            if body.get('stats'):
                return self._send(200, {'ok': save_stats(body['stats'])})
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
            self._send(200, {'ok': res})
        except Exception as e:
            self._send(400, {'err': str(e)[:200]})

HTTPServer(('127.0.0.1', 8091), H).serve_forever()
