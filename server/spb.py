"""Κουπόνι ΟΠΑΠ χωρίς υπολογιστή (27/12). Κύρια πηγή: το κουπόνι του sportbet.gr (με το οκ τους, όπως το έφερε ο χρήστης): ίδιος αριθμός αγώνα με τον ΟΠΑΠ,
κωδικός, ώρα, ελληνικά ονόματα, 1-Χ-2, διπλή, Over/Under 2.5, Γκολ-Γκολ. Σήμερα και αύριο κάθε 30΄, οι άλλες μέρες κάθε 3 ώρες.
Συμπλήρωμα και εφεδρεία: το αρχείο πρακτορείων του ArbPlay (opst.py): αγγλικά ονόματα, Over/Under 1.5 και 3.5, «12».
Λέει ποιος είναι, διαβάζει με παύσεις, και αν η σελίδα δεν ανοίξει ή ζητήσει έλεγχο δεν επιμένει. Γράφει στο ίδιο opap.json με την επέκταση."""
import gzip, html, json, os, re, time, unicodedata, urllib.error, urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
WWW, LIB = '/var/www/smartbet', '/var/lib/smartbet'; URL = 'https://sportbet.gr/kouponi-stoixima-opap/'; ST = f'{LIB}/spb_state.json'; LGM = f'{LIB}/spb_lg.json'
OPAP = f'{WWW}/data/opap.json'; ATH = ZoneInfo('Europe/Athens'); NEAR, FAR, DAYS = 30 * 60, 3 * 3600, 7

def load(p, d=None):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return d
def save(p, v):
    t = f'{p}.{os.getpid()}.tmp'
    with open(t, 'w', encoding='utf-8') as f: json.dump(v, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(t, p)

def get(u):
    """(κωδικός, κείμενο) — χωρίς να παριστάνει browser"""
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'SmartBet/1.0 (private coupon app)', 'Accept-Encoding': 'gzip', 'Accept-Language': 'el'}), timeout=40); b = r.read(8_000_000)
        return r.status, (gzip.decompress(b) if r.headers.get('Content-Encoding') == 'gzip' else b).decode('utf-8', 'replace')
    except urllib.error.HTTPError as e: return e.code, ''
    except Exception as e: return 0, type(e).__name__

def rows(h):
    """γραμμές της σελίδας: {id, c, t, h, a, lg, o: [1, Χ, 2], mk, f, ko}"""
    out = []; T = lambda x: re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', x))).strip()
    def num(x):
        try: x = float(str(x).replace(',', '.')); return x if 1 < x < 1000 else 0
        except ValueError: return 0
    for m in re.finditer(r'<tr class="m\b[^"]*"([^>]*)>(.*?)</tr>', h, re.S):
        a, b = m[1], m[2]; g = lambda k: html.unescape((re.search(k + r'="([^"]*)"', a) or [0, ''])[1])
        if not g('data-eid').isdigit(): continue
        c = re.search(r'class="mcd">\s*#?(\d+)', b); t = re.search(r'class="mtm">\s*(\d\d:\d\d)', b); lg = re.search(r'<td class="lg[^"]*" title="([^"]*)"', b)
        tn = [T(x) for x in re.findall(r'<span class="tn">(.*?)</span>', b, re.S)]; o = [num(T(x)) for x in re.findall(r'<td class="o\b[^"]*">(.*?)</td>', b, re.S)]
        try: mk = {k: num(v) for k, v in json.loads(g('data-mkt') or '{}').items()}
        except (ValueError, AttributeError): mk = {}
        if len(tn) != 2 or not t: continue
        out.append({'id': g('data-eid'), 'c': int(c[1]) if c else 0, 't': t[1], 'h': tn[0], 'a': tn[1], 'lg': html.unescape(lg[1]) if lg else '',
                    'o': o if len(o) == 3 and all(o) else [], 'mk': mk, 'f': g('data-f'), 'ko': g('data-ko')})
    return out

def up(x):
    x = ''.join(ch for ch in unicodedata.normalize('NFD', x) if unicodedata.category(ch) != 'Mn'); return unicodedata.normalize('NFC', x).upper().strip()
def league(t, L):
    """Όνομα διοργάνωσης όπως το έχει ήδη η εφαρμογή (μαθαίνεται από κοινούς αγώνες)· αλλιώς «ΧΩΡΑ: Διοργάνωση»."""
    if t in L: return L[t]
    c, _, n = t.partition('·'); return f'{up(c)}: {n.strip()}' if n.strip() else up(c)

