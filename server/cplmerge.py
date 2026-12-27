#!/usr/bin/env python3
"""SmartBet – ενιαίο κουπόνι (data/cpl.json) από τρεις πηγές:
  1. bundle.json (ενημέρωση Claude, παλαιότερη),
  2. agones.json (Chrome του χρήστη: κωδικοί, ελληνικά ονόματα όπως στο Agones, σύνδεσμος αγώνα),
  3. opap.json  (ο server μόνος του: spb.py, opst.py· και ο Chrome του χρήστη όταν στέλνει): κωδικοί, αποδόσεις ΟΠΑΠ, αγώνες εκτός κουπονιού.
Αποδόσεις: πάντα του ΟΠΑΠ όταν υπάρχουν. Αγώνες εκτός κουπονιού: ψευδο-κωδικός 100000+ και x=1."""
import json, os, re, unicodedata
from datetime import datetime
from zoneinfo import ZoneInfo
from difflib import SequenceMatcher

WWW = '/var/www/smartbet'
OUT = f'{WWW}/data/cpl.json'

TMP = f'.{os.getpid()}.tmp'   # το γράφουν δύο υπηρεσίες: η καθεμία δικό της προσωρινό αρχείο
def load(p, d=None):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return d

def pseudo(eid):
    try: return 100000 + int(eid) % 900000
    except Exception: return 0

def _n(x):
    x = unicodedata.normalize('NFD', str(x or '').lower()); x = ''.join(ch for ch in x if unicodedata.category(ch) != 'Mn').replace('ς', 'σ')
    x = re.sub(r'\(.*?\)|\bu\s?\d\d\b|\bρεζ\w*|\bαθλετικ\w*|\bfc\b', ' ', x)
    return ' '.join(re.sub(r'[^0-9a-zα-ω]+', ' ', x).split())

GENERIC = re.compile(r'\b(ταουν|town|σιτι|city|καουντι|county|γιουναιτεντ|united|sc|ac|cf|cd|fk|sk)\b')
def _n2(x):
    """Όνομα χωρίς γενικές λέξεις (Τάουν, Σίτι, Κάουντι, Γιουνάιτεντ…): «Κέρναρφον Τάουν» = «Καέρναρφρον»."""
    a = _n(x); b = ' '.join(GENERIC.sub(' ', a).split()); return b or a

def _sim(a, b):
    a, b = _n2(a), _n2(b)
    return 1.0 if a and a == b else SequenceMatcher(None, a, b).ratio()

_GR = dict(zip('αβγδεζηθικλμνξοπρστυφχψω', ['a','v','g','d','e','z','i','th','i','k','l','m','n','x','o','p','r','s','t','i','f','ch','ps','o']))
def _lat(x):
    """Ελληνικά → λατινικά (απλά), για σύγκριση με τα αγγλικά ονόματα του ΟΠΑΠ: «Ζεντ» ~ «ZED», «Χάποελ» ~ «Hapoel»."""
    return ''.join(_GR.get(ch, ch) for ch in _n2(x))   # χωρίς τις γενικές λέξεις (Τάουν, Σίτι…) πριν τη μεταγραφή
def _names(m, side):
    """Όλες οι γραφές ενός ονόματος: ελληνικά, αγγλικά του ΟΠΑΠ, και λατινική μεταγραφή των ελληνικών."""
    g, e = m.get(side) or '', m.get(side + 'e') or ''
    return [v for v in (g, e, _lat(g)) if v]
def _simx(x, y, side):
    # ελληνικά με ελληνικά, αγγλικά με αγγλικά, και μεταγραφή με αγγλικά (όχι μεταγραφή με μεταγραφή: ίδιο με ελληνικά)
    gx, ex, lx = (x.get(side) or ''), (x.get(side + 'e') or ''), _lat(x.get(side) or '')
    gy, ey, ly = (y.get(side) or ''), (y.get(side + 'e') or ''), _lat(y.get(side) or '')
    P = [(gx, gy), (ex, ey), (lx, ey), (ex, ly), (lx, gy), (gx, ly)]
    return max((_sim(a, b) for a, b in P if a and b), default=0)
