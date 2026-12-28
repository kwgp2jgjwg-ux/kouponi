#!/usr/bin/env python3
"""SmartBet – ζωντανά σκορ από το Flashscore (flashscore.mobi) κάθε 15''.
Γράφει /var/www/smartbet/live.json: {"updated": ISO, "src": "flashscore.mobi", "days": {"YYYY-MM-DD": [αγώνες]}}
Κάθε αγώνας: {"id","comp","t" (ώρα Ελλάδας),"h","a","st": sched|live|ht|fin|other,"min","hg","ag"}
Η σελίδα δίνει ώρες σε ώρα Κεντρικής Ευρώπης (CET): +1 ώρα για Ελλάδα (χειμώνα και καλοκαίρι η διαφορά μένει 1 ώρα).
"""
import html, json, os, re, sys, time, urllib.request
from datetime import datetime, timedelta, timezone

OUT = os.environ.get('SB_OUT', '/var/www/smartbet/live.json')
UA = 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1'
ROW = re.compile(r'<span(?:\s[^>]*?class="([^"]*)")?[^>]*>((?:(?!</span>|</?a\b|<h4).)*)</span>((?:[^<]|<img[^>]*>)*)<a href="/match/([A-Za-z0-9]+)/[^"]*"(?: class="([^"]*)")?>([^<]*)</a>', re.S)   # στο span μπορεί να έχει και ετικέτες: «14:00<br>Abandoned» (25/12)
COMP = re.compile(r'<h4>([^<]*)')

def athens_now():
    # Ελλάδα: UTC+2 χειμώνα, UTC+3 καλοκαίρι (τελευταία Κυριακή Μαρτίου – τελευταία Κυριακή Οκτωβρίου, 01:00 UTC)
    u = datetime.now(timezone.utc)
    def last_sun(y, m):
        d = datetime(y, m + 1, 1, 1, tzinfo=timezone.utc) - timedelta(days=1) if m < 12 else datetime(y, 12, 31, 1, tzinfo=timezone.utc)
        return d - timedelta(days=(d.weekday() + 1) % 7)
    dst = last_sun(u.year, 3) <= u < last_sun(u.year, 10)
    return u + timedelta(hours=3 if dst else 2)

DESK = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36'
def fetch(url, ua=None):
    req = urllib.request.Request(url, headers={'User-Agent': ua or UA, 'Accept-Language': 'en'})
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read().decode('utf-8', 'replace')

def OFF_OF(txt):
    """Αγώνας που δεν θα παιχτεί/δεν ολοκληρώθηκε: 'post' αναβολή, 'canc' ακύρωση, 'abn' διακοπή."""
    t = str(txt or '').lower()
    if re.search(r'postp|αναβολ|αναβλ', t): return 'post'
    if re.search(r'cancel|canc\.|ακυρ|awarded|walkover|w\.o\.', t): return 'canc'
    if re.search(r'abandon|abn\.|interrupt|διακοπ', t): return 'abn'
    return None

def parse(page):
    """Οι γραμμές που διαβάζει ο κανονικός τρόπος, και όσες του ξεφεύγουν (διακοπές, αναβολές με άλλη μορφή) με τον χαλαρό (25/12)."""
    out = parse_row(page)
    if out is None: return None
    have = {r['id'] for r in out}
    for r in parse_any(page):
        if r['id'] not in have: out.append(r); have.add(r['id'])
    return out

