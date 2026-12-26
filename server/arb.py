"""ArbPlay μέσω RapidAPI (26/12): αποδόσεις Stoiximan και Novibet. ΔΟΚΙΜΗ: τίποτα δεν φαίνεται στην εφαρμογή και τίποτα δεν αλλάζει στις προτάσεις.
Το κλειδί το βάζει ο διαχειριστής από τη σελίδα «Κωδικοί πρόσβασης», μένει μόνο στο KEY (0600) και δεν επιστρέφεται ποτέ.
Κάθε κλήση μετράει: δωρεάν 100 τον μήνα ανά εταιρεία. Εδώ γίνονται 2 ανά εταιρεία, μόνο όταν μπαίνει το κλειδί."""
import gzip, json, os, re, threading, unicodedata, urllib.request, urllib.error
from datetime import datetime
from difflib import SequenceMatcher
from zoneinfo import ZoneInfo
WWW = '/var/www/smartbet'; LIB = '/var/lib/smartbet'; KEY = f'{LIB}/rapid.key'; CNT = f'{LIB}/arb_state.json'
REP = f'{WWW}/data/arbtest.json'   # μόνο πλήθη, χωρίς αποδόσεις
V = 1; CAP = 95; CO = {'stoiximan': 'Stoiximan', 'novibet': 'Novibet'}; ATH = ZoneInfo('Europe/Athens'); LOCK = threading.Lock()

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
    os.replace(KEY + '.tmp', KEY); threading.Thread(target=fetch, daemon=True).start()
    return 200, {'set': True}

def raw_p(co): return f'{LIB}/arb_{co}.json'
def fetch():
    with LOCK:
        I = {}
        for co in CO:
            body, n, er = ask(co, f'/v1/data/site_pregame_{co}_soccer.json', key()); I[co] = {'gz': n, 'size': len(body), 'err': er.replace(key(), '***')[:160]}
            if body and not er:
                with open(raw_p(co) + '.tmp', 'wb') as f: f.write(body)
                os.replace(raw_p(co) + '.tmp', raw_p(co))
        try: report(I)
        except Exception as e: save(REP, {'v': V, 'info': I, 'err': f'{type(e).__name__}: {e}'[:200]})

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

def report(I):
    C = load(f'{WWW}/data/cpl.json', {}) or {}; t0 = datetime.now(ATH).date().isoformat(); cpl = {d: c for d, c in (C.get('coupons') or {}).items() if d >= t0}
    FS = {r['id']: r for rows in ((load(f'{WWW}/live.json', {}) or {}).get('days') or {}).values() for r in rows}; MAP = load(f'{WWW}/fsd/map.json', {}) or {}
    SB = {d: (load(f'{WWW}/data/sb_{d}.json', {}) or {}).get('m') or {} for d in cpl}; now = datetime.now(ATH).strftime('%Y-%m-%d %H:%M')
    out = {'v': V, 'at': now, 'info': I, 'calls': {c: used().get(c, 0) for c in CO}, 'co': {}}; ALL = {}
    for co in CO:
        j = load(raw_p(co))
        if not j: continue
        rows = parse(co, j); M, bad = match(rows, cpl, FS, MAP); ALL[co] = M; q = {'status': j.get('status'), 'upd': j.get('updated_at'), 'rows': len(rows), 'far': max((datetime.fromtimestamp(r['ts'], ATH).strftime('%Y-%m-%d') for r in rows), default=None), 'mk': {k: sum(1 for r in rows if k in r['o']) for k in ('1', 'Over 2.5', 'GG', '1Χ')}, 'bad': bad[:15], 'days': {}, 'miss': []}
        for d, c in cpl.items():
            A = [m for m in c.get('matches') or [] if f"{d} {m['t']}" > now]; D = {'n': len(A), 'fs': 0, 'hit': 0, 'cp': 0, 'cphit': 0, 'ok': 0, 'okhit': 0}
            for m in A:
                k = f"{d}|{m['c']}"; h = k in M; cp = m['c'] < 100000 and not m.get('xo'); D['fs'] += bool(FS.get(MAP.get(k))); D['hit'] += h; D['cp'] += cp; D['cphit'] += h and cp
                if cp and not h and len(q['miss']) < 25 and d <= sorted(cpl)[min(1, len(cpl) - 1)]: q['miss'].append(f"{d[5:]} {m['c']} {m['t']} {(FS.get(MAP.get(k)) or {}).get('h', '—')}-{(FS.get(MAP.get(k)) or {}).get('a', '—')}")
                for v in ((SB[d].get(str(m['c'])) or {}).get('L') or {}).values():
                    if v and len(v) > 3 and v[3]: D['ok'] += 1; D['okhit'] += bool(h and M[k]['o'].get(v[0]))
            q['days'][d] = D
        out['co'][co] = q
    # στις ✅: ποιος έχει την καλύτερη απόδοση (μόνο πλήθη)
    W = {'opap': 0, 'stoiximan': 0, 'novibet': 0, 'isa': 0, 'n': 0}; gain = []
    for d in cpl:
        for c, a in SB[d].items():
            for v in (a.get('L') or {}).values():
                if not (v and len(v) > 3 and v[3] and v[2]): continue
                X = {'opap': v[2], **{co: ALL[co][f'{d}|{c}']['o'][v[0]] for co in ALL if f'{d}|{c}' in ALL[co] and ALL[co][f'{d}|{c}']['o'].get(v[0])}}
                if len(X) < 2: continue
                b = max(X.values()); T = [k for k, y in X.items() if y >= b - .001]; W['n'] += 1; W[T[0] if len(T) == 1 else 'isa'] += 1; gain.append(b / v[2] - 1)
    out['best'] = {**W, 'gain': round(100 * sum(gain) / len(gain), 1) if gain else None}
    save(REP, out)

def recheck():
    """νέα έκδοση του ελέγχου: ξαναμετρά από τα αρχεία που έχουμε, χωρίς νέα κλήση"""
    R = load(REP)
    if R and R.get('v') != V and any(os.path.exists(raw_p(c)) for c in CO): report(R.get('info'))