def same_match(x, y):
    """Ίδιος αγώνας γραμμένος διαφορετικά (Agones / ΟΠΑΠ): ίδια ώρα και ίδιες ομάδες με μικρές διαφορές στο όνομα,
    συγκρίνοντας κάθε γραφή με κάθε γραφή (ελληνικά, αγγλικά, μεταγραφή) — π.χ. Agones «ZED» = ΟΠΑΠ «Ζεντ» / «ZED» (24/12)."""
    if x.get('t') != y.get('t'): return False
    sh, sa = _simx(x, y, 'h'), _simx(x, y, 'a')
    return (max(sh, sa) >= 0.85 and min(sh, sa) >= 0.5) or (sh + sa) / 2 >= 0.75

def one_team(x, y):
    """Μια ομάδα δεν παίζει δύο αγώνες την ίδια ώρα: ίδια ώρα, ίδια χώρα και ΜΙΑ ομάδα σχεδόν ίδια στην ίδια έδρα = ίδιος αγώνας, όπως κι αν γράφεται
    η άλλη (26/12: «Γιάβα Γιουνάιτεντ – Ντέβα» του Agones = «Μαλούτ Γιουνάιτεντ – Ντέβα» του ΟΠΑΠ)."""
    ctry = lambda m: _n(str(m.get('l') or '').split(':')[0])
    if x.get('t') != y.get('t') or not ctry(x) or ctry(x) != ctry(y) or _kind(x) != _kind(y): return False
    return any(len(_slug(x.get(s))) >= 6 and SequenceMatcher(None, _slug(x.get(s)), _slug(y.get(s))).ratio() >= 0.93 for s in 'ha')

def dedupe(ms, mk, codes=None):
    """Ένας αγώνας μία φορά: αν ο ΟΠΑΠ τον έχει «εκτός κουπονιού» και ο ίδιος υπάρχει με κωδικό, μένει μόνο ο κωδικός,
    με τα στοιχεία ΟΠΑΠ (αγγλικά ονόματα, αποδόσεις) μεταφερμένα σε αυτόν."""
    coded = [m for m in ms if not m.get('xo')]; out = list(coded)
    for x in [m for m in ms if m.get('xo')]:
        # 1) ο κωδικός που του έχουμε ήδη βρει (kc.json) 2) ίδιες ομάδες 3) μία ίδια ομάδα την ίδια ώρα (μόνο για γραμμές που ήρθαν σκέτες από το Agones)
        k = (codes or {}).get(str(x['c']))
        twin = next((m for m in coded if k and m['c'] == k and not m.get('oid')), None) or next((m for m in coded if same_match(m, x)), None)
        if not twin:
            T = [m for m in coded if not m.get('oid') and one_team(m, x)]; twin = T[0] if len(T) == 1 else None
        if not twin:
            if not any(same_match(o, x) for o in out if o.get('xo')): out.append(x)
            continue
        for k in ('he', 'ae', 'oid'):
            if x.get(k) and not twin.get(k): twin[k] = x[k]
        twin['xc'] = x['c']   # ο ψευδο-κωδικός που είχε ως «εκτός κουπονιού»: η αντιστοίχιση Flashscore περνάει στον κωδικό
        if len(x.get('o') or []) == 3 and len(twin.get('o') or []) != 3: twin['o'] = x['o']
        xm = mk.pop(str(x['c']), None)
        if xm and str(twin['c']) not in mk: mk[str(twin['c'])] = xm
    return out

KIND = re.compile(r"γυναικ|women|\(w\)|\(γ\)|\bu\s?\d\d\b|\bκ\s?\d\d\b|ρεζ|reserve|νεων|youth|\bβ\b|\bb\b", re.I)
def _kind(m):
    """Γυναίκες / νέοι / Β΄ ομάδες: ίδιοι σύλλογοι αλλά άλλος αγώνας."""
    t = unicodedata.normalize('NFD', ' '.join(str(m.get(k) or '') for k in ('l', 'h', 'a', 'he', 'ae')).lower())
    return sorted(set(x.replace(' ', '') for x in KIND.findall(''.join(ch for ch in t if unicodedata.category(ch) != 'Mn'))))