A_ANY = re.compile(r'<a\b([^>]*)>(.*?)</a>', re.S)
def parse_any(page):
    """Χαλαρός τρόπος: ό,τι υπάρχει ανάμεσα σε δύο συνδέσμους αγώνων, όποιες ετικέτες κι αν έχει."""
    i = page.find('id="score-data"'); body = page[i:] if i >= 0 else ''
    txt = lambda x: ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', x)).split())
    out, comp, last = [], '', 0
    for m in A_ANY.finditer(body):
        k = re.search(r'href=["\']?/match/([A-Za-z0-9]{8})\b', m.group(1))
        if not k: continue
        seg = body[last:m.start()]; last = m.end()
        for q in COMP.finditer(seg): comp = html.unescape(q.group(1)).strip()
        if '</h4>' in seg: seg = seg[seg.rindex('</h4>') + 5:]
        s = seg.find('<span'); e = seg.rfind('</span>')
        head, teams = (txt(seg[s:e]), txt(seg[e:])) if 0 <= s < e else ('', txt(seg))
        q = re.match(r'(\d\d:\d\d)\s*(.*)', head); off = OFF_OF(head)
        if ' - ' not in teams or not (q or off): continue
        h, a = teams.split(' - ', 1); g = re.match(r'(\d+)\s*-\s*(\d+)', txt(m.group(2))); t = None
        if q: hh, mm = map(int, q.group(1).split(':')); t = f'{(hh + 1) % 24:02d}:{mm:02d}'
        if not off: continue   # μόνο διακοπές/αναβολές/ακυρώσεις: τα υπόλοιπα τα ξέρει ο κανονικός τρόπος
        out.append({'id': k.group(1), 'comp': comp, 't': t, 'h': h.strip(), 'a': a.strip(), 'st': off, 'min': None, 'hg': int(g.group(1)) if g else None, 'ag': int(g.group(2)) if g else None})
    return out

def parse_row(page):
    i = page.find('id="score-data"')
    if i < 0: return None
    body = page[i:]
    out, comp, pos = [], '', 0
    tokens = sorted([(m.start(), 'c', m) for m in COMP.finditer(body)] + [(m.start(), 'r', m) for m in ROW.finditer(body)], key=lambda x: x[0])
    for _, kind, m in tokens:
        if kind == 'c':
            comp = html.unescape(m.group(1)).strip(); continue
        live_cls, span, teams, mid, cls, score = m.groups(); live_cls = 'live' in (live_cls or '').split(); cls = next((x for x in ('live', 'fin', 'sched') if x in (cls or '').split()), 'live' if live_cls else 'sched')
        teams = html.unescape(re.sub(r'<[^>]+>', '', teams)).strip()
        if ' - ' not in teams: continue
        h, a = teams.split(' - ', 1)
        off = OFF_OF(re.sub(r'<[^>]+>', ' ', span))   # «18:30 Postponed»: αναβολή / ακύρωση / διακοπή
        span = ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', re.sub(r'<(del|s)>[^<]*</\1>', '', span))).split()); score = html.unescape(score).replace('\xa0', ' ').strip()
        g = re.fullmatch(r'(\d+)\s*-\s*(\d+)', score)
        hg, ag = (int(g.group(1)), int(g.group(2))) if g else (None, None)
        t, mnt, st = None, None, cls
        if re.match(r'\d\d:\d\d\b', span):
            hh, mm = map(int, span[:5].split(':')); t = f'{(hh + 1) % 24:02d}:{mm:02d}'
        elif live_cls:
            if re.match(r'\d+', span): mnt = span
            elif span.upper().startswith(('HALF', 'HT')): st = 'ht'
            else: mnt = span
        if cls == 'live' and st != 'ht': st = 'live'
        if off: st, mnt = off, None
        out = [x for x in out if x['id'] != mid]  # η σελίδα δείχνει μερικούς αγώνες και στην κορυφή («προτεινόμενοι»)
        out.append({'id': mid, 'comp': comp, 't': t, 'h': h.strip(), 'a': a.strip(), 'st': st, 'min': mnt, 'hg': hg, 'ag': ag})
    return out