def day_doc(d, R, prev, now, L, EN, other=()):
    """Οι γραμμές μιας μέρας στη μορφή του opap.json. Αγώνας που υπάρχει κρατά ονόματα και διοργάνωση· όσοι άρχισαν μένουν όπως ήταν στη σέντρα."""
    P = {str(e['id']): e for e in prev or []}; out, seen = [], set(); nowk = now.strftime('%Y-%m-%dT%H:%M')
    for r in R:
        if r['id'] in P and r['lg']: L[r['lg']] = P[r['id']]['l']
    for r in R:
        i = r['id']
        if i in seen: continue
        if r['ko'].isdigit():   # η ακριβής ώρα της σελίδας: ποτέ αγώνας σε λάθος μέρα
            k = datetime.fromtimestamp(int(r['ko']), ATH)
            if k.date().isoformat() != d: continue
            r['t'] = k.strftime('%H:%M')
        p, x = P.get(i), EN.get(i) or {}; began = f"{d}T{(p or r)['t']}" <= nowk and f"{d}T{r['t']}" <= nowk
        if p and began: seen.add(i); out.append(p if not (p.get('x') and r['c'] and not p.get('k')) else {**p, 'k': r['c']}); continue
        if not p and (i in other or not r['o'] and not r['c']): continue   # αγώνας άλλης μέρας, ή χωρίς απόδοση και κωδικό
        seen.add(i); q = r['mk']; o2 = x.get('mk') or {}
        two = lambda a, b: [q[a], q[b]] if q.get(a) and q.get(b) else []
        mk = {'dc': [q['1X'], o2.get('12') or None, q['X2']] if q.get('1X') and q.get('X2') else [], 'ou': two('O25', 'U25'), 'gg': two('GG', 'NG'), 'ou15': o2.get('ou15') or [], 'ou35': o2.get('ou35') or []}
        e = {'id': i, 'c': r['c'] if r['c'] and not (p and p.get('x')) else (p or {}).get('c') or 0, 'x': (p or {}).get('x', 0 if r['c'] else 1), 'k': r['c'] or (p or {}).get('k') or 0,
             't': r['t'], 'st': 'ACTIVE' if r['o'] else 'SUSPENDED', 'l': (p or {}).get('l') or league(r['lg'], L), 'h': (p or {}).get('h') or r['h'], 'a': (p or {}).get('a') or r['a'],
             'he': (p or {}).get('he') or x.get('he') or '', 'ae': (p or {}).get('ae') or x.get('ae') or '', 'o': r['o'] if not began else [], 'mk': mk if not began else {}}
        out.append(e)
    out += [p for i, p in P.items() if i not in seen and f"{d}T{p['t']}" <= nowk]   # άρχισαν και έφυγαν από τη σελίδα
    return {'matches': out}

def right_day(d, R):
    """Η σελίδα δείχνει όντως αυτή τη μέρα; (οι αγώνες που δεν άρχισαν γράφουν ακριβή ημερομηνία)"""
    k = [datetime.fromtimestamp(int(r['ko']), ATH).date().isoformat() == d for r in R if r['ko'].isdigit()]
    return sum(k) * 2 >= len(k)

def step(write, days_of, en, log=print):
    """Ένα πέρασμα: όσες μέρες είναι ώρα τους. write(days) → αποτέλεσμα του δέκτη. Επιστρέφει True αν γράφτηκε κάτι."""
    now = datetime.now(ATH).replace(tzinfo=None); S = load(ST, {}) or {}; A = S.setdefault('at', {}); L = load(LGM, {}) or {}; t0 = time.time(); done = False
    if t0 < S.get('wait', 0): return False
    for i in range(DAYS):
        d = (now.date() + timedelta(days=i)).isoformat()
        if t0 - A.get(d, 0) < (NEAR if i < 2 else FAR) - 60: continue
        st, h = get(f'{URL}?kday={d}'); R = rows(h) if st == 200 else []; D = days_of(); prev = (D.get(d) or {}).get('matches') or []
        lost = not R and sum(f"{d}T{e['t']}" > now.strftime('%Y-%m-%dT%H:%M') for e in prev) > 3   # άδεια σελίδα ενώ περιμένουμε αγώνες: άλλαξε ή χάλασε
        if st != 200 or lost:
            S['fail'] = S.get('fail', 0) + 1; S['err'] = f'{d}: {st}'; S['wait'] = t0 + min(3600, 600 * S['fail']); save(ST, S); log('spb', d, st, 'αποτυχία', S['fail'], flush=True); return done
        if R and right_day(d, R):
            other = {str(e['id']) for x, v in D.items() if x != d for e in v.get('matches') or []}
            r = write({d: day_doc(d, R, prev, now, L, en(), other)}); log('spb', d, len(R), (r or {}).get(d), flush=True)
            if isinstance((r or {}).get(d), dict): S['ok'] = time.time(); done = True
            else: S['rej'] = f'{d}: {str((r or {}).get(d))[:120]}'
        A[d] = t0; S['fail'] = 0; S.pop('err', None); S.pop('wait', None); save(ST, S); save(LGM, L); time.sleep(4)
    S['at'] = {k: v for k, v in A.items() if k >= now.date().isoformat()}; save(ST, S)
    return done

def probe():
    """ΔΟΚΙΜΗ (27/12, με έγκριση): πώς φορτώνει η σελίδα τις υπόλοιπες αγορές ενός αγώνα (Σύνολο γκολ, Ημίχρονο/Τελικό). Μία φορά."""
    O, F = f'{WWW}/data/spb_p2.json', f'{LIB}/spb_p2.done'
    if os.path.exists(F): return
    open(F, 'w').close(); d = (datetime.now(ATH).date() + timedelta(days=1)).isoformat(); st, h = get(f'{URL}?kday={d}')
    r = re.search(r'<tr class="m\b[^>]*>.*?</tr>(.{0,1500})', h, re.S); sc = re.findall(r'<script\b([^>]*)>(.*?)</script>', h, re.S)
    S = [x[1] for x in sc if re.search(r'data-eid|dataset\.eid|kday|mkt|Ημί', x[1])]
    save(O, {'st': st, 'row': r[0][:6000] if r else '', 'src': [m[1] for x in sc for m in [re.search(r'src="([^"]+)"', x[0])] if m and 'sportbet.gr' in m[1]][:60], 'js': [x[:60000] for x in S][:6]})