def same_pair(x, y):
    """Οι ίδιες δύο ομάδες στην ίδια διοργάνωση/χώρα την ίδια μέρα, με όποια σειρά (έδρα) και ώρα. Αυστηρά: και τα δύο ονόματα σχεδόν ίδια."""
    ctry = lambda m: _n(str(m.get('l') or '').split(':')[0])
    if ctry(x) != ctry(y) or _kind(x) != _kind(y): return False
    def eq(p, q):   # ολόκληρα ονόματα (με Τάουν, Γιουνάιτεντ κ.λπ.): «Νταντί» ≠ «Νταντί Γιουνάιτεντ»
        P = [(x.get(p), y.get(q)), (x.get(p + 'e'), y.get(q + 'e'))]
        return any(a and b and _n(a) and SequenceMatcher(None, _n(a), _n(b)).ratio() >= 0.9 for a, b in P)
    return (eq('h', 'h') and eq('a', 'a')) or (eq('h', 'a') and eq('a', 'h'))

def one_pair(d, ms, mk, st, fs):
    """Δύο ομάδες παίζουν μεταξύ τους μία φορά τη μέρα (25/12). Ο ΟΠΑΠ μερικές φορές αφήνει μέσα και τον παλιό αγώνα όταν αλλάζει έδρα ή ώρα
    (π.χ. 26/12 «Άνστεϊ – Στάμφορντ» SUSPENDED και «Στάμφορντ – Άνστεϊ» ACTIVE). Μένει ο σωστός, με αυτή τη σειρά: όποιος υπάρχει έτσι στο πρόγραμμα
    του Flashscore, όποιος δεν είναι σταματημένος στον ΟΠΑΠ, όποιος έχει κωδικό κουπονιού, ο πιο καινούριος του ΟΠΑΠ."""
    rank = lambda m: (f"{d}|{m['c']}" in fs, st.get(m.get('oid')) in ('ACTIVE', 'LIVE', 'FINISHED'), not m.get('xo'), int(m.get('oid') or 0))
    out = []
    for m in ms:
        i = next((i for i, o in enumerate(out) if same_pair(o, m)), None)
        if i is None: out.append(m); continue
        keep, lose = (m, out[i]) if rank(m) > rank(out[i]) else (out[i], m)
        out[i] = keep; mk.pop(str(lose['c']), None)
    return out

def drop_night(d, ms, mk, O):
    """Το Agones γράφει τους αγώνες μετά τα μεσάνυχτα (π.χ. 04:00) στην προηγούμενη μέρα, ο ΟΠΑΠ στη σωστή ημερομηνία.
    Αν ο ίδιος αγώνας υπάρχει στον ΟΠΑΠ την επόμενη μέρα, μένει μόνο εκεί (24/12)."""
    from datetime import date, timedelta
    try: nx = (O.get((date.fromisoformat(d) + timedelta(days=1)).isoformat()) or {}).get('matches') or []
    except ValueError: return ms
    nx = [e for e in nx if e.get('t', '') < '09:00']; out = []
    for m in ms:
        if not m.get('oid') and m.get('t', '') < '09:00' and any(same_match(m, e) for e in nx): mk.pop(str(m['c']), None); continue
        out.append(m)
    return out

# ---- κωδικοί από το Agones για αγώνες που ο ΟΠΑΠ μας δίνει «εκτός κουπονιού» (26/12) ----
KCF = f'{WWW}/data/kc.json'
_G2 = (('ου', 'ou'), ('μπ', 'mp'), ('ντ', 'nt'), ('γκ', 'gk'), ('ει', 'i'), ('αυ', 'au'), ('ευ', 'eu'), ('υ', 'i'), ('η', 'i'), ('β', 'b'), ('χ', 'x'))
def _slug(x):
    """Όνομα όπως το γράφει το Agones στη διεύθυνση του αγώνα: «Μπάρι Τάουν» → «mparitaoun»."""
    x = ''.join(ch for ch in unicodedata.normalize('NFD', str(x or '').lower()) if unicodedata.category(ch) != 'Mn').replace('ς', 'σ')
    for a, b in _G2: x = x.replace(a, b)
    return re.sub(r'[^0-9a-z]', '', ''.join(_GR.get(ch, ch) for ch in x)).replace('ei', 'i').replace('y', 'i')
