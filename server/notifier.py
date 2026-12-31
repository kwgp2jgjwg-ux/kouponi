#!/usr/bin/env python3
"""SmartBet – ειδοποιήσεις push (μόλις αλλάξει το live.json). Διαβάζει τα ζωντανά σκορ (live.json: Flashscore, και Agones για αγώνες που δεν είναι στο Flashscore) και στέλνει σε κάθε
κινητό ό,τι έχει επιλέξει: γκολ στους αγώνες των δελτίων του, δελτίο που κερδίζει live, τελικό δελτίου,
γκολ/έναρξη/τελικό των ομάδων που ακολουθεί. Οι συνδρομές μένουν εκτός του φακέλου του site (/var/lib/smartbet)."""
import json, os, re, time, unicodedata
from pywebpush import webpush, WebPushException

WWW = '/var/www/smartbet'
LIB = '/var/lib/smartbet'
SUBS, STATE, KEY = f'{LIB}/subs.json', f'{LIB}/notify_state.json', f'{LIB}/vapid_private.pem'

OFF_T = {'post': 'Αναβολή', 'canc': 'Ακύρωση', 'abn': 'Διακοπή'}   # αγώνες που δεν παίχτηκαν/δεν ολοκληρώθηκαν

def nrm(s):
    s = ''.join(c for c in unicodedata.normalize('NFD', str(s or '')) if not unicodedata.combining(c)).lower().replace('ς', 'σ')
    return re.sub(r'[^a-z0-9α-ω]+', ' ', s).strip()

def load(p, d=None):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return d

