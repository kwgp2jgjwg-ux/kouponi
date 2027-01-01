"""ArbPlay μέσω RapidAPI (26/12): αποδόσεις Stoiximan και Novibet δίπλα στα ✅. Δεν αλλάζει ποτέ τις προτάσεις ή τα ποσοστά.
Το κλειδί το βάζει ο διαχειριστής από τη σελίδα «Κωδικοί πρόσβασης», μένει μόνο στο KEY (0600) και δεν επιστρέφεται ποτέ.
Δωρεάν 100 κλήσεις τον μήνα ανά εταιρεία: μία κλήση φέρνει όλα τα ματς, 3 φορές τη μέρα (SLOTS). Βγαίνουν μόνο τα σημεία που είναι ✅."""
import gzip, json, os, re, threading, unicodedata, urllib.request, urllib.error
from datetime import datetime
from difflib import SequenceMatcher
from zoneinfo import ZoneInfo
WWW = '/var/www/smartbet'; LIB = '/var/lib/smartbet'; KEY = f'{LIB}/rapid.key'; CNT = f'{LIB}/arb_state.json'
OUT = f'{WWW}/data/arb.json'; TRY = f'{LIB}/arb_try.json'; SLOTS = ('12:45', '16:30', '19:00'); CAP = 98; CO = {'stoiximan': 'Stoiximan', 'novibet': 'Novibet'}; ATH = ZoneInfo('Europe/Athens'); LOCK = threading.Lock()