def ag_codes(rows, ms):
    """{ψευδο-κωδικός: κωδικός}. Μόνο σίγουρα ζευγάρια: και οι δύο ομάδες μοιάζουν, ο δεύτερος καλύτερος είναι μακριά, κάθε αγώνας και κάθε
    κωδικός μία φορά. Σε αμφιβολία ο αγώνας μένει «εκτός κουπονιού» (λάθος κωδικός = λάθος ποντάρισμα)."""
    taken = {int(m['c']) for m in ms}; X = [(m, _slug(m['h']), _slug(m['a'])) for m in ms if m.get('xo') and not _kind(m)]
    r = lambda a, b: SequenceMatcher(None, a, b).ratio()
    best, seen = {}, {}
    for u, g in (rows or {}).items():
        try: k = int(g.get('c') or 0)
        except (ValueError, TypeError): continue
        if not 0 < k < 10000 or k in taken: continue
        seen[k] = seen.get(k, 0) + 1; p = str(u).split('/')[-1].split('-'); T = []
        for m, h, a in X:
            v = max(((min(x, y), (x + y) / 2) for x, y in ((r(_slug(''.join(p[:i])), h), r(_slug(''.join(p[i:])), a)) for i in range(1, len(p)))), default=(0, 0), key=lambda z: z[1])
            T.append((v[1], v[0], m['c']))
        T.sort(reverse=True)
        if T and T[0][0] >= 0.75 and T[0][1] >= 0.5 and (len(T) < 2 or T[0][0] - T[1][0] >= 0.12): best.setdefault(T[0][2], []).append(k)
    return {c: K[0] for c, K in best.items() if len(K) == 1 and seen[K[0]] == 1}
def url_codes(ms):
    """Αγώνες που ήρθαν από το Agones με κωδικό αλλά ο ΟΠΑΠ τους έχει «εκτός»: ζευγάρωμα από τη διεύθυνση του Agones, για να μη μπουν δεύτερη φορά."""
    A = {m['u']: {'c': m['c']} for m in ms if not m.get('xo') and not m.get('oid') and m.get('u')}
    return {str(c): k for c, k in ag_codes(A, [m for m in ms if m.get('xo')]).items()} if A else {}
def put_codes(d, ms, rows, KC):
    """Βάζει τον κωδικό του Agones στο πεδίο kc και ο αγώνας παύει να είναι «εκτός κουπονιού». Ο αριθμός του (c) δεν αλλάζει,
    για να μη χαθούν πρόταση, απολογισμός, ειδοποιήσεις. Όποιος κωδικός βρέθηκε κρατιέται (data/kc.json)."""
    N = {str(c): k for c, k in ag_codes(rows, ms).items()}
    old = {c: k for c, k in (KC.get(d) or {}).items() if c not in N and k not in N.values()}
    own = {str(m['c']): m['k'] for m in ms if m.get('xo') and m.get('k')}   # ο κωδικός της ίδιας της πηγής ΟΠΑΠ μετράει πρώτος
    cur = {**{c: k for c, k in {**old, **N}.items() if k not in own.values()}, **own}; taken = {int(m['c']) for m in ms}
    for m in ms:
        k = cur.get(str(m['c']))
        if k and m.get('xo') and k not in taken: m['kc'] = k; m.pop('xo')
        m.pop('k', None)
    if cur: KC[d] = cur

def FRIENDLY(l):
    """Φιλικοί αγώνες (συλλόγων ή εθνικών) — δεν μπαίνουν πουθενά στην εφαρμογή."""
    t = unicodedata.normalize('NFD', str(l or '')).lower()
    t = ''.join(ch for ch in t if not unicodedata.combining(ch))
    return 'φιλικ' in t or 'friendl' in t