# ---- δεύτερη πηγή ζωντανού σκορ: Agones (για αγώνες που δεν υπάρχουν στο Flashscore) ----
AG_ROW = re.compile(r'<tr\s[^>]*ii__match_row[^>]*>.*?</tr>', re.S)
def parse_ag(page):
    out = {}
    for m in AG_ROW.finditer(page):
        r = m.group(0)
        stt = re.search(r'ii__match_state_(\d)', r); hr = re.search(r'href="(?:https://(?:www\.)?agones\.gr)?(?:/m)?(/livescore/[^"?#]+)"', r)
        if not hr: continue
        sc = re.search(r'ii__current_score_cell[^>]*>(.*?)</td>', r, re.S)   # «2 - 3» ή <p>2</p><p>3</p> (κινητή σελίδα)
        sx = re.search(r'ii__status_container[^>]*>(.*?)</td>', r, re.S)
        raw = sx.group(1) if sx else ''
        txt = html.unescape(re.sub(r'<[^>]+>', ' ', raw) + ' ' + ' '.join(re.findall(r'title="([^"]*)"', raw))).strip()
        nums = re.findall(r'(?<![\d:])(\d{1,2})(?![\d:])', re.sub(r'<[^>]+>', ' ', sc.group(1)) if sc else '')
        g = (int(nums[0]), int(nums[1])) if len(nums) >= 2 else None
        n = int(stt.group(1)) if stt else 0
        if OFF_OF(txt): st = OFF_OF(txt)
        elif n == 4 or re.search(r'Τελ|FT', txt): st = 'fin'
        elif re.search(r'Ημ|HT', txt): st = 'ht'
        elif re.search(r'\d', txt) or n in (2, 3): st = 'live'
        else: st = 'sched'
        mn = re.sub(r"[^0-9+]", '', txt) if st == 'live' else None
        cd = next((t for t in (html.unescape(re.sub(r'<[^>]+>', '', a)).strip() for a in re.findall(r'<a\b[^>]*>(.*?)</a>', r, re.S))
                   if re.fullmatch(r'\d{1,6}', t)), None)   # κωδικός ΟΠΑΠ της γραμμής: σύνδεσμος με μόνο αριθμό (αλλιώς «-»)
        out[hr.group(1)] = {'st': st, 'min': mn or None, 'hg': g[0] if g else None, 'ag': g[1] if g else None, 'c': cd}
    return out

# ---- live στατιστικά (flashscore.mobi/match/<id>/?t=stats) για τα «ανατροπή;» ----
STAT_LABELS = {'Expected goals (xG)': 'xg', 'Ball possession': 'pos', 'Total shots': 'sh', 'Shots on target': 'sot',
               'Big chances': 'bc', 'Corner kicks': 'co', 'Touches in opposition box': 'tb'}
def parse_stats(page):
    txt = html.unescape(re.sub(r'<[^>]+>', '\n', page))
    L = [x.strip() for x in txt.split('\n') if x.strip()]
    out = {}
    for i in range(1, len(L) - 1):
        k = STAT_LABELS.get(L[i])
        if not k or k in out: continue
        def num(v):
            m = re.match(r'(-?\d+(?:\.\d+)?)', v); return float(m.group(1)) if m else None
        a, b = num(L[i - 1]), num(L[i + 1])
        if a is not None and b is not None: out[k] = [a, b]
    # live αποδόσεις 1-Χ-2 της σελίδας (μετά την επικεφαλίδα «Odds»)
    if 'Odds' in L:
        od = [float(x) for x in L[L.index('Odds') + 1:L.index('Odds') + 12] if re.fullmatch(r'\d+\.\d{2}', x)][:3]
        if len(od) == 3 and all(1.0 < x < 200 for x in od): out['odds_pre'] = od   # ΠΡΟΣΟΧΗ: είναι οι αποδόσεις πριν τον αγώνα, όχι live
    return out

def load_json(p, d=None):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return d

WWW = os.path.dirname(OUT)
def mins(r):
    m = re.match(r'(\d+)', str(r.get('min') or ''))
    return int(m.group(1)) if m else (45 if r.get('st') == 'ht' else None)

