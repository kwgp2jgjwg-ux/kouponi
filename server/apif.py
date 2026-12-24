"""Δοκιμή υπηρεσίας στοιχείων (API-Football), 24/12: ΜΟΝΟ σύγκριση, δεν αλλάζει τίποτα στην εφαρμογή.
Το κλειδί το βάζει ο διαχειριστής από τη σελίδα «Κωδικοί πρόσβασης», μένει μόνο στο KEY (0600) και δεν επιστρέφεται ποτέ.
Γράφει data/apif.json: πόσους αγώνες του κουπονιού έχει, τι στοιχεία δίνει και αν συμφωνούν τα σκορ."""
import json, os, re, sys, time, urllib.request, urllib.error, threading
from datetime import datetime, timedelta
from difflib import SequenceMatcher
WWW = '/var/www/smartbet'; KEY = '/var/lib/smartbet/apif.key'; OUT = f'{WWW}/data/apif.json'
API = 'https://v3.football.api-sports.io'
VER = 1          # νέα τιμή = ξανατρέχει η σύγκριση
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

def get(path, k=None):
    """(response, errors). Η υπηρεσία γράφει τα λάθη μέσα στην απάντηση, με κωδικό 200."""
    req = urllib.request.Request(API + path, headers={'x-apisports-key': k or key(), 'Accept': 'application/json', 'User-Agent': 'SmartBet/1.0'})
    try: j = json.loads(urllib.request.urlopen(req, timeout=40).read().decode('utf-8'))
    except urllib.error.HTTPError as e: return None, f'HTTP {e.code}'
    except Exception as e: return None, type(e).__name__
    er = j.get('errors')
    return j.get('response'), (json.dumps(er, ensure_ascii=False)[:300] if er else '')