PREF = f'{WWW}/data/oddsk.json'
def hold_start(d, ms, mk, upd, PRE, Z0):
    """Οι αποδόσεις σταματούν στη σέντρα (25/12). Μετά την έναρξη ο ΟΠΑΠ δίνει ζωντανές αποδόσεις (π.χ. Over 2.5 από 1.44 σε 7.75 στο 0-0):
    δεν τις παίρνουμε, μένει η τελευταία πριν αρχίσει ο αγώνας (data/oddsk.json: {μέρα: {id ΟΠΑΠ: {o, mk}}}). Αν δεν τη δούμε ποτέ, μένει η πρώτη που είδαμε."""
    try: ts = datetime.fromisoformat(upd).timestamp(); K = PRE.setdefault(d, {})
    except (ValueError, TypeError): return
    if not K and d < datetime.now(ZoneInfo('Europe/Athens')).date().isoformat(): PRE.pop(d); return   # παλιά μέρα χωρίς κρατημένες αποδόσεις: μένει όπως είναι
    for m in ms:
        i, c = m.get('oid'), str(m['c'])
        if not i: continue
        try: ko = datetime.fromisoformat(f"{d}T{m['t']}:00").replace(tzinfo=ZoneInfo('Europe/Athens')).timestamp()
        except (ValueError, TypeError): continue
        if ts < ko: K[i] = {'o': m.get('o') or [], 'mk': mk.get(c) or {}}; continue
        e = K.get(i)
        if not e:
            z = (Z0.get(d) or {}).get(c) or {}; e = K[i] = {'o': z.get('o') or [], 'mk': {k: v for k, v in z.items() if k != 'o'}, 'late': 1}
        m['o'] = e['o']
        if e['mk']: mk[c] = e['mk']
        else: mk.pop(c, None)