def save(p, v):
    json.dump(v, open(p + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False); os.replace(p + '.tmp', p)

def settle(k, h, a):
    t = h + a; R = '1' if h > a else '2' if h < a else 'Χ'
    M = {'1': R == '1', 'Χ': R == 'Χ', '2': R == '2', '1Χ': R != '2', 'Χ2': R != '1', '12': R != 'Χ',
         'Over 1.5': t > 1, 'Under 1.5': t < 2, 'Over 2.5': t > 2, 'Under 2.5': t < 3, 'Over 3.5': t > 3, 'Under 3.5': t < 4,
         'GG': h > 0 and a > 0, 'NG': not (h > 0 and a > 0), 'Γκολ 0-1': t <= 1, 'Γκολ 2-3': 2 <= t <= 3, 'Γκολ 4-6': 4 <= t <= 6, 'Γκολ 7+': t >= 7}
    return M.get(k)

def early(k, r):
    """Over και Γκολ-Γκολ κερδίζουν μόλις πιαστούν, πριν τη λήξη (31/12). Μόνο μέχρι το 90΄: τα γκολ της παράτασης δεν μετράνε."""
    if r.get('st') not in ('live', 'ht') or r.get('hg') is None: return False
    m = re.match(r'\d+', str(r.get('min') or ''))
    return (not m or int(m.group()) <= 90) and (k.startswith('Over ') or k in ('GG', 'Γκολ 7+')) and settle(k, r['hg'], r.get('ag') or 0) is True

RESV = re.compile(r"( (β|b|ii|ιι|νεοι|u\d\d|υ\d\d)$)|(^(jong|γιονγκ) )")
def isfavt(name, favs):
    """Ομάδα που ακολουθεί ο χρήστης: ίδιο όνομα, ή «Σπόρτινγκ» = «Σπόρτινγκ Λισαβόνας» (όχι όμως η Β' ομάδα)."""
    x = nrm(name)
    if not x: return False
    if x in favs: return True
    if RESV.search(x): return False
    return any(min(len(f), len(x)) > 4 and (x.startswith(f + ' ') or f.startswith(x + ' ')) for f in favs)

SENT = []; SUBSUM = []
def meta_write():
    json.dump({'at': time.strftime('%Y-%m-%dT%H:%M:%S'), 'subs': SUBSUM, 'sent': SENT}, open(f'{WWW}/notify_meta.json.tmp', 'w', encoding='utf-8'), ensure_ascii=False)
    os.replace(f'{WWW}/notify_meta.json.tmp', f'{WWW}/notify_meta.json')   # οι τελευταίες αποστολές (χωρίς στοιχεία συσκευών), για έλεγχο στο notify_meta.json
def send(sub, title, body, tag, dead, url=None):
    # Urgency: high → η Google/Apple τις παραδίδουν αμέσως και όταν το κινητό είναι αφημένο (Doze), όχι στο επόμενο «ξύπνημα»
    res = 'ok'
    try:
        webpush(subscription_info=sub['sub'], data=json.dumps({'title': title, 'body': body, 'tag': tag, **({'url': url} if url else {})}, ensure_ascii=False),
                vapid_private_key=KEY, vapid_claims={'sub': 'mailto:smartbet@users.noreply.github.com'}, ttl=1800,
                headers={'Urgency': 'high'})
    except WebPushException as e:
        res = f'err {e.response.status_code if e.response is not None else "?"}'
        if e.response is not None and e.response.status_code in (404, 410): dead.add(sub['id'])
    except Exception as e:
        res = 'err'; print('push', e)
    SENT.append({'at': time.strftime('%Y-%m-%dT%H:%M:%S'), 't': title, 'b': body[:60], 'r': res})
    del SENT[:-30]
    try:
        meta_write()
    except Exception: pass

def loop():
    live = load(f'{WWW}/live.json', {}) or {}
    MAP = load(f'{WWW}/fsd/map.json', {}) or {}
    CP = (load(f'{WWW}/data/cpl.json', {}) or {}).get('coupons') or {}
    subs = load(SUBS, {}) or {}
    try:   # περίληψη συνδρομών για έλεγχο (χωρίς στοιχεία συσκευών): πόσες ομάδες, ποιοι αγώνες δελτίων, πότε συγχρόνισαν
        now_ = int(time.time()); SUBSUM[:] = [{'id': k[:6], 'favs': len(v.get('favs') or []), 'watch': sorted({f"{w['d'][5:]}|{w['c']}" for w in v.get('watch') or []})[-40:],
                                               'follow': len(v.get('follow') or []), 'prefs': v.get('prefs'), 'sync_min': (now_ - int(v.get('at') or 0)) // 60} for k, v in subs.items()]
        if not getattr(meta_write, 'last', 0) or now_ - meta_write.last > 60: meta_write.last = now_; meta_write()
    except Exception as e: print('meta', e)
    st = load(STATE, {}) or {}
    first = not st
    rows = {}
    for d, L in (live.get('days') or {}).items():
        for r in L: rows[r['id']] = (d, r)
    # Futbol24: κύρια πηγή σκορ· το Flashscore μόνο όταν το Futbol24 δεν δουλεύει ή δεν έχει τον αγώνα
    # αγώνες κουπονιού χωρίς Flashscore: κλειδί 'cp:ημέρα|κωδικός', Futbol24 πρώτα και Agones εφεδρεία
    AGU = {}
    for d in CP:
        for c, a in ((load(f'{WWW}/data/sb_{d}.json', {}) or {}).get('m') or {}).items():
            if a.get('agu'): AGU[f'{d}|{c}'] = a['agu']
    F24 = load(f'{WWW}/f24.json', {}) or {}
    FM, FFS = F24.get('m') or {}, F24.get('fs') or {}
    CPK = {}
    try:
        import f24 as F24M
        ok = F24M.fresh(F24)
        for mid, (d, r) in list(rows.items()): rows[mid] = (d, F24M.merge(r, FM.get(FFS.get(mid)), ok))
        for key, r in F24M.cp_rows(live, F24, CP, MAP, AGU).items():
            CPK[key] = r['id']; rows[r['id']] = (key.split('|')[0], {'h': '', 'a': '', **r})
    except Exception as e: print('f24 overlay', e)
    rid = lambda d, c: MAP.get(f'{d}|{c}') or CPK.get(f'{d}|{c}')
    # αλλαγές από τον προηγούμενο γύρο
    ev = {}   # mid -> λίστα γεγονότων
    cur = {}
    hist = st.get('hist') or {}   # ιστορικό σκορ ανά αγώνα (για την «ανατροπή»)
    for mid, (d, r) in rows.items():
        s = [r.get('hg'), r.get('ag'), r.get('st')]; cur[mid] = s
        o = st.get('m', {}).get(mid)
        if first or o is None: continue
        if r.get('st') in ('live', 'ht', 'fin') and o[2] == 'sched': ev.setdefault(mid, []).append('start')
        if r.get('st') in OFF_T and o[2] not in OFF_T: ev.setdefault(mid, []).append('off')   # αναβολή / ακύρωση / διακοπή
        if s[0] is not None and o[0] is not None and (s[0], s[1]) != (o[0], o[1]) and (s[0] or 0) + (s[1] or 0) > (o[0] or 0) + (o[1] or 0): ev.setdefault(mid, []).append('goal')
        if 'goal' in ev.get(mid, []):
            try:   # καταγραφή: πότε το είδαμε και από ποια πηγή (για τη μέτρηση ταχύτητας)
                GL = load(f'{WWW}/goal_log.json', []) or []
                GL.append({'mid': mid, 'sc': f"{s[0]}-{s[1]}", 'min': r.get('min'), 'src': r.get('src') or 'fs', 'at': __import__('f24').ath(__import__('datetime').datetime.now(__import__('datetime').timezone.utc)).strftime('%H:%M:%S')})
                save(f'{WWW}/goal_log.json', GL[-60:])
            except Exception as e: print('goal_log', e)
        if s[0] is not None and o[0] is not None and (s[0] or 0) + (s[1] or 0) < (o[0] or 0) + (o[1] or 0): ev.setdefault(mid, []).append('void')   # ακυρωμένο γκολ (VAR)
        if r.get('st') == 'fin' and o[2] != 'fin': ev.setdefault(mid, []).append('fin')
        if r.get('st') == 'ht' and o[2] == 'live': ev.setdefault(mid, []).append('ht')
        # 🔥 ανατροπή: η ομάδα που έχανε ισοφαρίζει (=) ή, αφού έχανε κάποια στιγμή, περνά μπροστά (>)
        if s[0] is not None:
            HS = [x for x in (hist.get(mid) or []) if x[0] is not None] or ([o[:2]] if o[0] is not None else [])
            sg = lambda x: (x > 0) - (x < 0)
            if 'goal' in ev.get(mid, []):
                before, after = sg((o[0] or 0) - (o[1] or 0)), sg(s[0] - s[1])
                trailed = {-sg(x[0] - x[1]) for x in HS if x[0] != x[1]}   # 1 = γηπεδούχος έχανε κάποτε, -1 = φιλοξενούμενος
                if after == 0 and before != 0: ev[mid].append('turn=')
                elif after != 0 and after != before and after in trailed: ev[mid].append('turn>')
                HS = HS + [s[:2]]
            elif 'void' in ev.get(mid, []): HS = [x for x in HS if x[0] + x[1] <= s[0] + s[1]] or [s[:2]]
            elif not HS: HS = [s[:2]]
            hist[mid] = HS[-20:]
    team = {}   # mid -> (Ελληνικά ονόματα από το κουπόνι)
    for key, mid in list(MAP.items()) + list(CPK.items()):
        d, c = key.split('|')
        m = next((x for x in (CP.get(d) or {}).get('matches') or [] if str(x['c']) == c), None)
        if m: team[mid] = (m['h'], m['a'], d, int(c))
    dead = set(); sst = st.get('slip', {}); ew0 = st.get('ew') or {}; EW = {}   # EW: πότε πρωτοφάνηκε κερδισμένο πριν τη λήξη
    for sid, sub in subs.items():
        pr = sub.get('prefs') or {}
        favs = {nrm(x) for x in sub.get('favs') or []}
        watch = sub.get('watch') or []
        mids = {}
        for w in watch: mids.setdefault(rid(w['d'], w['c']), []).append(w)
        fol = {}   # 🔔 αγώνες που παρακολουθεί, με τις ειδοποιήσεις που διάλεξε
        for f in sub.get('follow') or []:
            m_ = rid(f['d'], f['c'])
            if m_: fol[m_] = set(f.get('ev') or [])
        for mid, E in ev.items():
            d, r = rows[mid]; h, a = (team.get(mid) or (r['h'], r['a']))[:2]
            if not h: continue
            sc = f"{h} {r.get('hg')}-{r.get('ag')} {a}"; mn = f" ({str(r.get('min')).rstrip(chr(39)+'′')}′)" if r.get('st') == 'live' and r.get('min') else ''
            inslip = mid in mids; isfav = isfavt(h, favs) or isfavt(a, favs)
            F = fol.get(mid)
            if F is not None:   # ο χρήστης διάλεξε ο ίδιος τι θέλει για αυτόν τον αγώνα: μόνο αυτά, μία ειδοποίηση ανά γεγονός
                extra = ''
                if inslip and ('goal' in E or 'void' in E):
                    ok = [settle(w['k'], r['hg'], r['ag']) for w in mids[mid]]
                    extra = ' · ' + ', '.join(f"{w['k']} {'✔' if o else '✖'}" for w, o in zip(mids[mid], ok) if o is not None)
                turn = next((x for x in E if x.startswith('turn')), None)
                if turn and 'turn' in F: send(sub, '🔥 Ισοφάριση!' if turn == 'turn=' else '🔥 Ανατροπή!', sc + mn + extra, f'g{mid}', dead)
                elif 'goal' in E and 'goal' in F: send(sub, '⚽ Γκολ', sc + mn + extra, f'g{mid}', dead)
                elif 'void' in E and 'goal' in F: send(sub, '❌ Ακυρώθηκε γκολ', f'Το σκορ γύρισε: {sc}{mn}{extra}', f'g{mid}', dead)
                if 'start' in E and 'start' in F: send(sub, '▶ Ξεκίνησε', f'{h} – {a}', f's{mid}', dead)
                if 'off' in E: send(sub, '⛔ ' + OFF_T[r['st']], f'{h} – {a}', f'o{mid}', dead)
                if 'ht' in E and 'ht' in F: send(sub, '⏸ Ημίχρονο', sc, f'h{mid}', dead)
                if 'fin' in E and 'fin' in F: send(sub, '🏁 Τελικό', sc, f'f{mid}', dead)
                continue
            if 'goal' in E and ((inslip and pr.get('goals', True)) or (isfav and pr.get('favs', True))):
                extra = ''
                if inslip:
                    ok = [settle(w['k'], r['hg'], r['ag']) for w in mids[mid]]
                    extra = ' · ' + ', '.join(f"{w['k']} {'✔' if o else '✖'}" for w, o in zip(mids[mid], ok) if o is not None)
                send(sub, '⚽ Γκολ', sc + mn + extra, f'g{mid}', dead)
            elif 'void' in E and ((inslip and pr.get('goals', True)) or (isfav and pr.get('favs', True))):
                extra = ''
                if inslip:
                    ok = [settle(w['k'], r['hg'], r['ag']) for w in mids[mid]]
                    extra = ' · ' + ', '.join(f"{w['k']} {'✔' if o else '✖'}" for w, o in zip(mids[mid], ok) if o is not None)
                send(sub, '❌ Ακυρώθηκε γκολ', f'Το σκορ γύρισε: {sc}{mn}{extra}', f'g{mid}', dead)
            elif 'start' in E and isfav and pr.get('favs', True):
                send(sub, '▶ Ξεκίνησε', f'{h} – {a}', f's{mid}', dead)
            if 'off' in E and (inslip or (isfav and pr.get('favs', True))):
                send(sub, '⛔ ' + OFF_T[r['st']], f'{h} – {a}' + (' · στο δελτίο μετράει με απόδοση 1.00' if inslip and r['st'] != 'abn' else ''), f'o{mid}', dead)
            if 'fin' in E and (isfav and pr.get('favs', True)) and not inslip:
                send(sub, '🏁 Τελικό', sc, f'f{mid}', dead)
        # δελτία: κερδίζει live / κέρδισε / χάθηκε
        slips = {}
        for w in watch: slips.setdefault(w.get('slip') or 'δελτίο', []).append(w)
        for name, W in slips.items():
            stt = []; erl = False
            for w in W:
                r = rows.get(rid(w['d'], w['c']), (None, None))[1]
                if not r or r.get('st') == 'sched': stt.append('wait'); continue
                if r.get('st') in ('post', 'canc'): stt.append('won'); continue   # αναβολή/ακύρωση: η επιλογή μετράει με απόδοση 1.00
                if early(w['k'], r): stt.append('won'); erl = True; continue
                ok = settle(w['k'], r.get('hg') or 0, r.get('ag') or 0)
                stt.append(('won' if ok else 'lost') if r.get('st') == 'fin' else ('ok' if ok else 'no'))
            mn = W[0].get('mn')   # σύστημα (π.χ. Χ 3-4-5-6): κερδίζει με mn σωστά
            if mn:
                n = len(stt); good = sum(x == 'won' for x in stt); now_ok = sum(x in ('won', 'ok') for x in stt)
                if stt.count('lost') > n - mn: s = 'lost'
                elif all(x in ('won', 'lost') for x in stt): s = 'won' if good >= mn else 'lost'
                elif now_ok >= mn and 'wait' not in stt: s = 'winning'
                else: s = 'open'
            elif 'lost' in stt: s = 'lost'
            elif all(x == 'won' for x in stt): s = 'won'
            elif any(x in ('ok', 'no') for x in stt) and all(x in ('won', 'ok') for x in stt): s = 'winning'
            else: s = 'open'
            k = f'{sid}|{name}'; o = sst.get(k)
            if s == 'won' and erl and o != 'won':   # περιμένει 2 λεπτά πριν στείλει, μήπως το γκολ ακυρωθεί από το VAR
                EW[k] = ew0.get(k) or time.time()
                if time.time() - EW[k] < 120: s = o if o in ('winning', 'open') else 'open'
            if not first and o is not None and s != o and pr.get('slips', True):
                if s == 'winning': send(sub, '🎉 Το δελτίο κερδίζει τώρα', f'{name}: ' + (f'πιάνει τώρα το σύστημα' if mn else 'όλες οι επιλογές πιάνουν αυτή τη στιγμή'), f'w{k}', dead)
                elif s == 'won': send(sub, '🏆 Δελτίο κερδισμένο', name, f'w{k}', dead)
                elif s == 'lost' and o != 'lost': send(sub, '✖ Δελτίο χαμένο', name, f'w{k}', dead)
            sst[k] = s
    # 🔥 Ανατροπή; μεγάλο φαβορί που δεν κερδίζει αλλά πιέζει ασφυκτικά (live στατιστικά)
    cbs = st.get('cb', {}); CB = []
    for mid, x in (live.get('lst') or {}).items():
        if mid not in rows: continue
        d, r = rows[mid]
        if r.get('st') not in ('live', 'ht') or r.get('hg') is None: continue
        f = 0 if x.get('side') == 'h' else 1; o = 1 - f
        g = lambda k: (x.get(k) or [0, 0])
        gf, ga = (r['hg'], r['ag']) if f == 0 else (r['ag'], r['hg'])
        if gf > ga: continue
        conds = [g('pos')[f] >= 58, g('sh')[f] >= 8 and g('sh')[f] >= 2 * g('sh')[o], g('sot')[f] - g('sot')[o] >= 3,
                 g('xg')[f] - g('xg')[o] >= 0.6, g('co')[f] >= 5 and g('co')[f] >= 2 * g('co')[o], g('bc')[f] - g('bc')[o] >= 2,
                 g('tb')[f] >= 10 and g('tb')[f] >= 2 * g('tb')[o]]
        n = sum(1 for c in conds if c)
        if not (n >= 3 or (n >= 2 and g('xg')[f] - g('xg')[o] >= 1.0)): continue
        key = f"{mid}|{r['hg']}-{r['ag']}"
        if key in cbs or sum(1 for k in cbs if k.startswith(mid + '|')) >= 2: continue
        cbs[key] = time.time()
        h, a = (team.get(mid) or (r.get('h'), r.get('a')))[:2]
        fav = h if f == 0 else a
        mn = str(r.get('min') or '').rstrip("'′") if r.get('st') == 'live' else 'ημίχρονο'
        bits = []
        if x.get('pos'): bits.append(f"κατοχή {int(g('pos')[f])}%")
        if x.get('sh'): bits.append(f"τελικές {int(g('sh')[f])}-{int(g('sh')[o])}" + (f" (στο τέρμα {int(g('sot')[f])}-{int(g('sot')[o])})" if x.get('sot') else ''))
        if x.get('xg'): bits.append(f"xG {g('xg')[f]:.2f}-{g('xg')[o]:.2f}")
        if x.get('co'): bits.append(f"κόρνερ {int(g('co')[f])}-{int(g('co')[o])}")
        body = f"{h} {r['hg']}-{r['ag']} {a} ({mn}{'′' if r.get('st') == 'live' else ''}) · η {fav} πιέζει: " + ', '.join(bits) + (f" · πριν το ματς νίκη {x['pre']:.2f}" if x.get('pre') else '') + ' · δες τη live απόδοση'
        CB.append((mid, '🔥 Ανατροπή;', body))
    if not first:
        for sid, sub in subs.items():
            if not (sub.get('prefs') or {}).get('comeback', True): continue
            for mid, t, b in CB: send(sub, t, b, f'cb{mid}', dead)
    cbs = {k: v for k, v in cbs.items() if time.time() - v < 86400}
    # 📋 Το κουπόνι δεν ανανεώνεται (πάνω από 2 ώρες για σήμερα, απ' όπου κι αν έρχεται): ειδοποίηση, ξανά κάθε 6 ώρες, και όταν ξαναρχίσει (27/12)
    pc = st.get('pc') or {}
    try:
        from datetime import datetime as _d0; from zoneinfo import ZoneInfo as _z0; n0 = _d0.now(_z0('Europe/Athens')).replace(tzinfo=None)
        v0 = (((load(f'{WWW}/data/opap.json', {}) or {}).get('days') or {}).get(n0.date().isoformat()) or {}).get('updated') or ''
        gap = (n0 - _d0.fromisoformat(v0[:19])).total_seconds() / 60 if v0 else 0
        if gap > 120 and time.time() - (pc.get('sent') or 0) > 6 * 3600:
            for sid, sub in subs.items():
                if (sub.get('prefs') or {}).get('sys', True):
                    send(sub, '📋 Το κουπόνι δεν ανανεώνεται', f'Οι αποδόσεις είναι πριν από {int(gap // 60)} ώρ. {int(gap % 60)} λεπ. Δες την τιμή πριν παίξεις.', 'pcdown', dead)
            pc = {'sent': time.time(), 'down': 1}
        elif v0 and gap <= 45 and pc.get('down'):
            for sid, sub in subs.items():
                if (sub.get('prefs') or {}).get('sys', True): send(sub, '✅ Το κουπόνι ανανεώνεται ξανά', 'Οι αποδόσεις είναι φρέσκες.', 'pcdown', dead)
            pc = {}
    except Exception as e: print('pc', e)
    # 🎯 Ειδοποίηση των 13:00 (26/12): το δελτίο ημέρας και οι προτάσεις που μένουν· περιμένει το δελτίο ως τις 13:10
    from datetime import datetime as _dt, timedelta as _td, timezone as _tz
    from zoneinfo import ZoneInfo as _ZI; ath = _dt.now(_ZI('Europe/Athens')); today = ath.date().isoformat(); morning = st.get('morning')
    try:
        MV = today + '|2'   # |2: νέα μορφή (24/12) — με ✅ γραμμές και τις επιλογές του δελτίου ημέρας
        if 13 <= ath.hour < 15 and morning != MV and not first and (((load(f'{WWW}/data/daily.json', {}) or {}).get(today) or {}).get('legs') or (ath.hour, ath.minute) >= (13, 10)):
            R = (load(f'{WWW}/data/sb_{today}.json', {}) or {}).get('m') or {}
            MS = {str(m['c']): m for m in (CP.get(today) or {}).get('matches') or []}
            up = lambda c: c in MS and MS[c]['t'] > ath.strftime('%H:%M')
            PK = {'1': 'Άσσος', 'Χ': 'Χ', '2': 'Διπλό', '1Χ': '1Χ', 'Χ2': 'Χ2', 'GG': 'Γκολ-Γκολ', 'NG': 'Όχι Γκολ-Γκολ'}
            # ✅ προτάσεις = οι ✅ γραμμές (L) όπως στην εφαρμογή, μόνο αγώνες που δεν άρχισαν, με σειρά ώρας
            P = sorted([(MS[c]['t'], c, v[0], v[1]) for c, a in R.items() if up(c) for v in (a.get('L') or {}).values() if v and len(v) > 3 and v[3]])
            DL = (load(f'{WWW}/data/daily.json', {}) or {}).get(today) or {}
            legs = [l for l in DL.get('legs') or [] if l.get('t', '') > ath.strftime('%H:%M')] if len([l for l in DL.get('legs') or [] if l.get('t', '') > ath.strftime('%H:%M')]) == len(DL.get('legs') or []) else []
            def kod(c):
                m = MS.get(str(c)) or {}; return 'εκτός' if m.get('xo') else str(m.get('kc') or c)
            if P or legs:
                parts = []
                if legs: parts.append(f"🎯 Πρόταση ημέρας (απόδοση {DL['odd']:.2f}): " + ' + '.join(f"{kod(l['c'])} {l['h']}–{l['a']} {PK.get(l['k'], l['k'])} ({l['t']})" for l in legs))
                if P: parts.append(f"✅ {len(P)} προτάσεις σήμερα: " + ' · '.join(f"{t} {kod(c)} {MS[c]['h']}–{MS[c]['a']} {PK.get(k, k)} {round(100 * p)}%" for t, c, k, p in P[:3]) + (' …' if len(P) > 3 else ''))
                body = '\n'.join(parts)
                for sid, sub in subs.items():
                    if (sub.get('prefs') or {}).get('morning', True): send(sub, '🎯 Το δελτίο ημέρας' if legs else '✅ Οι προτάσεις της ημέρας', body, 'morning', dead, f'?v=play&d={today}' + ('&t=dl' if legs else ''))
            morning = MV
        elif first: morning = (today + '|2') if ath.hour >= 13 else morning
    except Exception as e: print('morning', e)
    # 📉 Πτώση απόδοσης (12%+) σε αγώνα που παρακολουθεί ο χρήστης (🔔 ή 📌), πριν την έναρξη
    OB = st.get('odds') or {}
    try:
        MKT = (load(f'{WWW}/data/cpl.json', {}) or {}).get('markets') or {}
        watched = {}
        for sid, sub in subs.items():
            if not (sub.get('prefs') or {}).get('odds', True): continue
            for f in (sub.get('follow') or []) + (sub.get('pins') or []): watched.setdefault(f"{f['d']}|{f['c']}", set()).add(sid)
        nowhm = ath.strftime('%H:%M'); NB = {}
        for key, sids in watched.items():
            d, c = key.split('|')
            m = next((x for x in (CP.get(d) or {}).get('matches') or [] if str(x['c']) == c), None)
            if not m or d < today or (d == today and m['t'] <= nowhm): continue
            x = ((MKT.get(d) or {}).get('m') or {}).get(c) or {}; o = m.get('o') or []
            cur_o = {k: v for k, v in ((('1', o[0]), ('Χ', o[1]), ('2', o[2])) if len(o) == 3 else ()) + ((('Over 2.5', x['ou'][0]),) if x.get('ou') else ()) + ((('GG', x['gg'][0]),) if x.get('gg') else ()) if v}
            base = dict(OB.get(key) or {})
            for k, v in cur_o.items():
                b0 = base.get(k)
                if b0 and v <= b0 * 0.88 and not first:
                    for sid in sids:
                        if sid in subs: send(subs[sid], '📉 Πέφτει η απόδοση', f"{m['h']} – {m['a']}: {({'1': 'Άσσος', 'Χ': 'Ισοπαλία', '2': 'Διπλό', 'GG': 'Γκολ-Γκολ'}).get(k, k)} {b0:.2f} → {v:.2f} (συνήθως σημαίνει νέα, π.χ. απουσία)", f'od{key}{k}', dead)
                    base[k] = v
                elif not b0 or v > b0: base[k] = v
            NB[key] = base
        OB = NB
    except Exception as e: print('odds', e)
    for sid in dead: subs.pop(sid, None)
    if dead: save(SUBS, subs)
    save(STATE, {'morning': morning, 'odds': OB, 'hist': {k: v for k, v in hist.items() if k in cur}, 'm': cur, 'slip': {k: v for k, v in sst.items() if k.split('|')[0] in subs}, 'cb': cbs, 'pc': pc, 'ew': EW, 'at': time.time()})

if __name__ == '__main__':
    # τρέχει μόλις αλλάξει το live.json (ανανεώνεται κάθε ~15''), ώστε τα γκολ να φεύγουν αμέσως
    last = 0; tick = 0
    while True:
        try: mt = os.path.getmtime(f'{WWW}/live.json') + os.path.getmtime(f'{WWW}/f24.json') if os.path.exists(f'{WWW}/f24.json') else os.path.getmtime(f'{WWW}/live.json')
        except Exception: mt = 0
        if mt != last or time.time() - tick > 60:
            last = mt; tick = time.time()
            try: loop()
            except Exception as e: print('notifier', e)
        try:   # δοκιμαστική ειδοποίηση που ζήτησε μια συσκευή από την εφαρμογή (30'' μετά)
            rq = load(f'{LIB}/push_test_req.json', None)
            if rq and time.time() >= rq.get('at', 0) + 30:
                os.remove(f'{LIB}/push_test_req.json')
                sub = (load(SUBS, {}) or {}).get(rq.get('sid'))
                if sub: send(sub, '✅ Δοκιμή SmartBet', 'Πάτα εδώ: πρέπει να ανοίξει το 🎯 Δελτίο ημέρας, όπως με την ειδοποίηση των 13:00.', 'test', set(), '?v=play&t=dl')
        except Exception as e: print('test', e)
        time.sleep(1)