def comeback_cands(rows, today):
    """Μεγάλο φαβορί (κουπόνι ΟΠΑΠ: απόδοση νίκης ≤ 1.70 ή μοντέλο ≥ 55%) που δεν κερδίζει, με χρόνο για ανατροπή."""
    CP = ((load_json(f'{WWW}/data/cpl.json', {}) or {}).get('coupons') or {}).get(today) or {}
    MAP = load_json(f'{WWW}/fsd/map.json', {}) or {}
    SB = (load_json(f'{WWW}/data/sb_{today}.json', {}) or {}).get('m') or {}
    byid = {r['id']: r for r in rows}
    out = []; dbg = []
    for m in CP.get('matches') or []:
        mid0 = MAP.get(f"{today}|{m['c']}"); r0 = byid.get(mid0)
        if r0 and r0.get('st') in ('live', 'ht'): dbg.append(f"{m['c']}:{r0.get('min')}:{r0.get('hg')}-{r0.get('ag')}:{(m.get('o') or [None])[0]}")
        mid = MAP.get(f"{today}|{m['c']}"); r = byid.get(mid)
        if not r or r.get('st') not in ('live', 'ht') or r.get('hg') is None: continue
        mn = mins(r)
        if mn is None or mn < 15 or mn > 75: continue
        o = m.get('o') or [None, None, None]; P = (SB.get(str(m['c'])) or {}).get('p') or {}
        for side, k, oi in (('h', '1', 0), ('a', '2', 2)):
            fo = o[oi] if len(o) > oi else None
            if not ((fo and fo <= 1.70) or (P.get(k) or 0) >= 0.55): continue
            gf, ga = (r['hg'], r['ag']) if side == 'h' else (r['ag'], r['hg'])
            if gf > ga or ga - gf > 2 or (ga - gf == 2 and mn > 55): continue
            if gf == ga and mn < 30: continue   # ισοπαλία: «στραβώνει» από το 30' και μετά· πίσω στο σκορ: από το 15'
            out.append({'mid': mid, 'c': m['c'], 'side': side, 'pre': fo, 'p': P.get(k), 'min': mn})
    ERRS['cands_live'] = ' '.join(dbg)[:300]
    return out

TICK = 0; AGT = 0; STT = 0
ERRS = {}