def build():
    B = (load(f'{WWW}/data/bundle.json', {}) or {}).get('docs') or {}
    A = (load(f'{WWW}/data/agones.json', {}) or {}).get('days') or {}
    O = (load(f'{WWW}/data/opap.json', {}) or {}).get('days') or {}
    days = sorted(set(k[8:] for k in B if k.startswith('coupons/')) | set(A) | set(O))
    PRE = load(PREF, {}) or {}; Z0 = load(ODDS0, {}) or {}
    coupons, markets = {}, {}; FS = load(f'{WWW}/fsd/map.json', {}) or {}
    AGL = (load(f'{WWW}/live.json', {}) or {}).get('ag') or {}; KC = load(KCF, {}) or {}; AGK = load('/var/lib/smartbet/aglinks.json', {}) or {}
    for d in days:
        base = B.get(f'coupons/{d}')
        ag = A.get(d)
        if ag and ag.get('matches') and (not base or str(ag.get('updated', '')) > str(base.get('updated', ''))): base = ag
        ms = [dict(m) for m in ((base or {}).get('matches') or [])]
        upd = [str((base or {}).get('updated', ''))]
        byc = {m['c']: m for m in ms}
        mk = dict(((B.get(f'markets/{d}') or {}).get('m')) or {})
        od = O.get(d)
        if od and od.get('matches'):
            upd.append(str(od.get('updated', '')))
            for e in od['matches']:
                c = int(e.get('c') or 0)
                if c and not e.get('x'):
                    m = byc.get(c)
                    if not m:
                        m = {'c': c, 't': e['t'], 'l': e.get('l', ''), 'h': e['h'], 'a': e['a'], 'o': [], 'u': ''}
                        ms.append(m); byc[c] = m
                else:
                    c = pseudo(e.get('id'))
                    if not c: continue
                    m = byc.get(c)
                    if not m:
                        m = {'c': c, 'xo': 1, 't': e['t'], 'l': e.get('l', ''), 'h': e['h'], 'a': e['a'], 'o': [], 'u': ''}
                        ms.append(m); byc[c] = m
                if e.get('he'): m['he'], m['ae'] = e['he'], e.get('ae', '')
                m['oid'] = str(e.get('id', ''))
                if m.get('xo') and e.get('k'): m['k'] = int(e['k'])   # κωδικός που ήρθε μαζί με τον αγώνα (27/12)
                if len(e.get('o') or []) == 3: m['o'] = e['o']
                x = e.get('mk') or {}
                if x.get('dc') or x.get('ou') or x.get('gg'):
                    mk[str(c)] = {k: v for k, v in x.items() if v} | {'at': od.get('updated', '')}
        ms = [m for m in dedupe(drop_night(d, ms, mk, O), mk, {**(KC.get(d) or {}), **url_codes(ms)}) if not FRIENDLY(m.get('l', ''))]   # φιλικά: δεν τα έχουμε καθόλου
        ms = one_pair(d, ms, mk, {str(e.get('id', '')): str(e.get('st') or '').upper() for e in (od or {}).get('matches') or []}, FS)
        if not ms: continue
        try: put_codes(d, ms, AGL.get(d), KC)
        except Exception as e: print('kc', e)
        for m in ms:   # σελίδα και ονόματα στο Agones, όπως τα βρήκε ο server (agst.py, 27/12)
            x = AGK.get(f"{d}|{m['c']}")
            if x: m['u'] = x[0]; m['an'] = x[1:]
        hold_start(d, ms, mk, max(upd), PRE, Z0)
        coupons[d] = {'date': d, 'updated': max(upd), 'source': 'ΟΠΑΠ + Agones' if od else (base or {}).get('source', ''), 'matches': sorted(ms, key=lambda m: (1 if m.get('xo') else 0, m.get('kc') or m['c']))}
        if mk: markets[d] = {'date': d, 'm': mk, 'updated': max(upd)}
    doc = {'updated': max([c['updated'] for c in coupons.values()] or ['']), 'coupons': coupons, 'markets': markets}
    tmp = OUT + TMP
    json.dump(doc, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(tmp, OUT)
    try:
        old = min(days[-8:] or ['']); json.dump({k: v for k, v in KC.items() if k >= old}, open(KCF + TMP, 'w', encoding='utf-8'), separators=(',', ':')); os.replace(KCF + TMP, KCF)
        json.dump({k: v for k, v in PRE.items() if k >= old}, open(PREF + TMP, 'w', encoding='utf-8'), separators=(',', ':')); os.replace(PREF + TMP, PREF)
    except Exception as e: print('oddsk', e)
    try: first_odds(coupons, markets)
    except Exception as e: print('odds0', e)
    return doc

def lock_at(d, t):
    """Πότε κλειδώνουν οι προτάσεις ενός αγώνα (24/12): στις 11:00 της ημέρας του·
    όσοι παίζονται πριν τις 11:00, στις 22:00 της προηγούμενης. Ώρα Ελλάδας, χωρίς ζώνη."""
    from datetime import datetime, timedelta
    x = datetime.strptime(d, '%Y-%m-%d')
    return x + timedelta(hours=11) if str(t) >= '11:00' else x - timedelta(hours=2)

ODDS0 = f'{WWW}/data/odds0.json'
SEED0 = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'odds0_seed.json')
def first_odds(coupons, markets):
    """Η πρώτη απόδοση ΟΠΑΠ που είδαμε για κάθε αγώνα και αγορά (24/12): δεν ξαναλλάζει, η εφαρμογή δείχνει «↓ έπεσε από / ↑ ανέβηκε από».
    {μέρα: {κωδικός: {o: [1, Χ, 2], dc, ou15, ou, ou35, gg}}}. Μένουν από χθες και μετά. Δεν επηρεάζει ποσοστά ή προτάσεις."""
    Z = load(ODDS0); Z = Z if isinstance(Z, dict) else (load(SEED0, {}) or {})
    from datetime import datetime, timedelta, timezone
    old = (datetime.now(timezone.utc) + timedelta(hours=2) - timedelta(days=1)).date().isoformat()
    N = {}
    for d, c in coupons.items():
        if d < old: continue
        z, mk = Z.get(d) or {}, (markets.get(d) or {}).get('m') or {}; n = N[d] = {}
        for m in c['matches']:
            k = str(m['c'])
            e = dict(z.get(k) or z.get(str(m.get('xc') or '')) or {}); x = mk.get(k) or {}
            if not e.get('o') and len(m.get('o') or []) == 3 and all(m['o']): e['o'] = m['o']
            for q in ('dc', 'ou15', 'ou', 'ou35', 'gg'):
                if not e.get(q) and x.get(q) and all(x[q][::2] if q == 'dc' else x[q]): e[q] = x[q]
            if e: n[k] = e
    if N == Z: return
    json.dump(N, open(ODDS0 + TMP, 'w', encoding='utf-8'), separators=(',', ':')); os.replace(ODDS0 + TMP, ODDS0)

def coupons(B=None):
    """Για sbfs/fscollect: κουπόνι + αγορές ανά μέρα (ξαναχτίζει αν λείπει)."""
    d = load(OUT) or build()
    return d.get('coupons') or {}, d.get('markets') or {}

if __name__ == '__main__':
    d = build(); print({k: len(v['matches']) for k, v in d['coupons'].items()}, {k: len(v['m']) for k, v in d['markets'].items()})