def save_key(b):
    if b.get('status'): return 200, {'set': bool(key()), 'rep': bool(load(OUT))}
    new = str(b.get('key', '')).strip()
    if not re.fullmatch(r'[A-Za-z0-9]{20,80}', new): return 400, {'err': 'Δεν μοιάζει με κλειδί. Αντέγραψέ το ολόκληρο, χωρίς κενά.'}
    r, er = get('/status', new)
    if er and re.search(r'token|key|HTTP 40[13]', er, re.I): return 400, {'err': 'Η υπηρεσία δεν δέχτηκε το κλειδί. Έλεγξε ότι το αντέγραψες ολόκληρο.'}
    if er or not isinstance(r, dict): return 502, {'err': 'Η υπηρεσία δεν απάντησε τώρα. Δοκίμασε ξανά σε λίγο.'}
    fd = os.open(KEY + '.tmp', os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f: f.write(new)
    os.replace(KEY + '.tmp', KEY)
    threading.Thread(target=run, args=(True,), daemon=True).start()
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

def run(force=False):
    if not key() or not LOCK.acquire(blocking=False): return
    try:
        old = load(OUT, {}) or {}
        if not force and old.get('v') == VER: return
        import fscollect as F
        now = F.ath_now().replace(tzinfo=None); t0 = now.date(); ER = {}
        st, _ = get('/status'); st = st if isinstance(st, dict) else {}
        plan = {'plan': (st.get('subscription') or {}).get('plan'), 'limit': (st.get('requests') or {}).get('limit_day')}   # τίποτα προσωπικό
        LG, e = get('/leagues?current=true'); time.sleep(7)
        if e: ER['leagues'] = e
        COV = {}
        for x in LG or []:
            s = next((y for y in x.get('seasons') or [] if y.get('current')), None)
            if s: c = s.get('coverage') or {}; COV[x['league']['id']] = {**{a: v for a, v in c.items() if a != 'fixtures'}, **(c.get('fixtures') or {})}
        CP = (load(f'{WWW}/data/cpl.json', {}) or {}).get('coupons') or {}
        days, info, used = {}, {}, []
        for i in range(-1, 7):
            d = (t0 + timedelta(days=i)).isoformat()
            r, e = get(f'/fixtures?date={d}&timezone=Europe/Athens'); time.sleep(7)
            if e: ER[d] = e
            if not r: continue
            used.append(d); days[d] = []
            for x in r:
                f = x['fixture']; T = x['teams']; g = (x.get('score') or {}).get('fulltime') or {}
                days[d].append({'id': f['id'], 'h': T['home']['name'], 'a': T['away']['name'], 't': (f.get('date') or '')[11:16]})
                info[f['id']] = {'lg': f"{x['league'].get('country')}: {x['league'].get('name')}", 'lid': x['league']['id'], 'st': f['status']['short'], 's': [g.get('home'), g.get('away')], 'h': T['home']['name'], 'a': T['away']['name'], 't': (f.get('date') or '')[11:16]}
        C = {d: CP[d] for d in used if CP.get(d)}
        M, how, FS, MAP = _match(C, days)
        out = {'v': VER, 'at': now.strftime('%Y-%m-%dT%H:%M'), 'plan': plan, 'err': ER, 'days': {}, 'miss': [], 'pairs': [], 'score': {'same': 0, 'diff': []}, 'cov': {}}
        LV = load(f'{WWW}/live.json', {}) or {}
        for d, c in C.items():
            ms = c.get('matches') or []; ok = 0
            for m in ms:
                k = f"{d}|{m['c']}"; x = info.get(M.get(k))
                if not x:
                    fr = FS.get(MAP.get(k)) or {}
                    out['miss'].append([k, m['t'], m['h'], m['a'], m['l'], fr.get('h'), fr.get('a'), [f"{r['h']} - {r['a']} ({info[r['id']]['lg']})" for r in days[d] if r['t'] == m['t']][:25]]); continue
                ok += 1; out['pairs'].append([k, m['t'], m['h'], m['a'], x['t'], x['h'], x['a'], x['lg'], how[k]])
                L = out['cov'].setdefault(x['lg'], {'n': 0, **(COV.get(x['lid']) or {'?': 1})}); L['n'] += 1
                fr = FS.get(MAP.get(k)) or ((LV.get('cp') or {}).get(d) or {}).get(str(m['c'])) or {}
                if x['st'] in ('FT', 'AET', 'PEN') and fr.get('st') == 'fin' and fr.get('hg') is not None:
                    if x['s'] == [fr['hg'], fr['ag']]: out['score']['same'] += 1
                    else: out['score']['diff'].append([k, m['h'], m['a'], x['s'], [fr['hg'], fr['ag']], x['st']])
            out['days'][d] = [len(ms), ok, len(days[d])]
        # τι δίνει στην πράξη: ένας τελειωμένος αγώνας ανά διοργάνωση (έως 12)
        out['real'] = []; seen = set()
        for k, mid in M.items():
            x = info[mid]
            if x['st'] not in ('FT', 'AET', 'PEN') or x['lg'] in seen or len(seen) >= 12: continue
            seen.add(x['lg']); r, e = get(f'/fixtures?id={mid}'); time.sleep(7)
            if e or not r: out['real'].append([x['lg'], e or 'κενό']); continue
            out['real'].append([x['lg'], {a: len(r[0].get(a) or []) for a in ('events', 'lineups', 'statistics', 'players')}])
        r, e = get(f'/injuries?date={t0.isoformat()}&timezone=Europe/Athens'); ids = {x['fixture']['id'] for x in r or []}
        out['inj'] = {'err': e, 'n': len(r or []), 'cp': sum(1 for k, v in M.items() if k[:10] == t0.isoformat() and v in ids)}
        save(OUT, out); print('apif ok', out['days'])
    except Exception as e:
        import traceback; traceback.print_exc()
        save(OUT, {'v': VER, 'fail': f'{type(e).__name__}: {e}'[:300]})
    finally: LOCK.release()

# ---- Δοκιμή (24/12): γνώμη AI ΜΟΝΟ με στοιχεία του API. Γράφει data/apif_ai.json για έλεγχο· δεν φαίνεται στην εφαρμογή. ----
OUT3 = f'{WWW}/data/apif_ai.json'; VER3 = 1; MIN_G = 6   # λιγότεροι από 6 αγώνες στη διοργάνωση για μία ομάδα = «δεν έχω γνώμη»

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

API_PROMPT = """Τα στοιχεία που παίρνεις είναι μετρημένα (σεζόν, εντός/εκτός, φόρμα, γκολ, μεταξύ τους αγώνες). Λίστα απουσιών και βαθμολογία ΔΕΝ σου δίνονται: ψάξε τες.
Βγάλε δική σου, ανεξάρτητη εκτίμηση."""

def trial(call, lines, prompt, tool):
    if not key() or (load(OUT3, {}) or {}).get('v') == VER3 or not LOCK.acquire(blocking=False): return
    try:
        import fscollect as F
        now = F.ath_now().replace(tzinfo=None); d = now.date().isoformat(); hm = (now + timedelta(minutes=5)).strftime('%H:%M')
        out = {'v': VER3, 'at': now.strftime('%Y-%m-%dT%H:%M'), 'probe': {}, 'm': []}; save(OUT3, out); P = out['probe']
        # μπορούμε να πάμε πιο πέρα από αύριο με το δωρεάν;
        r, e = get('/odds/mapping'); time.sleep(7); d2 = (now.date() + timedelta(days=2)).isoformat()
        ds = {}
        for x in r or []: ds.setdefault((x['fixture'].get('date') or '')[:10], []).append(x['fixture']['id'])
        P['mapping'] = [e, len(r or []), {k: len(v) for k, v in sorted(ds.items())}]
        ids = ds.get(d2) or next((v for k, v in sorted(ds.items()) if k > d2), [])
        if ids:
            for nm, q in (('ids', '/fixtures?ids=' + '-'.join(map(str, ids[:20]))), ('pred', f'/predictions?fixture={ids[0]}'), ('odds', f'/odds?fixture={ids[0]}&bookmaker=8')):
                r, e = get(q); time.sleep(7); P[nm] = [e, len(r or []), [f"{x['fixture']['date'][:16]} {x['teams']['home']['name']} - {x['teams']['away']['name']}" for x in (r or [])[:4]] if nm == 'ids' else bool(r)]
        CP = ((load(f'{WWW}/data/cpl.json', {}) or {}).get('coupons') or {}).get(d) or {}
        SB = (load(f'{WWW}/data/sb_{d}.json', {}) or {}).get('m') or {}; OLD = (load(f'{WWW}/data/ai.json', {}) or {}).get(d) or {}
        r, e = get(f'/fixtures?date={d}&timezone=Europe/Athens'); time.sleep(7); P['fixtures'] = e
        rows = [{'id': x['fixture']['id'], 'h': x['teams']['home']['name'], 'a': x['teams']['away']['name'], 't': (x['fixture'].get('date') or '')[11:16], 'hid': x['teams']['home']['id']} for x in r or []]
        M, _, _, _ = _match({d: CP}, {d: rows}); R = {x['id']: x for x in rows}
        ms = sorted((m for m in CP.get('matches') or [] if m['t'] > hm and M.get(f"{d}|{m['c']}")), key=lambda m: m['t'])
        if ms:
            r, e = get(f"/fixtures?team={R[M[d + '|' + str(ms[0]['c'])]]['hid']}&last=10"); time.sleep(7); P['last'] = [e, len(r or [])]
        for m in ms[:18]:
            c = str(m['c']); r, e = get(f"/predictions?fixture={M[d + '|' + c]}"); time.sleep(7)
            x = {'c': m['c'], 't': m['t'], 'h': m['h'], 'a': m['a'], 'l': m['l'], 'sb': (SB.get(c) or {}).get('L'), 'p': (SB.get(c) or {}).get('p'), 'old': (OLD.get(c) or {}).get('L')}
            out['m'].append(x)
            if e or not r: x['err'] = e or 'κενό'; save(OUT3, out); continue
            txt, n = facts(r[0], m['h'], m['a']); x['n'] = n
            if min(n) < MIN_G: x['na'] = 1; save(OUT3, out); continue
            j, er = call(prompt + '\n' + API_PROMPT, f"Αγώνας: {m['h']} (γηπεδούχος) – {m['a']} (φιλοξενούμενη), {m['l']}, {d} ώρα {m['t']}.\n{txt}", tool, 2500, 3)
            if er: x['err'] = er
            else: x['L'] = lines(d, c, j); x['why'] = str(j.get('why') or '')[:400]
            if c == str(ms[0]['c']) or len(out['m']) == 3: x['txt'] = txt
            save(OUT3, out)
        out['done'] = 1; save(OUT3, out); print('apif trial ok')
    except Exception as e:
        import traceback; traceback.print_exc(); o = load(OUT3, {}) or {}; o['fail'] = f'{type(e).__name__}: {e}'[:300]; save(OUT3, o)
    finally: LOCK.release()