def run_once(prev):
    now = athens_now()
    days = dict(prev.get('days') or {})
    today = now.date().isoformat()
    # Η σελίδα αλλάζει μέρα στη 01:00 ώρα Ελλάδας (ώρα Κεντρικής Ευρώπης): 00:00-01:00 το «σήμερα» της είναι ακόμη το δικό μας χθες (28/12)
    sday = (now - timedelta(hours=1)).date(); sd = lambda k: (sday + timedelta(days=k)).isoformat()
    jobs = [(sd(0), 'https://www.flashscore.mobi/')]
    global TICK, AGT, STT
    if time.time() - TICK > 900:  # αύριο: κάθε ~15 λεπτά (για να βρίσκει ο server τη σελίδα κάθε αγώνα από πριν)
        TICK = time.time()
        for k in (1, 2, 3):  # και οι επόμενες 3 μέρες (συστήματα Χ Παρασκευή–Δευτέρα)
            jobs.append((sd(k), f'https://www.flashscore.mobi/?d={k}'))
    if now.hour < 8:  # μετά τα μεσάνυχτα: και οι χθεσινοί (αγώνες που τελείωσαν αργά)
        jobs.append((sd(-1), 'https://www.flashscore.mobi/?d=-1'))
    err = None
    for d, url in jobs:
        try:
            pg = fetch(url); rows = parse(pg)
            if url.endswith('/'): q = re.search(r'.{0,160}(?:Abandoned|Postponed|Cancelled|Awarded).{0,200}', pg, re.S); ERRS['off_raw'] = html.escape(q.group(0)) if q else '-'
            if rows and len(rows) >= 5:
                ERRS.pop(url, None)
                if now.hour == 1 and now.minute < 5:   # μόλις άλλαξε η μέρα: αν η σελίδα δείχνει ακόμη την προηγούμενη, δεν γράφεται σε λάθος μέρα
                    pv = {r['id'] for r in days.get((datetime.fromisoformat(d) - timedelta(days=1)).date().isoformat()) or []}
                    if sum(r['id'] in pv for r in rows) > len(rows) / 2: continue
                days[d] = rows
                if url.endswith('/'): ERRS['off_n'] = f"{sum(1 for r in rows if r['st'] in ('post', 'canc', 'abn'))}"
            else: err = ERRS[url] = f'λίγες γραμμές ({len(rows or [])}) από {url} {time.strftime("%H:%M")}'
        except Exception as e:
            err = ERRS[url] = f'{type(e).__name__}: {e} {url} {time.strftime("%H:%M")}'[:240]
    ag = dict(prev.get('ag') or {})
    agdays = [today] + ([(now - timedelta(days=1)).date().isoformat()] if now.hour < 8 else []) if time.time() - AGT > 30 else []
    if agdays: AGT = time.time()
    for d in agdays:
        url = 'https://agones.gr/?date=' + d
        try:
            page = fetch(url, DESK); rows = parse_ag(page)   # η σελίδα υπολογιστή δείχνει και τον κωδικό ΟΠΑΠ κάθε γραμμής
            if rows and len(rows) >= 5: ag[d] = rows; ERRS.pop(url, None)
            else:
                tt = re.search(r'<title[^>]*>(.*?)</title>', page, re.S)
                ERRS[url] = f'λίγες γραμμές ({len(rows or {})}) μέγεθος {len(page)} τίτλος {(tt.group(1).strip() if tt else "-")[:60]} match_row {page.count("ii__match_row")} {time.strftime("%H:%M")}'
        except Exception as e:
            ERRS[url] = f'{type(e).__name__}: {e} {time.strftime("%H:%M")}'[:240]
    # live στατιστικά για πιθανές ανατροπές (κάθε ~60'')
    lst = dict(prev.get('lst') or {})
    if time.time() - STT > 55:
        STT = time.time()
        try:
            C = comeback_cands(days.get(today) or [], today); ERRS['cands_n'] = f"{len(C)} {time.strftime('%H:%M:%S')}"
            for c in C[:12]:
                try:
                    stt = parse_stats(fetch(f"https://www.flashscore.mobi/match/{c['mid']}/?t=stats"))
                    if stt: lst[c['mid']] = {**stt, 'min': c['min'], 'side': c['side'], 'pre': c['pre'], 'c': c['c'], 'at': now.strftime('%H:%M:%S')}
                except Exception as e: ERRS['stats'] = f'{type(e).__name__}: {e}'[:200]
            live_ids = {r['id'] for r in days.get(today) or [] if r.get('st') in ('live', 'ht')}
            lst = {k: v for k, v in lst.items() if k in live_ids}
        except Exception as e: ERRS['cands'] = f'{type(e).__name__}: {e}'[:200]
    keep = (now - timedelta(days=2)).date().isoformat()
    days = {k: v for k, v in days.items() if k >= keep}
    ag = {k: v for k, v in ag.items() if k >= keep}
    try:   # Futbol24: κύρια πηγή σκορ για κάθε αγώνα που έχει βρεθεί εκεί· αλλιώς μένει το Flashscore
        import f24; days = f24.overlay_days(days)
    except Exception as e: ERRS['f24'] = f'{type(e).__name__}: {e}'[:200]
    cpl = {}
    try:   # αγώνες κουπονιού χωρίς Flashscore: σκορ από Futbol24, εφεδρεία Agones
        import f24
        CP = {d: v for d, v in ((load_json(f'{WWW}/data/cpl.json', {}) or {}).get('coupons') or {}).items() if d >= keep}
        AGU = {}
        for d in CP:
            for c, a in ((load_json(f'{WWW}/data/sb_{d}.json', {}) or {}).get('m') or {}).items():
                if a.get('agu'): AGU[f'{d}|{c}'] = a['agu']
        for key, r in f24.cp_rows({'ag': ag}, load_json(f24.OUT, {}) or {}, CP, load_json(f'{WWW}/fsd/map.json', {}) or {}, AGU).items():
            d, c = key.split('|'); cpl.setdefault(d, {})[c] = r
        # ΟΠΑΠ: αγώνας που έχει «παγώσει» (SUSPENDED/CANCELLED/POSTPONED) και 20΄ μετά την ώρα του δεν έχει ξεκινήσει σε καμία πηγή → αναβολή
        OP = {}
        for d, doc in ((load_json(f'{WWW}/data/opap.json', {}) or {}).get('days') or {}).items():
            for x in doc.get('matches') or []: OP[(d, str(x.get('id')))] = str(x.get('st') or '').upper()
        MAPX = load_json(f'{WWW}/fsd/map.json', {}) or {}
        FSR = {r['id']: r for rows in days.values() for r in rows}
        for d, c in CP.items():
            for m in c.get('matches') or []:
                st = OP.get((d, str(m.get('oid'))), '')
                if not st or st in ('ACTIVE', 'FINISHED', 'OPEN', 'LIVE', 'INPLAY', 'IN_PLAY'): continue
                try: ko = datetime.fromisoformat(f"{d}T{m['t']}:00+02:00")
                except Exception: continue
                if now.replace(tzinfo=None) < ko.replace(tzinfo=None) + timedelta(minutes=20): continue
                key = f"{d}|{m['c']}"; fr = FSR.get(MAPX.get(key))
                if fr and fr.get('st') == 'sched' and (fr.get('t') or '') > m['t'] and now.strftime('%Y-%m-%d %H:%M') < f"{d} {fr['t']}": continue   # άλλαξε ώρα (αργότερα σήμερα): όχι αναβολή
                cr = (cpl.get(d) or {}).get(str(m['c']))
                if (fr and fr.get('st') not in ('sched', None)) or (cr and cr.get('st') not in ('sched', None)): continue
                cpl.setdefault(d, {})[str(m['c'])] = {'id': 'cp:' + key, 'st': 'canc' if 'CANC' in st else 'post', 'min': None, 'hg': None, 'ag': None, 'src': 'opap', 'opst': st}
    except Exception as e: ERRS['cp'] = f'{type(e).__name__}: {e}'[:200]
    doc = {'updated': now.strftime('%Y-%m-%dT%H:%M:%S'), 'tz': 'Europe/Athens', 'src': 'flashscore.mobi', 'err': err, 'jobs': [u for _, u in jobs], 'errs': ERRS, 'days': days, 'ag': ag, 'cp': cpl, 'lst': lst}
    tmp = OUT + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f: json.dump(doc, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, OUT)
    try:   # μικρό αρχείο ελέγχου: πόσο φρέσκα είναι τα σκορ και ποιοι αγώνες έχουν live στατιστικά
        json.dump({'updated': doc['updated'], 'live_now': sum(1 for r in days.get(today) or [] if r.get('st') in ('live', 'ht')),
                   'lst': {k: {kk: v[kk] for kk in ('min', 'side', 'c', 'at', 'pos', 'sh') if kk in v} for k, v in lst.items()}, 'errs': {k: v for k, v in ERRS.items() if k in ('stats', 'cands', 'cands_n', 'cands_live')}},
                  open(os.path.join(WWW, 'live_meta.json'), 'w', encoding='utf-8'), ensure_ascii=False)
    except Exception: pass
    return doc

if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'test':
        rows = parse(open(sys.argv[2], encoding='utf-8').read())
        print(len(rows)); print(json.dumps(rows[:5], ensure_ascii=False, indent=1)); sys.exit()
    try: prev = json.load(open(OUT, encoding='utf-8'))
    except Exception: prev = {}
    while True:   # νέος κύκλος κάθε ~20'' από την αρχή του προηγούμενου (όχι 15'' μετά το τέλος του), ώστε τα σκορ να μην είναι ποτέ πάνω από 30'' πίσω
        t0 = time.time()
        try: prev = run_once(prev)
        except Exception as e: print('σφάλμα', e, flush=True)
        time.sleep(max(3, 20 - (time.time() - t0)))
