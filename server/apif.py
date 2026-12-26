"""API-Football (24/12): αποδόσεις bet365 δίπλα στα ✅ και τα στοιχεία της Γνώμης AI. Δεν αλλάζει ποτέ τις προτάσεις ή τα ποσοστά του SmartBet.
Το κλειδί το βάζει ο διαχειριστής από τη σελίδα «Κωδικοί πρόσβασης», μένει μόνο στο KEY (0600) και δεν επιστρέφεται ποτέ."""
import json, os, re, sys, time, urllib.request, urllib.error, threading
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
WWW = '/var/www/smartbet'; KEY = '/var/lib/smartbet/apif.key'
API = 'https://v3.football.api-sports.io'
LOCK = threading.Lock()

def load(p, d=None):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return d

def save(p, v):
    with open(p + '.tmp', 'w', encoding='utf-8') as f: json.dump(v, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(p + '.tmp', p)

def key():
    try: return open(KEY, encoding='utf-8').read().strip()
    except Exception: return ''

def full(path, k=None):
    """(όλη η απάντηση, λάθος). Η υπηρεσία γράφει τα λάθη μέσα στην απάντηση, με κωδικό 200."""
    req = urllib.request.Request(API + path, headers={'x-apisports-key': k or key(), 'Accept': 'application/json', 'User-Agent': 'SmartBet/1.0'})
    try: j = json.loads(urllib.request.urlopen(req, timeout=40).read().decode('utf-8'))
    except urllib.error.HTTPError as e: return {}, f'HTTP {e.code}'
    except Exception as e: return {}, type(e).__name__
    er = j.get('errors')
    return j, (json.dumps(er, ensure_ascii=False)[:300] if er else '')
def get(path, k=None):
    j, e = full(path, k); return j.get('response'), e

def save_key(b):
    if b.get('status'): return 200, {'set': bool(key()), 'n': _st()['n']}
    new = str(b.get('key', '')).strip()
    if not re.fullmatch(r'[A-Za-z0-9]{20,80}', new): return 400, {'err': 'Δεν μοιάζει με κλειδί. Αντέγραψέ το ολόκληρο, χωρίς κενά.'}
    r, er = get('/status', new)
    if er and re.search(r'token|key|HTTP 40[13]', er, re.I): return 400, {'err': 'Η υπηρεσία δεν δέχτηκε το κλειδί. Έλεγξε ότι το αντέγραψες ολόκληρο.'}
    if er or not isinstance(r, dict): return 502, {'err': 'Η υπηρεσία δεν απάντησε τώρα. Δοκίμασε ξανά σε λίγο.'}
    fd = os.open(KEY + '.tmp', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f: f.write(new)
    os.replace(KEY + '.tmp', KEY)
    threading.Thread(target=feed, daemon=True).start()
    return 200, {'set': True}

def _n(s): return re.sub(r'[^a-z0-9 ]', ' ', (s or '').lower()).strip()
def _s(a, b): return SequenceMatcher(None, _n(a), _n(b)).ratio()

def _match(coupons, days):
    """1) ελληνικά ονόματα (ίδιος κανόνας με το Flashscore)· 2) για όσους μένουν, τα αγγλικά ονόματα του Flashscore με ίδια ώρα."""
    import fscollect as F
    M = F.mapping(coupons, days, {}); how = {k: 'gr' for k in M}
    FS = {r['id']: r for rows in ((load(f'{WWW}/live.json', {}) or {}).get('days') or {}).values() for r in rows}
    MAP = load(f'{WWW}/fsd/map.json', {}) or {}
    for d, c in coupons.items():
        for m in c.get('matches') or []:
            k = f"{d}|{m['c']}"; fr = FS.get(MAP.get(k))
            if k in M or not fr: continue
            best = None
            for r in days.get(d) or []:
                if r['t'] != m['t']: continue
                sh, sa = _s(r['h'], fr['h']), _s(r['a'], fr['a'])
                if max(sh, sa) >= .75 and min(sh, sa) >= .4 and (not best or sh + sa > best[0]): best = (sh + sa, r['id'])
            if best: M[k] = best[1]; how[k] = 'en'
    return M, how, FS, MAP

CNT = '/var/lib/smartbet/apif_state.json'; DAY_MAX = 97      # δωρεάν: 100 ερωτήματα την ημέρα (μηδενίζουν τα μεσάνυχτα UTC)
OUTB = f'{WWW}/data/b365.json'; PRED = '/var/lib/smartbet/apif_pred.json'
def _st():
    """Κατάσταση: πόσα ερωτήματα έγιναν σήμερα (UTC) και αγώνας κουπονιού → αγώνας API."""
    S = load(CNT, {}) or {}; u = datetime.now(timezone.utc).date().isoformat()
    if S.get('u') != u: S = {**S, 'u': u, 'n': 0}
    return S
def ask(S, path):
    if S['n'] >= DAY_MAX: return {}, 'όριο ημέρας'
    S['n'] += 1; save(CNT, S); r = full(path); time.sleep(7); return r

def _b365(x):
    """Αποδόσεις bet365 ανά σημείο, με τα ίδια σύμβολα με το κουπόνι."""
    o = {}
    for bk in (x or {}).get('bookmakers') or []:
        if bk.get('id') != 8: continue
        for b in bk.get('bets') or []:
            v = {str(y.get('value')): y.get('odd') for y in b.get('values') or []}
            for name, ks in (('Match Winner', (('Home', '1'), ('Draw', 'Χ'), ('Away', '2'))), ('Double Chance', (('Home/Draw', '1Χ'), ('Draw/Away', 'Χ2'))),
                             ('Goals Over/Under', (('Over 2.5', 'Over 2.5'), ('Under 2.5', 'Under 2.5'))), ('Both Teams Score', (('Yes', 'GG'), ('No', 'NG')))):
                if b.get('name') != name: continue
                for a, k in ks:
                    try: q = float(v.get(a) or 0)
                    except ValueError: q = 0
                    if q > 1: o[k] = q
    return o

def _lines_ok(L): return any(v and len(v) > 3 and v[3] for v in (L or {}).values())
PROBE = f'{WWW}/data/apif_probe.json'
def probe(S, CP, ids, d='2026-12-27'):
    """ΠΡΟΣΩΡΙΝΟ (26/12, με έγκριση): μία φορά, έως 10 ερωτήματα, για να δούμε τι άλλο δίνει το API (απουσίες, βαθμολογία, στατιστικά). Δεν αλλάζει τίποτα στην εφαρμογή."""
    if os.path.exists(PROBE) or S['n'] + 10 > DAY_MAX: return
    M = [(m, ids[f"{d}|{m['c']}"]) for m in (CP.get(d) or {}).get('matches') or [] if ids.get(f"{d}|{m['c']}")]
    if len(M) < 6: return
    R = []; save(PROBE, {'start': S['n']}); left = [10]
    def cut(x, n=3):   # μικρό δείγμα: λίγα στοιχεία από κάθε λίστα, χωρίς εικόνες
        if isinstance(x, dict): return {k: cut(v, n) for k, v in x.items() if k not in ('logo', 'flag', 'photo')}
        return [cut(v, n) for v in x[:n]] if isinstance(x, list) else x
    def q(path, f=cut):
        if left[0] <= 0: return None
        left[0] -= 1; j, e = ask(S, path); r = j.get('response')
        R.append({'q': path, 'err': e, 'n': j.get('results'), 'pg': j.get('paging'), 'r': f(r) if r else None}); save(PROBE, {'n': S['n'], 'R': R, 'M': [[m['c'], m['l'], m['h'], m['a'], f_] for m, f_ in M]}); return r
    big = next((x for x in M if re.match(r'(ΑΓΓΛΙΑ: Πρέμιερ Λιγκ|ΙΤΑΛΙΑ: Σέριε Α|ΙΣΠΑΝΙΑ|ΓΕΡΜΑΝΙΑ|ΓΑΛΛΙΑ|ΠΟΡΤΟΓΑΛΙΑ: Πριμέιρα)', x[0]['l'])), M[0])
    small = next((x for x in reversed(M) if x[0]['l'] != big[0]['l']), M[-1])
    cnt = lambda r: {'ανά αγώνα': {str(k): sum(1 for x in r if (x.get('fixture') or {}).get('id') == k) for k in {(x.get('fixture') or {}).get('id') for x in r}},
                     'πρωταθλήματα': sorted({f"{x['league'].get('country')}: {x['league'].get('name')}" for x in r if x.get('league')}), 'δείγμα': cut(r)}
    q(f'/injuries?date={d}&timezone=Europe/Athens', cnt)
    q('/injuries?ids=' + '-'.join(str(f) for _, f in M[:20]), cnt)
    P = {}
    for x in (big, small): P[x[1]] = (q(f'/predictions?fixture={x[1]}') or [None])[0]
    p = P.get(big[1]) or P.get(small[1])
    if p:
        L, t = p['league'], p['teams']['home']['id']
        q(f"/standings?league={L['id']}&season={L['season']}")
        q(f"/teams/statistics?league={L['id']}&season={L['season']}&team={t}", lambda r: cut(r))
        r = q(f'/fixtures?team={t}&last=5')
        if not r: r = q(f"/fixtures?team={t}&season={L['season']}&from=2026-11-20&to=2026-12-25")
        if r: q('/fixtures?ids=' + '-'.join(str(x['fixture']['id']) for x in r[:5]), lambda r: [{'fixture': x['fixture']['id'], 'lg': x['league']['name'], 'stats': [[s['team']['name'], s['statistics']] for s in x.get('statistics') or []], 'lineups': len(x.get('lineups') or []), 'events': len(x.get('events') or [])} for x in r])
    l2 = (P.get(small[1]) or {}).get('league')
    if l2: q(f"/leagues?id={l2['id']}&season={l2['season']}")
    print('apif δοκιμή: τέλος', S['n'])

def feed():
    """Τα 100 ερωτήματα της ημέρας (24/12), σήμερα και αύριο. Σειρά: αποδόσεις για τα σημερινά ✅, στοιχεία για το AI για όλους τους σημερινούς,
    ανανέωση αποδόσεων κοντά στην έναρξη (μέρες με λίγα ✅), και με ό,τι περισσεύει τα αυριανά: πρώτα στοιχεία για το AI, μετά αποδόσεις.
    Έτσι μια μέρα με λίγους αγώνες (Παρασκευή) ετοιμάζει τη μεγάλη (Σάββατο). Μεγάλη μέρα: οι αποδόσεις έρχονται ανά σελίδα (10 αγώνες το ερώτημα)."""
    if not key() or not LOCK.acquire(blocking=False): return
    try:
        import fscollect as F
        now = F.ath_now().replace(tzinfo=None); D = [(now.date() + timedelta(days=i)).isoformat() for i in (0, 1)]; S = _st()
        CP = (load(f'{WWW}/data/cpl.json', {}) or {}).get('coupons') or {}; AI = load(f'{WWW}/data/ai.json', {}) or {}
        O = {d: v for d, v in (load(OUTB, {}) or {}).items() if d >= D[0]}; old = lambda X: {k: v for k, v in (X or {}).items() if k[:10] >= D[0]}
        ids, P = old(S.get('ids')), old(load(PRED, {})); Q = now.strftime('%Y-%m-%dT%H:%M')
        ko = lambda d, m: (datetime.fromisoformat(f"{d}T{m['t']}:00") - now).total_seconds() / 3600
        todo, OK = [], {d: 0 for d in D}
        for d in D:
            SB = (load(f'{WWW}/data/sb_{d}.json', {}) or {}).get('m') or {}
            for m in (CP.get(d) or {}).get('matches') or []:
                c, k = str(m['c']), f"{d}|{m['c']}"
                if m.get('xc'):   # πήρε κωδικό κουπονιού: ό,τι ξέραμε με τον παλιό περνάει στον νέο
                    x = f"{d}|{m['xc']}"
                    for X in (ids, P):
                        if x in X and k not in X: X[k] = X.pop(x)
                    if str(m['xc']) in O.get(d, {}) and c not in O[d]: O[d][c] = O[d].pop(str(m['xc']))
                if ko(d, m) <= 0.05: continue
                e = ((AI.get(d) or {}).get(c)) or {}; ok = _lines_ok((SB.get(c) or {}).get('L')); any_ok = ok or any(v[2] for v in (e.get('L') or {}).values())
                OK[d] += any_ok; todo.append((d, m, k, ok, any_ok))
        W = []
        for d, m, k, ok, any_ok in todo:
            t0 = d == D[0]; e = (O.get(d) or {}).get(str(m['c'])); so = (not ok, bool(m.get('xo')), 'Κύπελλο' in m.get('l', ''), m['t'])
            if any_ok and e is None: W.append(((0 if OK[d] <= 12 else 2) if t0 else 5, so, 'o', d, m, k))
            elif any_ok and t0 and OK[d] <= 8 and ko(d, m) <= 2.5 and (now - datetime.fromisoformat(e['q'])).total_seconds() > 9000: W.append((3, so, 'o', d, m, k))
            if k not in P or P[k].get('nf'): W.append((1 if t0 else 4, so, 'p', d, m, k))
        try: probe(S, CP, ids)
        except Exception as e: print('apif δοκιμή', type(e).__name__, e)
        if not W: return
        T = S.setdefault('fx', {})
        for d in sorted({w[3] for w in W if w[5] not in ids}):   # πρόγραμμα της μέρας: το πολύ κάθε 8 ώρες
            if time.time() - T.get(d, 0) < 8 * 3600: continue
            j, e = ask(S, f'/fixtures?date={d}&timezone=Europe/Athens'); r = j.get('response')
            if e or not r: print('apif πρόγραμμα', d, e); continue
            T[d] = time.time(); TM = lambda x: (x['fixture'].get('date') or '')[11:16]
            rows = [{'id': x['fixture']['id'], 'h': x['teams']['home']['name'], 'a': x['teams']['away']['name'], 't': TM(x)} for x in r]
            M = _match({d: CP[d]}, {d: rows})[0]; TT = {x['id']: x['t'] for x in rows}
            for m in CP[d]['matches']:   # μόνο με ίδια ώρα: ποτέ στοιχεία άλλου αγώνα
                k = f"{d}|{m['c']}"; f = M.get(k)
                if f and TT.get(f) == m['t']: ids[k] = f; P.pop(k, None) if (P.get(k) or {}).get('nf') else None
                elif k not in ids and k not in P: P[k] = {'nf': 1, 'q': Q}   # δεν υπάρχει στην υπηρεσία
        S['ids'] = ids; S['fx'] = {d: v for d, v in T.items() if d >= D[0]}; save(CNT, S); save(PRED, P); n = [0, 0]
        def put(d, c, x):
            up = (x or {}).get('update')
            if up: up = (datetime.fromisoformat(up).astimezone(timezone.utc) + timedelta(seconds=round((now - datetime.now(timezone.utc).replace(tzinfo=None)).total_seconds() / 900) * 900)).strftime('%Y-%m-%dT%H:%M')
            O.setdefault(d, {})[c] = {'o': _b365(x), 'at': up or None, 'q': Q}; n[0] += 1
        tried = set()
        for pr, so, kind, d, m, k in sorted(W, key=lambda w: w[:2]):
            f = ids.get(k)
            if not f or (kind == 'o' and pr != 3 and str(m['c']) in O.get(d, {})): continue
            if pr >= 4 and S['n'] >= DAY_MAX - 3: break   # λίγα μένουν για αγώνες που προστίθενται μέσα στη μέρα
            if kind == 'p':
                j, e = ask(S, f'/predictions?fixture={f}')
                if e: print('apif στοιχεία', k, e); break
                r = j.get('response'); txt, g = facts(r[0], m['h'], m['a']) if r else ('', [0, 0])
                P[k] = {'txt': txt, 'n': g, 'q': Q}; save(PRED, P); n[1] += 1; continue
            L = {ids[w[5]]: str(w[4]['c']) for w in W if w[2] == 'o' and w[3] == d and w[5] in ids and str(w[4]['c']) not in O.get(d, {})}
            if len(L) > 12 and d not in tried:   # πολλά ✅: ολόκληρες σελίδες της μέρας, αν βγαίνει φθηνότερα
                pg, tot = 1, 1; tried.add(d); full_ok = True
                while pg <= tot:
                    j, e = ask(S, f'/odds?date={d}&bookmaker=8&timezone=Europe/Athens&page={pg}')
                    if e: print('apif σελίδα', d, pg, e); full_ok = False; break
                    tot = int((j.get('paging') or {}).get('total') or 1)
                    for x in j.get('response') or []:
                        c = L.pop(x['fixture']['id'], None)
                        if c: put(d, c, x)
                    save(OUTB, O)
                    if not L: break
                    if tot - pg > len(L): full_ok = False; break   # μένουν λίγοι: ένας-ένας
                    pg += 1
                if full_ok:
                    for c in L.values(): put(d, c, None)   # η bet365 δεν τους έχει
                    save(OUTB, O); continue
                if str(m['c']) in O.get(d, {}): continue
            j, e = ask(S, f'/odds?fixture={f}&bookmaker=8')
            if e: print('apif αποδόσεις', k, e); break
            put(d, str(m['c']), (j.get('response') or [None])[0]); save(OUTB, O)
        save(OUTB, O); print('apif: αποδόσεις', n[0], '· στοιχεία AI', n[1], '· ερωτήματα σήμερα', S['n'])
    finally: LOCK.release()

def source(d, m):
    """Στοιχεία για το AI: ('ok', κείμενο) · ('na', λόγος) όταν δεν φτάνουν · (None, None) αν δεν έχουν έρθει ακόμη."""
    P = load(PRED, {}) or {}; p = P.get(f"{d}|{m['c']}") or (P.get(f"{d}|{m['xc']}") if m.get('xc') else None)
    if not p: return None, None
    if p.get('nf') or not p.get('txt'): return 'na', 'Δεν βρέθηκαν στοιχεία για αυτόν τον αγώνα.'
    g = min(p['n'])
    if g < MIN_G: return 'na', 'Δεν υπάρχουν αρκετά στοιχεία: ' + ('μία ομάδα δεν έχει παίξει ακόμη' if g == 0 else f"μία ομάδα έχει παίξει μόνο {g} {'αγώνα' if g == 1 else 'αγώνες'}") + ' σε αυτή τη διοργάνωση φέτος.'
    return 'ok', f"Αγώνας: {m['h']} (γηπεδούχος) – {m['a']} (φιλοξενούμενη), {m['l']}, {d} ώρα {m['t']}.\n{p['txt']}"

# ---- Γνώμη AI: μόνο με στοιχεία από εδώ ----
MIN_G = 6   # λιγότεροι από 6 αγώνες στη διοργάνωση για μία ομάδα = «δεν έχω γνώμη»
def facts(p, h, a):
    """Κείμενο για το AI από το /predictions: μόνο μετρημένα στοιχεία. Οι δικές τους προβλέψεις (percent, advice) ΔΕΝ δίνονται."""
    L, n = [], []
    for side, nm in (('home', h), ('away', a)):
        T = (p.get('teams') or {}).get(side) or {}; G = T.get('league') or {}; F = G.get('fixtures') or {}
        f = lambda k, w='total': ((F.get(k) or {}).get(w)) or 0
        n.append(f('played')); vs = 'home' if side == 'home' else 'away'; gr = 'εντός' if side == 'home' else 'εκτός'
        av = lambda k, w: (((G.get('goals') or {}).get(k) or {}).get('average') or {}).get(w)
        form = (G.get('form') or '')[-8:].translate(str.maketrans('WDL', 'ΝΙΗ'))
        cs, fs = G.get('clean_sheet') or {}, G.get('failed_to_score') or {}
        L += [f"{nm}, σε αυτή τη διοργάνωση φέτος: {f('played')} αγώνες, {f('wins')} νίκες, {f('draws')} ισοπαλίες, {f('loses')} ήττες, γκολ ανά αγώνα {av('for', 'total')} υπέρ και {av('against', 'total')} κατά, χωρίς να δεχτεί γκολ σε {cs.get('total')}, χωρίς να βάλει γκολ σε {fs.get('total')}.",
              f"  Μόνο {gr}: {f('played', vs)} αγώνες, {f('wins', vs)} νίκες, {f('draws', vs)} ισοπαλίες, {f('loses', vs)} ήττες, γκολ {av('for', vs)} υπέρ και {av('against', vs)} κατά, χωρίς να δεχτεί γκολ σε {cs.get(vs)}, χωρίς να βάλει σε {fs.get(vs)}.",
              f"  Τελευταίοι αγώνες (πιο πρόσφατος δεξιά): {form or 'άγνωστο'}."]
        l5 = ((T.get('last_5') or {}).get('goals') or {})
        if l5: L.append(f"  Τελευταίοι 5: γκολ {(l5.get('for') or {}).get('total')} υπέρ, {(l5.get('against') or {}).get('total')} κατά.")
    H = sorted((x for x in p.get('h2h') or [] if (x.get('goals') or {}).get('home') is not None), key=lambda x: x['fixture']['date'], reverse=True)[:8]
    hid = ((p.get('teams') or {}).get('home') or {}).get('id')
    L.append('Μεταξύ τους (πιο πρόσφατο πρώτο):' + ('' if H else ' κανένας αγώνας'))
    for x in H:
        g = (x.get('score') or {}).get('fulltime') or x['goals']; y = x['teams']['home']['id'] == hid
        L.append(f"  {x['fixture']['date'][8:10]}/{x['fixture']['date'][5:7]}/{x['fixture']['date'][:4]} {h if y else a} – {a if y else h} {g.get('home')}-{g.get('away')} ({x['league'].get('name')})")
    return '\n'.join(L), n

