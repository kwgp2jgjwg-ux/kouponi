#!/usr/bin/env python3
"""SmartBet – ειδοποιήσεις push (κάθε 60''). Διαβάζει τα ζωντανά σκορ (live.json: Flashscore, και Agones για αγώνες που δεν είναι στο Flashscore) και στέλνει σε κάθε
κινητό ό,τι έχει επιλέξει: γκολ στους αγώνες των δελτίων του, δελτίο που κερδίζει live, τελικό δελτίου,
γκολ/έναρξη/τελικό των ομάδων που ακολουθεί. Οι συνδρομές μένουν εκτός του φακέλου του site (/var/lib/smartbet)."""
import json, os, re, time, unicodedata
from pywebpush import webpush, WebPushException

WWW = '/var/www/smartbet'
LIB = '/var/lib/smartbet'
SUBS, STATE, KEY = f'{LIB}/subs.json', f'{LIB}/notify_state.json', f'{LIB}/vapid_private.pem'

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

def send(sub, title, body, tag, dead):
    try:
        webpush(subscription_info=sub['sub'], data=json.dumps({'title': title, 'body': body, 'tag': tag}, ensure_ascii=False),
                vapid_private_key=KEY, vapid_claims={'sub': 'mailto:smartbet@users.noreply.github.com'}, ttl=600)
    except WebPushException as e:
        if e.response is not None and e.response.status_code in (404, 410): dead.add(sub['id'])
    except Exception as e:
        print('push', e)

def loop():
    live = load(f'{WWW}/live.json', {}) or {}
    MAP = load(f'{WWW}/fsd/map.json', {}) or {}
    CP = (load(f'{WWW}/data/cpl.json', {}) or {}).get('coupons') or {}
    subs = load(SUBS, {}) or {}
    st = load(STATE, {}) or {}
    first = not st
    rows = {}
    for d, L in (live.get('days') or {}).items():
        for r in L: rows[r['id']] = (d, r)
    # αγώνες χωρίς Flashscore: σκορ από το Agones, με κλειδί 'ag:<διαδρομή>' (η διαδρομή είναι το agu των αναλύσεων)
    AGU = {}   # 'ημερομηνία|κωδικός' -> 'ag:<διαδρομή>'
    for d in CP:
        for c, a in ((load(f'{WWW}/data/sb_{d}.json', {}) or {}).get('m') or {}).items():
            if a.get('agu') and not MAP.get(f'{d}|{c}'): AGU[f'{d}|{c}'] = 'ag:' + a['agu']
    want = set(AGU.values())
    for d, G in (live.get('ag') or {}).items():
        for u, g in G.items():
            if 'ag:' + u in want: rows['ag:' + u] = (d, {'id': 'ag:' + u, 'h': '', 'a': '', **g})
    rid = lambda d, c: MAP.get(f'{d}|{c}') or AGU.get(f'{d}|{c}')
    # αλλαγές από τον προηγούμενο γύρο
    ev = {}   # mid -> λίστα γεγονότων
    cur = {}
    for mid, (d, r) in rows.items():
        s = [r.get('hg'), r.get('ag'), r.get('st')]; cur[mid] = s
        o = st.get('m', {}).get(mid)
        if first or o is None: continue
        if r.get('st') in ('live', 'ht', 'fin') and o[2] == 'sched': ev.setdefault(mid, []).append('start')
        if s[0] is not None and o[0] is not None and (s[0], s[1]) != (o[0], o[1]) and (s[0] or 0) + (s[1] or 0) > (o[0] or 0) + (o[1] or 0): ev.setdefault(mid, []).append('goal')
        if r.get('st') == 'fin' and o[2] != 'fin': ev.setdefault(mid, []).append('fin')
    team = {}   # mid -> (Ελληνικά ονόματα από το κουπόνι)
    for key, mid in list(MAP.items()) + list(AGU.items()):
        d, c = key.split('|')
        m = next((x for x in (CP.get(d) or {}).get('matches') or [] if str(x['c']) == c), None)
        if m: team[mid] = (m['h'], m['a'], d, int(c))
    dead = set(); sst = st.get('slip', {})
    for sid, sub in subs.items():
        pr = sub.get('prefs') or {}
        favs = {nrm(x) for x in sub.get('favs') or []}
        watch = sub.get('watch') or []
        mids = {}
        for w in watch: mids.setdefault(rid(w['d'], w['c']), []).append(w)
        for mid, E in ev.items():
            d, r = rows[mid]; h, a = (team.get(mid) or (r['h'], r['a']))[:2]
            if not h: continue
            sc = f"{h} {r.get('hg')}-{r.get('ag')} {a}"; mn = f" ({str(r.get('min')).rstrip(chr(39)+'′')}′)" if r.get('st') == 'live' and r.get('min') else ''
            inslip = mid in mids; isfav = nrm(h) in favs or nrm(a) in favs
            if 'goal' in E and ((inslip and pr.get('goals', True)) or (isfav and pr.get('favs', True))):
                extra = ''
                if inslip:
                    ok = [settle(w['k'], r['hg'], r['ag']) for w in mids[mid]]
                    extra = ' · ' + ', '.join(f"{w['k']} {'✔' if o else '✖'}" for w, o in zip(mids[mid], ok) if o is not None)
                send(sub, '⚽ Γκολ', sc + mn + extra, f'g{mid}', dead)
            elif 'start' in E and isfav and pr.get('favs', True):
                send(sub, '▶ Ξεκίνησε', f'{h} – {a}', f's{mid}', dead)
            if 'fin' in E and (isfav and pr.get('favs', True)) and not inslip:
                send(sub, '🏁 Τελικό', sc, f'f{mid}', dead)
        # δελτία: κερδίζει live / κέρδισε / χάθηκε
        slips = {}
        for w in watch: slips.setdefault(w.get('slip') or 'δελτίο', []).append(w)
        for name, W in slips.items():
            stt = []
            for w in W:
                r = rows.get(rid(w['d'], w['c']), (None, None))[1]
                if not r or r.get('st') == 'sched': stt.append('wait'); continue
                ok = settle(w['k'], r.get('hg') or 0, r.get('ag') or 0)
                stt.append(('won' if ok else 'lost') if r.get('st') == 'fin' else ('ok' if ok else 'no'))
            if 'lost' in stt: s = 'lost'
            elif all(x == 'won' for x in stt): s = 'won'
            elif any(x in ('ok', 'no') for x in stt) and all(x in ('won', 'ok') for x in stt): s = 'winning'
            else: s = 'open'
            k = f'{sid}|{name}'; o = sst.get(k)
            if not first and o is not None and s != o and pr.get('slips', True):
                if s == 'winning': send(sub, '🎉 Το δελτίο κερδίζει τώρα', f'{name}: όλες οι επιλογές πιάνουν αυτή τη στιγμή', f'w{k}', dead)
                elif s == 'won': send(sub, '🏆 Δελτίο κερδισμένο', name, f'w{k}', dead)
                elif s == 'lost' and o != 'lost': send(sub, '✖ Δελτίο χαμένο', name, f'w{k}', dead)
            sst[k] = s
    for sid in dead: subs.pop(sid, None)
    if dead: save(SUBS, subs)
    save(STATE, {'m': cur, 'slip': {k: v for k, v in sst.items() if k.split('|')[0] in subs}, 'at': time.time()})

if __name__ == '__main__':
    while True:
        try: loop()
        except Exception as e: print('notifier', e)
        time.sleep(60)
