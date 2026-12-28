"""Κρυφή δοκιμή νέου τρόπου για Over 2.5 και Γκολ-Γκολ (28/12, εγκρίθηκε για 2 εβδομάδες). Δεν αλλάζει ΤΙΠΟΤΑ σε ό,τι φαίνεται: γράφει μόνο το data/g2.json.
Νέος τρόπος: μόνο αποδόσεις ΟΠΑΠ (χωρίς το κέρδος της εταιρείας) από 66%, απόδοση 1.30 και πάνω, και να μην έχει ανέβει από την πρώτη που είδαμε.
{μέρα: {κωδικός: {h, a, t, l, x, ou0, gg0: πρώτες αποδόσεις, L: στο κλείδωμα (11:00), K: τελευταία πριν τη σέντρα· L/K = {at, ou, gg, o, g} με o/g=1 όταν ο νέος τρόπος προτείνει,
 c: {o, g}: οι γραμμές του SmartBet [επιλογή, πιθανότητα, απόδοση, ✅], s: σκορ}}}. Μένουν 120 μέρες."""
import json, os
from datetime import datetime, timedelta
OUT = '/var/www/smartbet/data/g2.json'; NEED, ODD = 66, 1.30
two = lambda v: isinstance(v, list) and len(v) == 2 and all(isinstance(x, (int, float)) and x > 1 for x in v)

def rule(v, v0):
    """1 = πρόταση του νέου τρόπου, 0 = όχι, None = δεν υπάρχει απόδοση."""
    if not two(v): return None
    p = (1 / v[0]) / (1 / v[0] + 1 / v[1])
    return 1 if round(p * 100) >= NEED and v[0] >= ODD and not (two(v0) and v[0] > v0[0]) else 0

def load():
    try: return json.load(open(OUT, encoding='utf-8'))
    except FileNotFoundError: return {}

def step(d, matches, MK, R, Z0, day, now, lock_at, G):
    """now: ώρα Ελλάδας χωρίς ζώνη. Πριν τη σέντρα ανανεώνεται, μετά μπαίνει μόνο το σκορ."""
    D = G.setdefault(d, {}); hm = now.strftime('%Y-%m-%dT%H:%M')
    for m in matches:
        k = str(m['c']); xc = str(m.get('xc') or '')
        if xc and xc in D:
            z = D.pop(xc); D.setdefault(k, z)
        if hm < f"{d}T{m['t']}":
            q = MK.get(k) or {}; ou, gg = q.get('ou'), q.get('gg')
            if not two(ou) and not two(gg): continue
            e = D.setdefault(k, {}); z = Z0.get(k) or {}
            e.update(h=m['h'], a=m['a'], t=m['t'], l=m.get('l', ''), x=1 if m.get('xo') else 0)
            for f, v in (('ou0', z.get('ou') or ou), ('gg0', z.get('gg') or gg)):
                if f not in e and two(v): e[f] = v
            s = {'at': hm, 'ou': ou, 'gg': gg, 'o': rule(ou, e.get('ou0')), 'g': rule(gg, e.get('gg0'))}; e['K'] = s
            if now >= lock_at(d, m['t']) and 'L' not in e: e['L'] = s
            l = (R.get(k) or {}).get('L') or {}
            if l: e['c'] = {x: l[x][:4] for x in ('o', 'g') if l.get(x)}
        elif k in D:
            s = (day.get(k) or {}).get('s')
            if s: D[k]['s'] = s
    if not D: G.pop(d, None)

def save(G, now):
    old = (now - timedelta(days=120)).date().isoformat(); G = {d: v for d, v in G.items() if d >= old}
    json.dump(G, open(OUT + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(OUT + '.tmp', OUT)

def report(G):
    """Σύγκριση στους ίδιους αγώνες: τωρινός τρόπος, νέος στο κλείδωμα, νέος πριν τη σέντρα → [σωστές, σύνολο, κέρδος με 1€]."""
    T = {}
    for D in G.values():
        for e in D.values():
            s = e.get('s')
            if not s or 'L' not in e or 'c' not in e: continue
            for x, key, k, w in (('o', 'ou', 'Over 2.5', s[0] + s[1] > 2), ('g', 'gg', 'GG', s[0] > 0 and s[1] > 0)):
                c = e['c'].get(x)
                for nm, on, od in (('τώρα', c and c[0] == k and c[3], c and c[2]), ('νέο 11:00', e['L'].get(x), (e['L'].get(key) or [0])[0]), ('νέο πριν τη σέντρα', e['K'].get(x), (e['K'].get(key) or [0])[0])):
                    if on and od: t = T.setdefault((k, nm), [0, 0, 0.]); t[0] += w; t[1] += 1; t[2] += od * w - 1
    return {f'{a} · {b}': [v[0], v[1], round(v[2], 2)] for (a, b), v in sorted(T.items())}