def load(p, d=None):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return d
def save(p, v):
    with open(p + '.tmp', 'w', encoding='utf-8') as f: json.dump(v, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(p + '.tmp', p)
def key():
    try: return open(KEY, encoding='utf-8').read().strip()
    except Exception: return ''
def used():
    S = load(CNT, {}) or {}; mo = datetime.now(ATH).strftime('%Y-%m')
    return S if S.get('mo') == mo else {'mo': mo}

def ask(co, path, k):
    """(σώμα, bytes που κατέβηκαν, λάθος)"""
    S = used()
    if S.get(co, 0) >= CAP: return b'', 0, 'όριο μήνα'
    S[co] = S.get(co, 0) + 1; save(CNT, S); host = f'{co}-odds.p.rapidapi.com'
    req = urllib.request.Request(f'https://{host}{path}', headers={'X-RapidAPI-Key': k, 'X-RapidAPI-Host': host, 'Accept-Encoding': 'gzip', 'User-Agent': 'SmartBet/1.0'})
    try:
        r = urllib.request.urlopen(req, timeout=60); raw = r.read(60_000_001)
        if len(raw) > 60_000_000: return b'', len(raw), 'πολύ μεγάλο αρχείο'
        return (gzip.decompress(raw) if r.headers.get('Content-Encoding') == 'gzip' else raw), len(raw), ''
    except urllib.error.HTTPError as e:
        try: t = e.read(400).decode('utf-8', 'replace')
        except Exception: t = ''
        return b'', 0, f'HTTP {e.code} {t}'
    except Exception as e: return b'', 0, type(e).__name__

def save_key(b):
    if b.get('status'): return 200, {'set': bool(key()), 'n': {c: used().get(c, 0) for c in CO}}
    new = str(b.get('key', '')).strip()
    if not re.fullmatch(r'[A-Za-z0-9]{30,80}', new): return 400, {'err': 'Δεν μοιάζει με κλειδί. Αντέγραψέ το ολόκληρο, χωρίς κενά.'}
    for co, nm in CO.items():
        _, _, er = ask(co, '/v1/files', new)
        if not er: continue
        print('arb key', co, er.replace(new, '***')[:200], flush=True)
        if re.search(r'not subscribed', er, re.I): return 400, {'err': f'Το κλειδί είναι σωστό, αλλά λείπει το δωρεάν πακέτο της {nm}. Πάτα Subscribe στο Basic $0.00 της {nm} και δοκίμασε ξανά.'}
        if re.search(r'HTTP 40[13]', er): return 400, {'err': 'Το RapidAPI δεν δέχτηκε το κλειδί. Έλεγξε ότι το αντέγραψες ολόκληρο.'}
        return 502, {'err': f'Η υπηρεσία της {nm} δεν απάντησε τώρα. Δοκίμασε ξανά σε λίγο.'}
    fd = os.open(KEY + '.tmp', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f: f.write(new)
    os.replace(KEY + '.tmp', KEY); threading.Thread(target=feed, args=(True,), daemon=True).start()
    return 200, {'set': True}

def raw_p(co): return f'{LIB}/arb_{co}.json'
def fetch(co):
    """ένα ολόκληρο αρχείο· κρατιέται μόνο αν η υπηρεσία λέει ότι είναι φρέσκο (status ok)"""
    body, n, er = ask(co, f'/v1/data/site_pregame_{co}_soccer.json', key()); st = ''
    if body and not er:
        try: j = json.loads(body); st = j.get('status'); ok = st == 'ok' and len(parse(co, j)) > 0
        except Exception: ok = False
        if ok:
            with open(raw_p(co) + '.tmp', 'wb') as f: f.write(body)
            os.replace(raw_p(co) + '.tmp', raw_p(co)); return True
    print('arb', co, st, er.replace(key(), '***')[:160], flush=True); return False

def feed(now_=False):
    """κάθε 5 λεπτά: κατεβάζει όταν έρθει η ώρα (και μία δεύτερη προσπάθεια μετά από 20 λεπτά αν αποτύχει) και ξαναγράφει τα ✅"""
    if not key() or not LOCK.acquire(blocking=False): return
    try:
        now = datetime.now(ATH); T = load(TRY, {}) or {}; due = [x for x in SLOTS if x <= now.strftime('%H:%M')]
        slot = f"{now.date().isoformat()} {due[-1]}" if due else None
        for co in CO:
            e = T.get(co) or {}
            if now_: go = True
            elif not slot or e.get('done', '') >= slot: go = False
            else: go = e.get('slot') != slot or (e.get('n', 0) < 2 and now.timestamp() - e.get('ts', 0) > 1200)
            if not go: continue
            e = {**e, 'n': e.get('n', 0) + 1 if e.get('slot') == slot else 1, 'slot': slot, 'ts': now.timestamp()}
            if fetch(co): e['done'] = slot or e.get('done', '')
            T[co] = e; save(TRY, T)
        build()
    finally: LOCK.release()

ROWS = {}
def rows_of(co):
    """οι γραμμές της εταιρείας από το τελευταίο αρχείο (διαβάζεται ξανά μόνο όταν αλλάξει)"""
    try: t = os.path.getmtime(raw_p(co))
    except OSError: return [], None
    if ROWS.get(co, (0,))[0] != t:
        j = load(raw_p(co)) or {}; at = str(j.get('updated_at') or '')
        try: at = datetime.fromisoformat(at.replace('Z', '+00:00')).astimezone(ATH).strftime('%Y-%m-%dT%H:%M')
        except ValueError: at = None
        ROWS[co] = (t, parse(co, j), at)
    return ROWS[co][1], ROWS[co][2]

def price(x):
    try: x = float(x); return x if x > 1 else None
    except Exception: return None
def parse(co, j):
    """[{h, a, ts, l, o: {'1','Χ','2','1Χ','Χ2','Over 2.5','Under 2.5','GG','NG'}}] με τα σύμβολα του κουπονιού"""
    out = []; dt = j.get('data') or {}
    if co == 'stoiximan':
        for bl in ((dt.get('data') or dt).get('blocks') or []):
            for e in bl.get('events') or []:
                P = [p.get('name') for p in e.get('participants') or []]
                if len(P) != 2: P = str(e.get('name', '')).split(' - ', 1)
                if len(P) != 2 or not e.get('startTime'): continue
                o = {}
                for m in e.get('markets') or []:
                    t = m.get('type'); S = {s.get('name'): price(s.get('price')) for s in m.get('selections') or []}
                    if t == 'MRES': o.update({'1': S.get('1'), 'Χ': S.get('X'), '2': S.get('2')})
                    elif t == 'DBLC': o.update({'1Χ': S.get('1X'), 'Χ2': S.get('X2')})
                    elif t == 'BTSC': o.update({'GG': S.get('Yes'), 'NG': S.get('No')})
                    elif t == 'HCTG' and m.get('handicap') == 2.5: o.update({'Over 2.5': S.get('Over 2.5'), 'Under 2.5': S.get('Under 2.5')})
                out.append({'h': P[0], 'a': P[1], 'ts': e['startTime'] / 1000, 'l': f"{e.get('regionName')}: {e.get('leagueName')}", 'o': {k: v for k, v in o.items() if v}})
    else:
        for top in (dt if isinstance(dt, list) else [dt]):
            for bv in top.get('betViews') or []:
                for e in bv.get('items') or []:
                    c = e.get('additionalCaptions') or {}
                    if not (c.get('competitor1') and c.get('competitor2') and e.get('startDateTimeUnix')): continue
                    o = {}
                    for m in e.get('markets') or []:
                        t = m.get('betTypeSysname'); B = [b for b in m.get('betItems') or [] if b.get('isAvailable') is not False]
                        S = {str(b.get('code')): price(b.get('price')) for b in B}
                        if t == 'SOCCER_MATCH_RESULT': o.update({'1': S.get('1'), 'Χ': S.get('X'), '2': S.get('2')})
                        elif t == 'SOCCER_DOUBLE_CHANCE': o.update({'1Χ': S.get('1X'), 'Χ2': S.get('X2')})
                        elif t == 'SOCCER_BOTH_TEAMS_TO_SCORE':
                            for b in B:
                                w = str(b.get('caption') or b.get('code')).strip().lower()
                                if w in ('yes', 'y', 'ναι', 'gg'): o['GG'] = price(b.get('price'))
                                elif w in ('no', 'n', 'όχι', 'ng'): o['NG'] = price(b.get('price'))
                        elif t == 'SOCCER_UNDER_OVER':
                            for b in B:
                                if str(b.get('instanceCaption')) == '2.5' and b.get('code') in ('O', 'U'): o['Over 2.5' if b['code'] == 'O' else 'Under 2.5'] = price(b.get('price'))
                    out.append({'h': c['competitor1'], 'a': c['competitor2'], 'ts': e['startDateTimeUnix'], 'l': f"{e.get('regionCaption')}: {e.get('competitionCaption')}", 'o': {k: v for k, v in o.items() if v}})
    return out

STOP = {'fc', 'cf', 'sc', 'afc', 'ac', 'as', 'fk', 'sk', 'nk', 'cd', 'ud', 'sv', 'if', 'bk', 'the', 'club', 'de'}
def nm(s):
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().lower(); W = re.sub(r'[^a-z0-9 ]', ' ', s).split()
    return ' '.join(w for w in W if w not in STOP) or ' '.join(W)
def sim(a, b):
    a, b = nm(a), nm(b); r = SequenceMatcher(None, a, b).ratio(); A, B = set(a.split()), set(b.split())
    return max(r, .9) if A and B and (A <= B or B <= A) else r

def match(rows, cpl, FS, MAP):
    """κουπόνι → γραμμή εταιρείας: ίδια ώρα και αγγλικά ονόματα· αν οι αποδόσεις 1-Χ-2 απέχουν πολύ από του ΟΠΑΠ, δεν είναι ο ίδιος αγώνας"""
    ix = {}; out = {}; bad = []
    for r in rows:
        t = datetime.fromtimestamp(r['ts'], ATH); ix.setdefault(t.strftime('%Y-%m-%d|%H:%M'), []).append(r)
    for d, c in cpl.items():
        for m in c.get('matches') or []:
            fr = FS.get(MAP.get(f"{d}|{m['c']}"))
            if not fr: continue
            best = None
            for r in ix.get(f"{d}|{m['t']}") or []:
                sh, sa = sim(r['h'], fr['h']), sim(r['a'], fr['a'])
                if max(sh, sa) >= .75 and min(sh, sa) >= .45 and (not best or sh + sa > best[0]): best = (sh + sa, r)
            if not best: continue
            o, w = best[1]['o'], m.get('o') or []
            if len(w) == 3 and all(w) and all(o.get(k) for k in ('1', 'Χ', '2')) and max(abs(1 / o[k] - 1 / w[i]) for i, k in enumerate(('1', 'Χ', '2'))) > .15: bad.append(f"{m['c']} {fr['h']}-{fr['a']} / {best[1]['h']}-{best[1]['a']}"); continue
            out[f"{d}|{m['c']}"] = best[1]
    return out, bad

def probe():
    """Προσωρινός έλεγχος (01/01): ποια στοιχήματα έχουν τα αρχεία που ήδη κατεβάζουμε, για Γκολ-Γκολ & Over μαζί. Καμία νέα κλήση· γράφει μόνο ονόματα και 3 δείγματα."""
    P = f'{WWW}/data/mkprobe.json'; X = load(P, {}) or {}
    for co in CO:
        if co in X: continue
        j = load(raw_p(co))
        if not j: continue
        N = {}; S = []
        def go(v):
            if isinstance(v, dict):
                for m in v.get('markets') or [] if isinstance(v.get('markets'), list) else []:
                    if not isinstance(m, dict): continue
                    k = f"{m.get('type') or m.get('betTypeSysname')} | {m.get('name') or m.get('caption') or ''}"[:90]; N[k] = N.get(k, 0) + 1
                    if N[k] == 1 and len(S) < 40: S.append([k, [[str(s.get('name') or s.get('caption') or s.get('code'))[:40], s.get('price')] for s in (m.get('selections') or m.get('betItems') or [])[:6] if isinstance(s, dict)]])
                for w in v.values(): go(w)
            elif isinstance(v, list):
                for w in v: go(w)
        go(j); X[co] = {'n': dict(sorted(N.items(), key=lambda q: -q[1])[:80]), 's': S}; save(P, X)

def build():
    try: probe()
    except Exception as e: print('probe', type(e).__name__, flush=True)
    C = load(f'{WWW}/data/cpl.json', {}) or {}; now = datetime.now(ATH).strftime('%Y-%m-%d %H:%M'); cpl = {d: c for d, c in (C.get('coupons') or {}).items() if d >= now[:10]}
    FS = {r['id']: r for rows in ((load(f'{WWW}/live.json', {}) or {}).get('days') or {}).values() for r in rows}; MAP = load(f'{WWW}/fsd/map.json', {}) or {}
    if not cpl or not FS or not MAP: return
    AI = load(f'{WWW}/data/ai.json', {}) or {}; SB = {d: (load(f'{WWW}/data/sb_{d}.json', {}) or {}).get('m') or {} for d in cpl}
    out = {'_': {'at': {}, 'n': {}, 'bad': {}, 'calls': {c: used().get(c, 0) for c in CO}}}
    for co in CO:
        rows, at = rows_of(co); M, bad = match(rows, cpl, FS, MAP); s = co[0]; out['_']['at'][s] = at; out['_']['bad'][s] = len(bad); n = f = 0
        for d, c in cpl.items():
            for m in c.get('matches') or []:
                if f"{d} {m['t']}" <= now: continue
                n += 1; e = M.get(f"{d}|{m['c']}"); f += bool(e); q = str(m['c'])
                if not e: continue
                K = {v[0] for v in ((SB[d].get(q) or {}).get('L') or {}).values() if v and len(v) > 3 and v[3]} | {v[0] for v in (((AI.get(d) or {}).get(q) or {}).get('L') or {}).values() if v and len(v) > 2 and v[2]}
                for k in K:
                    if e['o'].get(k): out.setdefault(d, {}).setdefault(q, {}).setdefault(k, {})[s] = e['o'][k]
        out['_']['n'][s] = [f, n]
    save(OUT, out)
    try: os.remove(f'{WWW}/data/arbtest.json')
    except OSError: pass
