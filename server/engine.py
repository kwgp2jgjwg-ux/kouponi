# -*- coding: utf-8 -*-
"""Κουπόνι – μηχανή δεδομένων (v2).
Βάση: Agones.gr. Δεύτερη πηγή για τη βαθμολογία: SoccerStats.com.
Όλοι οι υπολογισμοί και οι έλεγχοι γίνονται εδώ, με κώδικα.

Χρήση από την ωριαία εργασία:
  python3 engine.py plan  DBDIR NOW_ISO            -> plan.json (τι να κατεβάσει)
  python3 engine.py check RAWFILE KIND             -> ok | retry:<λόγος>
  python3 engine.py run   DBDIR RAWDIR OUTDIR NOW_ISO -> OUTDIR/*.json + report.txt
DBDIR: coupons_<D>.json, markets_<D>.json, stats.json, standings.json, targets.json (μορφή {"data":...} ή σκέτο)
RAWDIR: plan.json + <id>.txt για κάθε λήψη.
"""
import json, os, re, sys, unicodedata
from collections import Counter
from datetime import date, datetime, timedelta, timezone

ATH = timezone(timedelta(hours=2))  # Ελλάδα, χειμερινή ώρα (Δεκ–Μαρ)
SS = 'https://www.soccerstats.com/en-gb/leagues/'

# Agones διοργάνωση -> (1η κατηγορία;, θέσεις ανόδου/μπαράζ, σελίδα SoccerStats)
LEAGUES = {
 'ΑΓΓΛΙΑ: Πρέμιερ Λιγκ': (True, 0, 'england/premier-league/england'),
 'ΑΓΓΛΙΑ: Τσάμπιονσιπ': (False, 6, 'england/championship/england2'),
 'ΑΓΓΛΙΑ: Λιγκ 1': (False, 6, 'england/league-one/england3'),
 'ΑΓΓΛΙΑ: Λιγκ 2': (False, 7, 'england/league-two/england4'),
 'ΑΓΓΛΙΑ: Νάσιοναλ Λιγκ': (False, 7, 'england/national-league/england5'),
 'ΣΚΩΤΙΑ: Πρέμιερσιπ': (True, 0, 'scotland/premiership/scotland'),
 'ΣΚΩΤΙΑ: Τσάμπιονσιπ': (False, 4, 'scotland/championship/scotland2'),
 'ΣΚΩΤΙΑ: Λιγκ 1': (False, 4, 'scotland/league-one/scotland3'),
 'ΣΚΩΤΙΑ: Λιγκ 2': (False, 4, 'scotland/league-two/scotland4'),
 'ΒΟΡΕΙΑ ΙΡΛΑΝΔΙΑ: Πρέμιερσιπ': (True, 0, 'northern-ireland/nifl-premiership/northernireland'),
 'ΙΡΛΑΝΔΙΑ: Πρέμιερ Ντιβίζιον': (True, 0, 'ireland/premier-division/ireland'),
 'ΓΕΡΜΑΝΙΑ: Μπουντεσλίγκα': (True, 0, 'germany/bundesliga/germany'),
 'ΓΕΡΜΑΝΙΑ: 2. Μπουντεσλίγκα': (False, 3, 'germany/2-bundesliga/germany2'),
 'ΓΕΡΜΑΝΙΑ: 3. Λιγκα': (False, 3, 'germany/3-liga/germany3'),
 'ΙΣΠΑΝΙΑ: Λα Λίγκα': (True, 0, 'spain/laliga/spain'),
 'ΙΣΠΑΝΙΑ: Σεγούντα Ντιβιζιόν': (False, 6, 'spain/laliga2/spain2'),
 'ΙΤΑΛΙΑ: Σέριε Α': (True, 0, 'italy/serie-a/italy'),
 'ΙΤΑΛΙΑ: Σέριε Β': (False, 8, 'italy/serie-b/italy2'),
 'ΓΑΛΛΙΑ: Λιγκ 1': (True, 0, 'france/ligue-1/france'),
 'ΓΑΛΛΙΑ: Λιγκ 2': (False, 5, 'france/ligue-2/france2'),
 'ΟΛΛΑΝΔΙΑ: Ερεντιβίζιε': (True, 0, 'netherlands/eredivisie/netherlands'),
 'ΟΛΛΑΝΔΙΑ: Εέρστε Ντιβίζιε': (False, 8, 'netherlands/eerste-divisie/netherlands2'),
 'ΠΟΡΤΟΓΑΛΙΑ: Πριμέιρα Λίγκα': (True, 0, 'portugal/liga-portugal/portugal'),
 'ΠΟΡΤΟΓΑΛΙΑ: Λίγκα Προ': (False, 3, 'portugal/liga-portugal-2/portugal2'),
 'ΒΕΛΓΙΟ: Γιούπιλερ Λιγκ': (True, 0, 'belgium/pro-league/belgium'),
 'ΒΕΛΓΙΟ: 2η Κατηγορία': (False, 2, 'belgium/challenger-pro-league/belgium2'),
 'ΕΛΛΑΔΑ: Σούπερ Λιγκ 1': (True, 0, 'greece/super-league/greece'),
 'ΕΛΛΑΔΑ: Σούπερ Λιγκ 2': (False, 2, None),
 'ΤΟΥΡΚΙΑ: Σούπερ Λιγκ': (True, 0, 'turkey/super-lig/turkey'),
 'ΤΟΥΡΚΙΑ: 1η Κατηγορία': (False, 6, 'turkey/1-lig/turkey2'),
 'ΚΡΟΑΤΙΑ: 1η Κατηγορία': (True, 0, 'croatia/1-hnl/croatia'),
 'ΡΟΥΜΑΝΙΑ: Λίγκα 1': (True, 0, 'romania/liga-1/romania'),
 'ΟΥΓΓΑΡΙΑ: 1η Κατηγορία': (True, 0, 'hungary/nb-i/hungary'),
 'ΕΛΒΕΤΙΑ: Σούπερ Λιγκ': (True, 0, 'switzerland/super-league/switzerland'),
 'ΕΛΒΕΤΙΑ: Τσάλεντζ Λιγκ': (False, 2, 'switzerland/challenge-league/switzerland2'),
 'ΙΣΡΑΗΛ: Λίγκατ Χάαλ': (True, 0, 'israel/ligat-haal/israel'),
 'ΑΥΣΤΡΙΑ: Μπουντεσλίγκα': (True, 0, 'austria/bundesliga/austria'),
 'ΔΑΝΙΑ: Σουπερλίγκα': (True, 0, 'denmark/superligaen/denmark'),
 'ΚΥΠΡΟΣ: 1η Κατηγορία': (True, 0, 'cyprus/cyprus-league/cyprus'),
 'ΣΕΡΒΙΑ: Σούπερ Λίγκα': (True, 0, 'serbia/super-liga/serbia'),
 'ΒΟΥΛΓΑΡΙΑ: 1η Κατηγορία': (True, 0, 'bulgaria/parva-liga/bulgaria'),
 'ΒΟΣΝΙΑ-ΕΡΖΕΓΟΒΙΝΗ: 1η Κατηγορία': (True, 0, 'bosnia-and-herzegovina/premier-liga/bosnia'),
 'ΠΟΛΩΝΙΑ: Εκστράκλασα': (True, 0, 'poland/ekstraklasa/poland'),
 'ΤΣΕΧΙΑ: 1η Κατηγορία': (True, 0, 'czechia/1-liga/czechrepublic'),
 'ΣΛΟΒΑΚΙΑ: 1η Κατηγορία': (True, 0, 'slovakia/1-liga/slovakia'),
 'ΣΛΟΒΕΝΙΑ: 1η Κατηγορία': (True, 0, 'slovenia/prva-liga/slovenia'),
 'ΝΟΡΒΗΓΙΑ: Ελιτσέριεν': (True, 0, 'norway/eliteserien/norway'),
 'ΣΟΥΗΔΙΑ: Αλσβένσκαν': (True, 0, 'sweden/allsvenskan/sweden'),
}
# 2η κατηγορία χωρίς δική μας καταχώριση: θεωρείται χαμηλότερη, χωρίς ζώνη ανόδου
LOW_HINT = ('2. ', '3. ', 'Β ', "Β'", 'Τσάμπιονσιπ', 'Εέρστε', 'Λίγκα Προ', 'Τσάλεντζ', 'Σεγούντα', '2η ', '3η ', 'Λιγκ 2')

EURO = ['ΑΓΓΛΙΑ','ΣΚΩΤΙΑ','ΟΥΑΛΙΑ','ΒΟΡΕΙΑ ΙΡΛΑΝΔΙΑ','ΙΡΛΑΝΔΙΑ','ΓΕΡΜΑΝΙΑ','ΙΣΠΑΝΙΑ','ΙΤΑΛΙΑ','ΓΑΛΛΙΑ','ΟΛΛΑΝΔΙΑ','ΒΕΛΓΙΟ',
 'ΠΟΡΤΟΓΑΛΙΑ','ΤΟΥΡΚΙΑ','ΕΛΛΑΔΑ','ΚΥΠΡΟΣ','ΚΡΟΑΤΙΑ','ΣΕΡΒΙΑ','ΒΟΣΝΙΑ','ΣΛΟΒΕΝΙΑ','ΜΑΥΡΟΒΟΥΝΙΟ','ΑΛΒΑΝΙΑ','ΒΟΡΕΙΑ ΜΑΚΕΔΟΝΙΑ',
 'ΡΟΥΜΑΝΙΑ','ΒΟΥΛΓΑΡΙΑ','ΟΥΓΓΑΡΙΑ','ΑΥΣΤΡΙΑ','ΕΛΒΕΤΙΑ','ΔΑΝΙΑ','ΣΟΥΗΔΙΑ','ΝΟΡΒΗΓΙΑ','ΦΙΝΛΑΝΔΙΑ','ΙΣΛΑΝΔΙΑ','ΠΟΛΩΝΙΑ','ΤΣΕΧΙΑ',
 'ΣΛΟΒΑΚΙΑ','ΟΥΚΡΑΝΙΑ','ΡΩΣΙΑ','ΛΕΥΚΟΡΩΣΙΑ','ΙΣΡΑΗΛ','ΓΕΩΡΓΙΑ','ΑΡΜΕΝΙΑ','ΑΖΕΡΜΠΑΪΤΖΑΝ','ΚΑΖΑΚΣΤΑΝ','ΕΣΘΟΝΙΑ','ΛΕΤΟΝΙΑ',
 'ΛΙΘΟΥΑΝΙΑ','ΜΟΛΔΑΒΙΑ','ΛΟΥΞΕΜΒΟΥΡΓΟ','ΜΑΛΤΑ']
NOT_LEAGUE = re.compile(r'κύπελλ|κυπελλ|φιλικ|σούπερ καπ|super cup|τρόπαιο|champions league|europa|conference|τσάμπιονς λ|γιουρόπα|κόνφερενς', re.I)
EURO_COMP = re.compile(r'τσάμπιονς λ|γιουρόπα|κόνφερενς|champions league|europa league|conference league', re.I)

# ---------------- βοηθητικά ----------------
def norm(s):
    s = unicodedata.normalize('NFD', str(s or ''))
    s = ''.join(c for c in s if unicodedata.category(c) != 'Mn').lower().replace('ς', 'σ')
    return re.sub(r'[^a-z0-9α-ω]+', ' ', s).strip()

def is_euro(l):
    c = l.split(':')[0].strip()
    return any(c == x or c.startswith(x + ' ') or c.startswith(x + '-') for x in EURO) and not NOT_LEAGUE.search(l)

def league_info(l):
    if l in LEAGUES: return LEAGUES[l]
    return (not any(h in l for h in LOW_HINT), 0, None)

def mobile(u):
    # www.: το WebFetch δίνει για το agones.gr χωρίς www παλιό αποθηκευμένο αντίγραφο (π.χ. της προηγούμενης νύχτας)
    return u.replace('agones.gr/livescore/', 'agones.gr/m/livescore/').replace('://agones.gr/', '://www.agones.gr/')

def kickoff(d, t):
    y, m, dd = map(int, d.split('-')); hh, mm = map(int, t.split(':'))
    k = datetime(y, m, dd, hh, mm, tzinfo=ATH)
    return k + timedelta(days=1) if t < '05:00' else k

def pdate(s):
    d, m, y = s.strip().split('/'); return date(int(y), int(m), int(d))

def load(path, default=None):
    if not os.path.exists(path): return default
    txt = open(path, encoding='utf-8').read().strip()
    if not txt: return default
    try:
        o = json.loads(txt)
    except Exception:
        o = json.loads(txt.splitlines()[0])
    return o.get('data', o) if isinstance(o, dict) and 'data' in o and len(o) <= 6 else o

# ---------------- βαθμολογία ----------------
def parse_tables(text):
    T = {}
    for ln in text.splitlines():
        p = [x.strip() for x in ln.split(';')]
        if len(p) == 9 and re.fullmatch(r'\d+\s*[:\-]\s*\d+', p[8]):  # γκολ γραμμένα ως «18:3»
            p = p[:8] + re.split(r'\s*[:\-]\s*', p[8])
        if len(p) < 10 or not re.fullmatch(r'T\d+', p[0]): continue
        try:
            row = {'pos': int(p[1]), 'name': p[2], 'p': int(p[3]), 'pts': int(p[4]), 'w': int(p[5]), 'd': int(p[6]),
                   'l': int(p[7]), 'gf': int(p[8]), 'ga': int(p[9])}
        except ValueError:
            continue
        T.setdefault(p[0], []).append(row)
    return T

def build_tables(T):
    """Επιστρέφει (σύνολο, εντός, εκτός, προβλήματα). Ο συνολικός = αυτός με τους περισσότερους αγώνες.
    Εντός/εκτός: η ομάδα του εντός έχει τόσες νίκες όσες ήττες το εκτός (κάθε αγώνας μετρά μία φορά σε καθέναν)."""
    if len(T) != 3: return None, None, None, [f'βρέθηκαν {len(T)} πίνακες αντί για 3']
    order = [T[k] for k in sorted(T, key=lambda k: int(k[1:]))]  # σειρά της σελίδας: ΣΥΝΟΛΟ, ΕΝΤΟΣ, ΕΚΤΟΣ
    tabs = sorted(order, key=lambda t: sum(r['p'] for r in t), reverse=True)
    total, a, b = tabs
    page_order = tabs[0] is order[0]  # ο πρώτος πίνακας της σελίδας είναι ο συνολικός → κρατήθηκε η σειρά των καρτελών
    names = [r['name'] for r in total]
    if len(set(names)) != len(names): return None, None, None, ['διπλή ομάδα στη βαθμολογία']
    if {r['name'] for r in a} != set(names) or {r['name'] for r in b} != set(names):
        return None, None, None, ['οι τρεις πίνακες δεν έχουν τις ίδιες ομάδες']
    probs = []
    # Εντός έδρας: οι γηπεδούχοι κερδίζουν πιο συχνά σε όλη τη λίγκα. Επιβεβαίωση: W(εντός)=L(εκτός), GF(εντός)=GA(εκτός)
    cand = []
    for home, away in ((a, b), (b, a)):
        if sum(r['w'] for r in home) == sum(r['l'] for r in away) and sum(r['gf'] for r in home) == sum(r['ga'] for r in away) \
           and sum(r['d'] for r in home) == sum(r['d'] for r in away):
            cand.append((home, away))
    if len(cand) == 2 and page_order:
        cand = [(order[1], order[2])]  # οι καρτέλες της σελίδας λένε ποιος είναι εντός (η «οι γηπεδούχοι κερδίζουν πιο συχνά» δεν ισχύει παντού, π.χ. Ολλανδία)
    if len(cand) == 2:
        cand.sort(key=lambda x: sum(r['w'] for r in x[0]) - sum(r['w'] for r in x[1]), reverse=True)
        if sum(r['w'] for r in cand[0][0]) == sum(r['w'] for r in cand[0][1]): cand = []
    if not cand: return None, None, None, ['δεν επιβεβαιώνεται ποιος πίνακας είναι εντός και ποιος εκτός']
    home, away = cand[0]
    H = {r['name']: r for r in home}; A = {r['name']: r for r in away}
    for r in total:
        if r['w'] + r['d'] + r['l'] != r['p']: probs.append(f"{r['name']}: Ν+Ι+Η ≠ αγώνες")
        if r['pts'] > 3 * r['w'] + r['d'] or r['pts'] < 3 * r['w'] + r['d'] - 15: probs.append(f"{r['name']}: βαθμοί ≠ 3Ν+Ι")
        for k in ('p', 'w', 'd', 'l', 'gf', 'ga'):
            if H[r['name']][k] + A[r['name']][k] != r[k]:
                probs.append(f"{r['name']}: εντός+εκτός ≠ σύνολο"); break
    if sorted(r['pos'] for r in total) != list(range(1, len(total) + 1)): probs.append('θέσεις με κενά ή διπλές')
    srt = sorted(total, key=lambda r: r['pos'])
    for x, y in zip(srt, srt[1:]):
        if y['pts'] > x['pts']: probs.append(f"σειρά βαθμών λάθος ({x['name']} / {y['name']})"); break
    if sum(r['w'] for r in total) != sum(r['l'] for r in total): probs.append('συνολικές νίκες ≠ ήττες')
    if sum(r['gf'] for r in total) != sum(r['ga'] for r in total): probs.append('γκολ υπέρ ≠ κατά')
    return total, home, away, probs

def parse_ss(text):
    rows, last = [], ''
    for ln in text.splitlines():
        p = [x.strip() for x in ln.split(';')]
        if p and p[0] == 'LAST': last = ';'.join(p[1:]); continue
        if len(p) < 9: continue
        try:
            rows.append({'pos': int(p[0]), 'name': p[1], 'p': int(p[2]), 'pts': int(p[3]), 'w': int(p[4]), 'd': int(p[5]),
                         'l': int(p[6]), 'gf': int(p[7]), 'ga': int(p[8])})
        except ValueError:
            continue
    return rows, last

KEY = lambda r: (r['p'], r['pts'], r['w'], r['d'], r['l'], r['gf'], r['ga'])

KEYR = lambda r: (r['p'], r['w'], r['d'], r['l'], r['gf'], r['ga'])

def cross(total, ss):
    """Σύγκριση χωρίς ονόματα: κάθε ομάδα = (αγώνες, Ν, Ι, Η, γκολ υπέρ, κατά) και βαθμοί.
    Αν συμφωνούν όλα τα αποτελέσματα και διαφέρουν μόνο βαθμοί όπου το Agones έχει αφαίρεση ποινής, δεκτό."""
    if not ss: return 'none', 'η δεύτερη πηγή δεν διαβάστηκε'
    if len(ss) != len(total): return 'fail', f'διαφορετικό πλήθος ομάδων ({len(total)} έναντι {len(ss)})'
    same = sum((Counter(map(KEY, total)) & Counter(map(KEY, ss))).values())
    if same == len(total): return 'ok', 'ίδια βαθμολογία στο Agones και στο SoccerStats'
    same_r = sum((Counter(map(KEYR, total)) & Counter(map(KEYR, ss))).values())
    if same_r == len(total):
        ssp = {}
        for r in ss: ssp.setdefault(KEYR(r), []).append(r['pts'])
        ded = []
        for r in total:
            full = 3 * r['w'] + r['d']
            if r['pts'] < full and full in ssp.get(KEYR(r), []): ded.append(f"{r['name']} −{full - r['pts']}")
            elif r['pts'] not in ssp.get(KEYR(r), []): return 'fail', f"διαφορά βαθμών στην ομάδα {r['name']}"
        return 'ok', 'ίδια αποτελέσματα στο Agones και στο SoccerStats· ποινή αφαίρεσης βαθμών (Agones): ' + ', '.join(ded)
    ga, gb = sum(r['p'] for r in total), sum(r['p'] for r in ss)
    if ga > gb and same_r >= len(total) - (ga - gb):
        return 'ahead', f'το Agones έχει ήδη {(ga-gb)//2} αγώνα/ες που δεν πέρασε ακόμη το SoccerStats· οι υπόλοιπες ομάδες ίδιες'
    if gb > ga: return 'stale', f'το Agones είναι πίσω ({(gb-ga)//2} αγώνες)'
    return 'fail', f'διαφωνία: ίδιες μόνο {same_r}/{len(total)} ομάδες'

def apply_cross(rec, ss_text):
    ss, last = parse_ss(ss_text or '')
    c, msg = cross(rec['total'], ss)
    rec['cross'] = c; rec['check'] = msg
    rec['src'] = ['Agones.gr']
    if c in ('ok', 'ahead'):
        rec['status'] = 'ok'; rec['src'].append('SoccerStats.com'); rec.pop('why', None)
    elif c == 'stale' and int(re.search(r'\((\d+)', msg).group(1)) <= 2:
        rec['status'] = 'one'; rec['check'] = msg + ' — κρατιέται η βαθμολογία του Agones (ελέγχθηκε εσωτερικά)· ξαναελέγχεται στην επόμενη ενημέρωση'; rec.pop('why', None)
    elif c == 'none':
        rec['status'] = 'one'; rec['check'] = 'ελέγχθηκε μόνο εσωτερικά (το SoccerStats δεν διαβάστηκε· ξαναδοκιμάζεται)'; rec.pop('why', None)
    else:
        rec['status'] = 'fail'; rec['why'] = msg
    return rec

def league_record(l, tables_text, ss_text, coupon_names, now_iso):
    top, spots, ssp = league_info(l)
    rec = {'l': l, 'top': top, 'spots': spots, 'at': now_iso, 'src': ['Agones.gr']}
    T = parse_tables(tables_text or '')
    total, home, away, probs = build_tables(T)
    if total is None or probs:
        rec.update(status='fail', why='; '.join(probs[:3]))
        return rec
    tn = {norm(r['name']) for r in total}
    miss = [n for n in coupon_names if norm(n) not in tn]
    if miss:
        rec.update(status='fail', why='ομάδες του κουπονιού που λείπουν από τη βαθμολογία: ' + ', '.join(miss[:5]))
        return rec
    rec.update(total=sorted(total, key=lambda r: r['pos']), home={r['name']: [r['w'], r['d'], r['l'], r['gf'], r['ga']] for r in home},
               away={r['name']: [r['w'], r['d'], r['l'], r['gf'], r['ga']] for r in away})
    if ssp:
        apply_cross(rec, ss_text)
    else:
        rec['status'] = 'one'; rec['cross'] = 'n/a'
        rec['check'] = 'μία πηγή (Agones)· ελέγχθηκε εσωτερικά: βαθμοί, εντός+εκτός=σύνολο'
    return rec

# ---------------- αγώνας: φόρμα, έδρα, προϊστορία, Ευρώπη ----------------
def parse_rows(text):
    rows, seen = [], set()
    for ln in text.splitlines():
        p = [x.strip() for x in ln.strip().split(';')]
        if p: p[0] = p[0].replace('SECTION', '').strip()
        if len(p) < 7 or p[0] not in ('A', 'B', 'C'): continue
        try: dt = pdate(p[1])
        except Exception: continue
        hg = int(p[4]) if p[4].isdigit() else None
        ag = int(p[5]) if p[5].isdigit() else None
        r = {'s': p[0], 'd': dt, 'h': p[2], 'a': p[3], 'hg': hg, 'ag': ag, 'comp': ';'.join(p[6:])}
        k = (r['s'], r['d'], r['h'], r['a'])
        if k in seen: continue  # ίδια γραμμή δύο φορές (π.χ. από δεύτερο κομμάτι σελίδας)
        seen.add(k); rows.append(r)
    return rows

def res(r, team):
    gf, ga = (r['hg'], r['ag']) if r['h'] == team else (r['ag'], r['hg'])
    return 'Ν' if gf > ga else 'Ι' if gf == ga else 'Η'

def is_league(comp, league):
    short = league.split(':', 1)[1].strip() if ':' in league else league
    return any(comp == x or comp.startswith(x + ':') for x in (league, short))

def compute(text, m, mday):
    """m: {h,a,l}. mday: ημερομηνία αγώνα. Μόνο αγώνες πριν από την ημέρα του αγώνα."""
    allr = parse_rows(text)
    H, W = m['h'], m['a']
    A = [r for r in allr if r['s'] == 'A']; B = [r for r in allr if r['s'] == 'B']; C = [r for r in allr if r['s'] == 'C']
    if any(H not in (r['h'], r['a']) for r in A): return None, 'λάθος γραμμές γηπεδούχου'
    if any(W not in (r['h'], r['a']) for r in B): return None, 'λάθος γραμμές φιλοξενούμενου'
    if any({r['h'], r['a']} != {H, W} for r in C): return None, 'λάθος γραμμές προϊστορίας'
    eu = {}
    for team, rs in ((H, A), (W, B)):
        ev = sorted({(r['d'], r['comp']) for r in rs if EURO_COMP.search(r['comp']) and 0 < abs((r['d'] - mday).days) <= 3})
        if ev: eu[team] = [[d.isoformat(), c] for d, c in ev]
    done = lambda rs: [r for r in rs if r['d'] < mday and r['hg'] is not None and r['ag'] is not None]
    A, B, C = done(A), done(B), done(C)
    lg = lambda rs: sorted([r for r in rs if is_league(r['comp'], m['l'])], key=lambda r: r['d'])
    LA, LB = lg(A), lg(B)
    if len(LA) < 6 or len(LB) < 6: return None, f'λίγα ματς πρωταθλήματος ({len(LA)}/{len(LB)})'
    form = lambda rs, t: ''.join(res(r, t) for r in rs[-8:])
    hh = [r for r in LA if r['h'] == H][-8:]; ah = [r for r in LB if r['a'] == W][-8:]
    gfa = lambda rs, t: [sum(r['hg'] if r['h'] == t else r['ag'] for r in rs), sum(r['ag'] if r['h'] == t else r['hg'] for r in rs)]
    h2 = sorted([r for r in C if 'Φιλικ' not in r['comp']], key=lambda r: r['d'])[-10:]
    hx = {'n': len(h2), 'w': 0, 'd': 0, 'l': 0, 'vn': 0, 'vw': 0, 'vd': 0, 'vl': 0}
    for r in h2:
        k = {'Ν': 'w', 'Ι': 'd', 'Η': 'l'}[res(r, H)]; hx[k] += 1
        if r['h'] == H: hx['vn'] += 1; hx['v' + k] += 1
    # πλήρης λίστα πρωταθλήματος (για έλεγχο με τη βαθμολογία)
    rec = lambda rs, t: [sum(res(r, t) == x for r in rs) for x in 'ΝΙΗ']
    def season(rs):  # v2.26: μόνο η τρέχουσα σεζόν (κόβει στο πρώτο κενό 45+ ημερών) για τον έλεγχο με τη βαθμολογία
        out = list(rs)
        for i in range(len(rs) - 1, 0, -1):
            if (rs[i]['d'] - rs[i - 1]['d']).days > 45: out = rs[i:]; break
        return out
    SA, SB = season(LA), season(LB)
    return {'hf': form(LA, H), 'af': form(LB, W), 'hh': form(hh, H), 'ah': form(ah, W),
            'hfg': gfa(LA[-8:], H), 'afg': gfa(LB[-8:], W), 'hhg': gfa(hh, H), 'ahg': gfa(ah, W),
            'h2h': hx, 'h2hl': [f"{r['d'].strftime('%d/%m/%Y')} {r['h']} {r['hg']}-{r['ag']} {r['a']}" for r in h2[::-1][:6]],
            'eu': eu, 'nA': len(LA), 'nB': len(LB),
            'hhl': [gfa([r], H) for r in hh], 'ahl': [gfa([r], W) for r in ah],
            'h2hs': [gfa([r], H) + [1 if r['h'] == H else 0] for r in h2],
            '_allH': rec([r for r in SA if r['h'] == H], H), '_allA': rec([r for r in SB if r['a'] == W], W),
            '_nH': len(SA), '_nA': len(SB), 'src': 'agones'}, None

def parse_odds(text):
    o = {}
    for ln in text.splitlines():
        p = [x.strip() for x in ln.split(';')]
        if len(p) >= 3 and p[0] == 'ODDS':
            try: o[p[1]] = float(p[2].replace(',', '.'))
            except ValueError: pass
    return o

def check_markets(o, m):
    need = ['1', 'X', '2', '1X', '12', 'X2', 'Over', 'Under', 'Goal', 'No Goal', '0-1 Goals', '2-3 Goals', '4-6 Goals', '7+ Goals']
    if any(k not in o or not o[k] > 1 for k in need): return None, 'λείπουν αποδόσεις'
    s = 1 / o['1'] + 1 / o['X'] + 1 / o['2']
    if not 1.02 < s < 1.20: return None, 'λάθος 1Χ2'
    if m.get('o') and len(m['o']) == 3 and any(abs(a - b) > 0.25 * a for a, b in zip(m['o'], (o['1'], o['X'], o['2']))):
        return None, '1Χ2 σελίδας ≠ κουπονιού'
    p = [1 / o['1'] / s, 1 / o['X'] / s, 1 / o['2'] / s]
    for k, q in (('1X', p[0] + p[1]), ('12', p[0] + p[2]), ('X2', p[1] + p[2])):
        if not 0.85 <= o[k] / (1 / q) <= 1.03: return None, 'λάθος διπλή ευκαιρία'
    if not 1.02 < 1 / o['Over'] + 1 / o['Under'] < 1.20: return None, 'λάθος Over/Under'
    if not 1.02 < 1 / o['Goal'] + 1 / o['No Goal'] < 1.20: return None, 'λάθος GG/NG'
    g = [o['0-1 Goals'], o['2-3 Goals'], o['4-6 Goals'], o['7+ Goals']]
    sg = sum(1 / x for x in g)
    if not 1.02 < sg < 1.30: return None, 'λάθος εύρος γκολ'
    pu = (1 / o['Under']) / (1 / o['Over'] + 1 / o['Under']); p01 = (1 / g[0]) / sg; p23 = (1 / g[1]) / sg
    if not (p01 - 0.03 <= pu <= p01 + p23 + 0.03): return None, 'Under ασύμβατο με εύρος γκολ'
    return {'dc': [o['1X'], o['12'], o['X2']], 'ou': [o['Over'], o['Under']], 'gg': [o['Goal'], o['No Goal']], 'g': g}, None

def check_text(text, kind):
    """Γρήγορος έλεγχος μιας λήψης για να ξέρει η εργασία αν πρέπει να ξαναδιαβάσει."""
    if kind == 'tables':
        t, h, a, pr = build_tables(parse_tables(text))
        return 'ok' if t and not pr else 'retry:' + ('; '.join(pr[:2]) or 'χωρίς πίνακες')
    if kind == 'ss':
        rows, _ = parse_ss(text)
        return 'ok' if len(rows) >= 8 else 'retry:λίγες γραμμές'
    if kind == 'fs':
        return 'ok' if (parse_fs(text) or 'NONE' in text) else 'retry:χωρίς γραμμές'
    if kind == 'mb':
        return 'ok' if (parse_mb(text)[0] or 'NONE' in text or parse_mb(text)[1] is not None) else 'retry:χωρίς γραμμές'
    if kind == 'money':
        return 'ok' if (parse_money(text) or 'NONE' in text) else 'retry:χωρίς γραμμές'
    if kind == 'tips':
        return 'ok' if ('TIP;' in text or 'NONE' in text) else 'retry:χωρίς γραμμές'
    if kind == 'results':
        return 'ok' if (parse_scores(text) or 'NONE' in text) else 'retry:χωρίς γραμμές'
    if kind == 'match':
        rows = parse_rows(text); o = parse_odds(text)
        return 'ok' if len([r for r in rows if r['s'] in 'AB']) >= 12 and len(o) >= 3 else 'retry:λίγες γραμμές ή αποδόσεις'
    return 'ok'

# ---------------- λίστα παρακολούθησης ----------------
RULE = {'top': 3, 'gap': 6, 'form_ppg': 2.0, 'hot_ppg': 2.25, 'v': 'strict'}  # 18 βαθμοί στους 8 = π.χ. 6Ν-0Ι-2Η ή 5Ν-3Ι

def pts(f): return sum({'Ν': 3, 'Ι': 1}.get(c, 0) for c in f)

def watch_league(rec, forms):
    """v2.32 – αυστηρή λίστα (ο χρήστης: «αυτές που κυνηγάνε πρωτάθλημα, αυτές που πάνε τρένο σε νίκες», 20–40 ομάδες).
    Κυνηγά τίτλο/άνοδο: 1η–3η θέση και έως 6 β. από την κορυφή, ΚΑΙ φόρμα 2+ β./αγώνα στους 8 τελευταίους με 2+ νίκες στους 4 τελευταίους.
    Τρένο: 2,25+ β./αγώνα στους 8 τελευταίους, στο πρώτο τέταρτο της βαθμολογίας, χωρίς ήττα στους 3 τελευταίους.
    Χωρίς στοιχεία φόρμας: δεν μπαίνει (ό,τι δεν επιβεβαιώνεται δεν εμφανίζεται).
    forms: {όνομα: φόρμα 8 αγώνων πρωταθλήματος}."""
    if rec.get('status') not in ('ok', 'one'): return []
    srt = sorted(rec['total'], key=lambda r: r['pos']); lead = srt[0]['pts']; n = len(srt)
    out = []
    for r in srt:
        f = forms.get(r['name'], '')
        gap = lead - r['pts']; why = []
        if len(f) >= 6:
            p8 = pts(f) / len(f); w4 = f[-4:].count('Ν')
            chase = r['pos'] <= 3 and gap <= 6 and p8 >= 2.0 and w4 >= 2
            hot = p8 >= 2.25 and r['pos'] <= max(4, n // 4) and 'Η' not in f[-3:]
            if not (chase or hot): continue
            if chase: why.append('1η θέση' if gap == 0 and r['pos'] == 1 else f"{r['pos']}η, {gap} β. από την κορυφή" if gap else f"{r['pos']}η, ισόβαθμη με την 1η")
            if hot: why.append(f"τρένο: {f.count('Ν')}Ν {f.count('Ι')}Ι {f.count('Η')}Η στα {len(f)}, χωρίς ήττα στα 3 τελευταία")
            else: why.append(f"φόρμα {f.count('Ν')}Ν {f.count('Ι')}Ι {f.count('Η')}Η στα {len(f)}")
        else:
            continue  # χωρίς επιβεβαιωμένη φόρμα δεν μπαίνει (μπαίνει μόλις έρθουν τα στοιχεία του επόμενου αγώνα της)
        out.append({'name': r['name'], 'pos': r['pos'], 'pts': r['pts'], 'p': r['p'], 'w': r['w'], 'd': r['d'], 'l': r['l'],
                    'gf': r['gf'], 'ga': r['ga'], 'gap': gap, 'why': why, 'form': f,
                    'home': rec['home'].get(r['name']), 'away': rec['away'].get(r['name'])})
    return out

RULES_CFG = {}  # από το έγγραφο config/rules (αλλαγές που ενέκρινε ο χρήστης)

# ---------------- πρόταση για κάθε αγώνα ομάδας της λίστας ----------------
def ppg(f): return pts(f) / len(f) if f else 0.0
def rec_s(f): return f"{f.count('Ν')}Ν {f.count('Ι')}Ι {f.count('Η')}Η"

def decide(m, st, rec, watch_names, mkt):
    """Κανόνες με πραγματικά νούμερα. Επιστρέφει dict με verdict, pick, λόγους, προειδοποιήσεις."""
    H, A = m['h'], m['a']
    wh, wa = norm(H) in watch_names, norm(A) in watch_names
    strong_h = ppg(st['hf']) + ppg(st['hh']) >= ppg(st['af']) + ppg(st['ah'])
    side = ('h' if strong_h else 'a') if wh == wa else ('h' if wh else 'a')  # v2.25: χωρίς ομάδα της λίστας, η πιο δυνατή ομάδα
    T, O = (H, A) if side == 'h' else (A, H)
    tf, of = (st['hf'], st['af']) if side == 'h' else (st['af'], st['hf'])
    tv, ov = (st['hh'], st['ah']) if side == 'h' else (st['ah'], st['hh'])
    tvg, ovg = (st['hhg'], st['ahg']) if side == 'h' else (st['ahg'], st['hhg'])
    hx = dict(st['h2h'])
    if side == 'a':  # από τη μεριά της ομάδας μας
        hx = {'n': hx['n'], 'w': hx['l'], 'd': hx['d'], 'l': hx['w'], 'vn': hx['vn'], 'vw': hx['vl'], 'vd': hx['vd'], 'vl': hx['vw']}
    tab = {r['name']: r for r in (rec or {}).get('total', [])}
    tr, orr = tab.get(T), tab.get(O)
    lead = rec['total'][0]['pts'] if rec and rec.get('total') else None
    reasons, warns = [], []
    venue = 'εντός' if side == 'h' else 'εκτός'
    reasons.append(f"{T}: {rec_s(tf)} στα {len(tf)} τελευταία πρωταθλήματος · {venue} {rec_s(tv)} στα {len(tv)} ({tvg[0]}-{tvg[1]} γκολ)")
    reasons.append(f"{O}: {rec_s(of)} στα {len(of)} · {'εκτός' if side == 'h' else 'εντός'} {rec_s(ov)} στα {len(ov)} ({ovg[0]}-{ovg[1]} γκολ)")
    if tr and orr: reasons.append(f"Βαθμολογία: {T} {tr['pos']}η ({tr['pts']} β.) · {O} {orr['pos']}η ({orr['pts']} β.)")
    if hx['n']:
        reasons.append(f"Προϊστορία: {hx['n']} αγώνες {hx['w']}Ν {hx['d']}Ι {hx['l']}Η για {T}" + (f" · σε αυτό το γήπεδο {hx['vw']}Ν {hx['vd']}Ι {hx['vl']}Η" if hx['vn'] else ''))
    # προειδοποιήσεις
    top_match = norm(O) in watch_names
    if top_match: warns.append('Αγώνας κορυφής: ο αντίπαλος είναι κι αυτός στη λίστα παρακολούθησης')
    h2h_bad = hx['n'] >= 4 and hx['w'] * 4 <= hx['n'] and hx['l'] >= hx['w']
    venue_bad = hx['vn'] >= 3 and hx['vw'] == 0
    if h2h_bad: warns.append(f"Κακή προϊστορία: {hx['w']} νίκες σε {hx['n']} αγώνες")
    if venue_bad: warns.append(f"Δεν έχει κερδίσει σε αυτό το γήπεδο στις {hx['vn']} τελευταίες")
    eu = (st.get('eu') or {}).get(T)
    if eu: warns.append('Ευρώπη ' + ', '.join(f"{d[8:10]}/{d[5:7]} ({c.split(':')[-1].strip()})" for d, c in eu) + ' — πιθανό ροτέισον')
    if len(tf) >= 3 and 'Ν' not in tf[-3:]: warns.append(f"Χωρίς νίκη στα 3 τελευταία ({tf[-3:]})")
    # δείκτες
    a1, a2 = ppg(tf), ppg(of)
    v1, v2 = ppg(tv), ppg(ov)
    diff = (a1 - a2) + (v1 - v2)
    n_tv = len(tv)
    gpg = lambda g, n: (g[0] + g[1]) / n if n else 0
    goals = (gpg(tvg, len(tv)) + gpg(ovg, len(ov))) / 2
    data = {'side': side, 'team': T, 'opp': O, 'ppg': [round(a1, 2), round(a2, 2)], 'vppg': [round(v1, 2), round(v2, 2)],
            'diff': round(diff, 2), 'goals': round(goals, 2), 'h2h': hx}
    win, dc = ('1', '1Χ') if side == 'h' else ('2', 'Χ2')
    hard = h2h_bad or venue_bad
    gate_win = a1 >= 2.0 and v1 >= (2.0 if side == 'h' else 1.75) and n_tv >= 4 and a2 <= 1.5 and v2 <= 1.5 and diff >= 1.5 and not warns
    gate_dc = a1 >= 1.6 and v1 >= 1.5 and diff >= (0.8 if top_match or eu else 0.5) and not hard
    if 'hhl' not in st:  # παλιά στατιστικά χωρίς λίστες αγώνων: παλιός κανόνας
        res = _decide_old(st, T, venue, a1, a2, v1, v2, diff, goals, tv, ov, tvg, ovg, win, dc, gate_win, gate_dc, reasons, warns, data)
        if res['verdict'] == 'play':
            odd, est = pick_odd(m, mkt, res['pick'])  # παλιός κανόνας: μόνο το κάτω όριο 1.30
            if odd and odd < 1.30:
                res['verdict'] = 'low'; res['reasons'][0] += f" — χαμηλή απόδοση ({'≈' if est else ''}{odd})"
        return res
    # λίστες αγώνων από τη μεριά της ομάδας μας: (γκολ υπέρ, γκολ κατά)
    tl = [tuple(x) for x in (st['hhl'] if side == 'h' else st['ahl'])]
    ol = [(x[1], x[0]) for x in (st['ahl'] if side == 'h' else st['hhl'])]   # αγώνες αντιπάλου, γυρισμένοι στη δική μας μεριά
    hl = [(x[0], x[1]) if side == 'h' else (x[1], x[0]) for x in st.get('h2hs', [])]
    EV = {win: lambda f, a: f > a, dc: lambda f, a: f >= a, 'Over 1.5': lambda f, a: f + a >= 2,
          'Over 2.5': lambda f, a: f + a >= 3, 'GG': lambda f, a: f > 0 and a > 0}
    def freq(k):
        parts = []
        for lbl, L in ((f"{T} {venue}", tl), (f"{O} {'εκτός' if side == 'h' else 'εντός'}", ol), ('προϊστορία', hl)):
            if lbl == 'προϊστορία' and len(L) < 4: continue
            if not L: continue
            parts.append((lbl, sum(EV[k](f, a) for f, a in L), len(L)))
        if len(parts) < 2: return None, parts
        return sum(x / n for _, x, n in parts) / len(parts), parts
    # αποδόσεις & πιθανότητα αγοράς
    o = m.get('o') or []
    def market(k):
        if k in ('1', '2') and len(o) == 3:
            s3 = sum(1 / x for x in o); i = 0 if k == '1' else 2
            return o[i], (1 / o[i]) / s3, False
        if not mkt: return None, None, False
        if k in ('1Χ', 'Χ2') and len(o) == 3 and mkt.get('dc'):
            s3 = sum(1 / x for x in o); p3 = [1 / x / s3 for x in o]
            return mkt['dc'][0 if k == '1Χ' else 2], (p3[0] + p3[1]) if k == '1Χ' else (p3[1] + p3[2]), False
        if k == 'Over 2.5' and mkt.get('ou'):
            so = sum(1 / x for x in mkt['ou']); return mkt['ou'][0], (1 / mkt['ou'][0]) / so, False
        if k == 'GG' and mkt.get('gg'):
            sg = sum(1 / x for x in mkt['gg']); return mkt['gg'][0], (1 / mkt['gg'][0]) / sg, False
        if k == 'Over 1.5' and mkt.get('g') and mkt.get('ou'):
            sg = sum(1 / x for x in mkt['g']); p = 1 - (1 / mkt['g'][0]) / sg; so = sum(1 / x for x in mkt['ou'])
            return max(1.01, round(1 / (p * so), 2)), p, True
        return None, None, False
    both_score = min(tvg[0] / max(1, len(tv)), ovg[0] / max(1, len(ov))) >= 1.0
    gates = {win: gate_win, dc: gate_dc, 'Over 2.5': goals >= 2.8, 'Over 1.5': goals >= 2.4, 'GG': both_score}
    R = RULES_CFG.get('need') or {}
    need = {win: R.get('win', 0.55), dc: R.get('dc', 0.75), 'Over 2.5': R.get('o25', 0.6), 'Over 1.5': R.get('o15', 0.75), 'GG': R.get('gg', 0.6)}
    off = set(RULES_CFG.get('off') or [])
    for kk, nm in ((win, 'win'), (dc, 'dc'), ('Over 2.5', 'o25'), ('Over 1.5', 'o15'), ('GG', 'gg')):
        if nm in off: gates[kk] = False
    cands = []
    for k in (win, dc, 'Over 2.5', 'GG', 'Over 1.5'):
        p, parts = freq(k)
        if p is None or not gates[k] or p < need[k] or any(x / n < 0.5 for _, x, n in parts): continue
        odd, pm, est = market(k)
        cands.append({'k': k, 'p': round(p, 3), 'parts': [[l, x, n] for l, x, n in parts], 'odd': odd, 'pm': round(pm, 3) if pm else None,
                      'est': est, 'val': round(p * odd - 1, 3) if odd else None})
    # v2.28: πιθανότητα νίκης σαν αναλυτής: έδρα/εκτός της ομάδας, ήττες του αντιπάλου, προϊστορία, διαφορά δυναμικότητας
    if 'win' not in off and not hard and a1 >= a2 and v1 >= v2 and len(tl) >= 4 and len(ol) >= 4:
        wr_t = sum(f > a for f, a in tl) / len(tl); lr_o = sum(f > a for f, a in ol) / len(ol)
        s_f = max(0.0, min(1.0, 0.5 + diff / 4))
        W = [(0.35, wr_t), (0.20, lr_o), (0.25, s_f)]
        if hx['n'] >= 4: W.append((0.20, hx['w'] / hx['n']))
        pwin = sum(w * x for w, x in W) / sum(w for w, _ in W)
        if pwin >= R.get('win2', 0.65):
            cands = [c for c in cands if c['k'] != win]
            odd, pm, est = market(win)
            parts_w = [[f"{T} νίκες {venue}", sum(f > a for f, a in tl), len(tl)], [f"{O} ήττες {'εκτός' if side == 'h' else 'εντός'}", sum(f > a for f, a in ol), len(ol)]]
            if hx['n'] >= 4: parts_w.append(['προϊστορία νίκες', hx['w'], hx['n']])
            cands.insert(0, {'k': win, 'p': round(pwin, 3), 'parts': parts_w, 'odd': odd, 'pm': round(pm, 3) if pm else None, 'est': est, 'val': None, 'model': True})
    MIN = RULES_CFG.get('min_odd', 1.30)
    # v2.23: η επιλογή βγαίνει ΜΟΝΟ από τα στοιχεία: ό,τι συνέβη πιο συχνά στους πραγματικούς αγώνες.
    # Η απόδοση δεν κρίνει την επιλογή· απλώς δεν προτείνουμε κάτι κάτω από 1.30.
    # v2.28: σειρά πρόβλεψης σαν αναλυτής: νίκη > Over 2.5 > GG > διπλή ευκαιρία > Over 1.5.
    # Όταν τα στοιχεία δίνουν νίκη, ΔΕΝ πέφτουμε σε «ασφάλειες» (1Χ/Χ2, Over 1.5).
    cands.sort(key=lambda c: (c['k'] != win, -c['p']))  # πρώτα η νίκη αν τη δίνουν τα στοιχεία, μετά ό,τι συνέβη πιο συχνά
    has_win = any(c['k'] == win for c in cands)
    usable = [c for c in cands if not (has_win and c['k'] in (dc, 'Over 1.5'))]
    good = [c for c in usable if c['odd'] and c['odd'] >= MIN]  # χωρίς γνωστή απόδοση ΟΠΑΠ δεν προτείνεται
    data['alts'] = cands
    if good:
        c = good[0]
        verdict = 'play'
    elif cands:
        c = cands[0]; verdict = 'low'
    else:
        reasons.insert(0, 'Αποφυγή: τα στοιχεία δεν στηρίζουν καθαρή επιλογή')
        return {'verdict': 'avoid', 'pick': None, 'reasons': reasons, 'warns': warns, 'data': data}
    det = ' · '.join(f"{l} {x}/{n}" for l, x, n in c['parts'])
    line = (f"Νίκη {T} ({c['k']}): εκτίμηση {round(c['p']*100)}% ({det} · δυναμικότητα {diff:+.2f})" if c.get('model')
            else f"{c['k']}: συνέβη στο {round(c['p']*100)}% των αγώνων ({det})")
    if verdict == 'low':
        line += f" — χαμηλή απόδοση ({'≈' if c['est'] else ''}{c['odd']})" if c['odd'] else ' — δεν έχει βγει ακόμη απόδοση ΟΠΑΠ'
    reasons.insert(0, line)
    data.update(p=c['p'], pm=c['pm'], val=c['val'], odd=c['odd'], est=c['est'])
    return {'verdict': verdict, 'pick': c['k'], 'reasons': reasons, 'warns': warns, 'data': data}

def _decide_old(st, T, venue, a1, a2, v1, v2, diff, goals, tv, ov, tvg, ovg, win, dc, gate_win, gate_dc, reasons, warns, data):
    if gate_win:
        pick, verdict = win, 'play'
        reasons.insert(0, f"Νίκη {T}: καλύτερη φόρμα ({a1:.2f} έναντι {a2:.2f} β./αγ.) και {venue} ({v1:.2f} έναντι {v2:.2f})")
    elif gate_dc:
        pick, verdict = dc, 'play'
        reasons.insert(0, f"Διπλή ευκαιρία {dc}: {T} πιο δυνατή (διαφορά {diff:+.2f}), αλλά όχι αρκετά για σκέτη νίκη")
    elif goals >= 3.0 and min(tvg[0] / max(1, len(tv)), ovg[0] / max(1, len(ov))) >= 1.0:
        pick, verdict = 'Over 2.5', 'play'
        reasons.insert(0, f"Over 2.5: μέσος όρος {goals:.2f} γκολ ανά αγώνα στις έδρες τους και σκοράρουν και οι δύο")
    elif goals >= 2.8:
        pick, verdict = 'Over 1.5', 'play'
        reasons.insert(0, f"Over 1.5: μέσος όρος {goals:.2f} γκολ ανά αγώνα στις έδρες τους")
    else:
        pick, verdict = None, 'avoid'
        reasons.insert(0, 'Αποφυγή: τα στοιχεία δεν στηρίζουν καθαρή επιλογή')
    return {'verdict': verdict, 'pick': pick, 'reasons': reasons, 'warns': warns, 'data': data}

# ---------------- προγνωστικά tipsters (OLBG) ----------------
from difflib import SequenceMatcher

DI = [('γου','w'),('μπ','b'),('ντ','d'),('γκ','g'),('γγ','ng'),('ου','u'),('αι','e'),('ει','i'),('οι','i'),('τσ','ts'),('τζ','j'),('θ','th'),('χ','h'),('ψ','ps'),('ξ','x')]
MO = dict(zip('αβγδεζηικλμνοπρστυφωςϊΐϋΰ', ['a','v','g','d','e','z','i','i','k','l','m','n','o','p','r','s','t','i','f','o','s','i','i','i','i']))
def gr2lat(s):
    s = ''.join(c for c in unicodedata.normalize('NFD', s.lower()) if unicodedata.category(c) != 'Mn')
    for a, b in DI: s = s.replace(a, b)
    return ''.join(MO.get(c, c) for c in s)
AL = {'man ': 'manchester ', 'utd': 'united', 'nottm': 'nottingham', 'sheff ': 'sheffield ', ' wed': ' wednesday', 'wolverhampton': 'wolves',
      'qpr': 'kpr', 'psv': 'psv', 'b.': '', 'st.': 'saint', 'st ': 'saint '}
def en(s):
    s = ' ' + s.lower() + ' '
    for a, b in AL.items(): s = s.replace(' ' + a if not a.startswith(' ') else a, ' ' + b if not b.startswith(' ') else b)
    return s.strip()
def skel(s):
    s = re.sub(r'[^a-z ]', '', s)
    s = s.replace('w', 'u').replace('y', 'i').replace('c', 'k').replace('q', 'k').replace('ph', 'f').replace('th', 't').replace('h', '').replace('j', 'i')
    s = re.sub(r'(.)\1+', r'\1', s)
    return s.replace(' ', '')
def sim(e, g):
    a, b = skel(en(e)), skel(gr2lat(g))
    if not a or not b: return 0
    r = SequenceMatcher(None, a, b).ratio()
    if a in b or b in a: r = max(r, 0.8)
    return r

OLBG = 'https://www.olbg.com/betting-tips/Football/'
OLBG_PAGES = {
 'ΑΓΓΛΙΑ: Πρέμιερ Λιγκ': 'UK/England_Premier_League', 'ΑΓΓΛΙΑ: Τσάμπιονσιπ': 'UK/England_Championship',
 'ΑΓΓΛΙΑ: Λιγκ 1': 'UK/England_League_One', 'ΑΓΓΛΙΑ: Λιγκ 2': 'UK/England_League_Two', 'ΑΓΓΛΙΑ: Νάσιοναλ Λιγκ': 'UK/England_National_League',
 'ΣΚΩΤΙΑ: Πρέμιερσιπ': 'UK/Scotland_Premiership', 'ΣΚΩΤΙΑ: Τσάμπιονσιπ': 'UK/Scotland_Championship',
 'ΣΚΩΤΙΑ: Λιγκ 1': 'UK/Scotland_League_One', 'ΣΚΩΤΙΑ: Λιγκ 2': 'UK/Scotland_League_Two',
 'ΒΟΡΕΙΑ ΙΡΛΑΝΔΙΑ: Πρέμιερσιπ': 'European_Competitions/Northern_Ireland_Premier',
 'ΓΕΡΜΑΝΙΑ: Μπουντεσλίγκα': 'European_Competitions/Germany_Bundesliga_I', 'ΓΕΡΜΑΝΙΑ: 2. Μπουντεσλίγκα': 'European_Competitions/Germany_Bundesliga_II',
 'ΙΣΠΑΝΙΑ: Λα Λίγκα': 'European_Competitions/Spain_Primera_Liga', 'ΙΣΠΑΝΙΑ: Σεγούντα Ντιβιζιόν': 'European_Competitions/Spain_Segunda',
 'ΙΤΑΛΙΑ: Σέριε Α': 'European_Competitions/Italy_Serie_A', 'ΙΤΑΛΙΑ: Σέριε Β': 'European_Competitions/Italy_Serie_B',
 'ΓΑΛΛΙΑ: Λιγκ 1': 'European_Competitions/France_Ligue_1', 'ΓΑΛΛΙΑ: Λιγκ 2': 'European_Competitions/France_Ligue_2',
 'ΟΛΛΑΝΔΙΑ: Ερεντιβίζιε': 'European_Competitions/Netherlands_Eredivisie', 'ΟΛΛΑΝΔΙΑ: Εέρστε Ντιβίζιε': 'European_Competitions/Netherlands_Eerste_Divisie',
 'ΠΟΡΤΟΓΑΛΙΑ: Πριμέιρα Λίγκα': 'European_Competitions/Portugal_Primeira_Liga', 'ΠΟΡΤΟΓΑΛΙΑ: Λίγκα Προ': 'European_Competitions/Portugal_Segunda_Liga',
 'ΒΕΛΓΙΟ: Γιούπιλερ Λιγκ': 'European_Competitions/Belgium_First_Division_A', 'ΕΛΛΑΔΑ: Σούπερ Λιγκ 1': 'European_Competitions/Greece_Super_League_1',
 'ΤΟΥΡΚΙΑ: Σούπερ Λιγκ': 'European_Competitions/Turkey_Super_Lig', 'ΤΟΥΡΚΙΑ: 1η Κατηγορία': 'European_Competitions/Turkey_1_Lig',
 'ΚΡΟΑΤΙΑ: 1η Κατηγορία': 'European_Competitions/Croatia_1_HNL', 'ΡΟΥΜΑΝΙΑ: Λίγκα 1': 'European_Competitions/Romania_Liga_I',
 'ΟΥΓΓΑΡΙΑ: 1η Κατηγορία': 'European_Competitions/Hungary_NB_I', 'ΕΛΒΕΤΙΑ: Σούπερ Λιγκ': 'European_Competitions/Switzerland_Super_League',
 'ΑΥΣΤΡΙΑ: Μπουντεσλίγκα': 'European_Competitions/Austria_Bundesliga', 'ΔΑΝΙΑ: Σουπερλίγκα': 'European_Competitions/Denmark_Superligaen',
 'ΠΟΛΩΝΙΑ: Εκστράκλασα': 'European_Competitions/Poland_Ekstraklasa', 'ΤΣΕΧΙΑ: 1η Κατηγορία': 'European_Competitions/Czech_Republic_First_League',
 'ΣΛΟΒΑΚΙΑ: 1η Κατηγορία': 'European_Competitions/Slovakia_Super_Liga', 'ΣΛΟΒΕΝΙΑ: 1η Κατηγορία': 'European_Competitions/Slovenia_Prva_Liga',
 'ΣΕΡΒΙΑ: Σούπερ Λίγκα': 'European_Competitions/Serbia_Super_Liga', 'ΒΟΥΛΓΑΡΙΑ: 1η Κατηγορία': 'European_Competitions/Bulgaria_First_League',
 'ΝΟΡΒΗΓΙΑ: Ελιτσέριεν': 'European_Competitions/Norway_Eliteserien', 'ΣΟΥΗΔΙΑ: Αλσβένσκαν': 'European_Competitions/Sweden_Allsvenskan',
 'ΙΡΛΑΝΔΙΑ: Πρέμιερ Ντιβίζιον': 'European_Competitions/Ireland_Premier_Division',
}
P_TIPS = ("Output ONLY raw lines, no commentary. For every tip row on the page: TIP;home team;away team;kickoff exactly as shown "
          "(e.g. Today 15:00, Tomorrow 12:30, 20 Dec 14:00);selection;market;win tips (e.g. 29/57);confidence %. "
          "Include every row and every market shown. If there are no tips, output NONE.")

MON = {m: i + 1 for i, m in enumerate(['jan','feb','mar','apr','may','jun','jul','aug','sep','oct','nov','dec'])}
def parse_tips(text, fetched_utc):
    """fetched_utc: datetime UTC της ανάγνωσης (από retrieved_at αν είναι αποθηκευμένο αντίγραφο)."""
    m = re.search(r'retrieved_at:\s*(\d{4}-\d\d-\d\d)\s+(\d\d:\d\d)\s*UTC', text)
    if m: fetched_utc = datetime.fromisoformat(m.group(1) + 'T' + m.group(2) + ':00+00:00')
    uk_today = fetched_utc.date()  # Δεκέμβριος: ώρα Βρετανίας = UTC
    out = []
    for ln in text.splitlines():
        p = [x.strip() for x in ln.split(';')]
        if len(p) < 7 or p[0] != 'TIP' or not p[2]: continue
        k = p[3]
        mm = re.match(r'(?i)(today|tomorrow|\d{1,2} [a-z]{3})\s+(\d{1,2}):(\d\d)', k)
        if not mm: continue
        dpart = mm.group(1).lower()
        if dpart == 'today': d = uk_today
        elif dpart == 'tomorrow': d = uk_today + timedelta(days=1)
        else:
            dd, mo = dpart.split(); d = uk_today.replace(month=MON.get(mo[:3], uk_today.month), day=int(dd))
            if d < uk_today - timedelta(days=200): d = d.replace(year=d.year + 1)
        ko = datetime(d.year, d.month, d.day, int(mm.group(2)), int(mm.group(3)), tzinfo=timezone.utc)
        wt = re.match(r'(\d+)\s*/\s*(\d+)', p[6])
        if not wt: continue
        out.append({'h': p[1], 'a': p[2], 'ko': ko, 'sel': p[4], 'mkt': p[5], 'w': int(wt.group(1)), 'n': int(wt.group(2)),
                    'conf': p[7] if len(p) > 7 else ''})
    return out

def to_pick(t, h_en, a_en):
    mk = t['mkt'].lower(); s = t['sel'].strip().lower()
    if 'result' in mk or 'match odds' in mk or 'match result' in mk:
        if s == 'draw': return 'Χ'
        if s == h_en.lower(): return '1'
        if s == a_en.lower(): return '2'
        return None
    if 'both teams' in mk: return 'GG' if s.startswith('y') else 'NG' if s.startswith('n') else None
    m = re.search(r'(over|under)\s*([0-9.]+)', s + ' ' + mk)
    if m and m.group(2) == '2.5': return 'Over 2.5' if m.group(1) == 'over' else 'Under 2.5'
    if m and m.group(2) == '1.5' and m.group(1) == 'over': return 'Over 1.5'
    return None

def match_tips(tips, coupon_matches, coupon_date_of, ATH):
    """coupon_matches: λίστα (D, m) του ίδιου πρωταθλήματος. Επιστρέφει {(D,code): [tip…]} και λίστα που δεν ταίριαξαν."""
    res, miss = {}, []
    for t in tips:
        ko_ath = t['ko'].astimezone(ATH)
        cands = []
        for D, m in coupon_matches:
            k = coupon_date_of(D, m['t'])
            if abs((k - ko_ath).total_seconds()) > 60: continue
            sh, sa = sim(t['h'], m['h']), sim(t['a'], m['a'])
            cands.append((min(sh, sa), sh + sa, D, m))
        cands.sort(key=lambda x: (x[0], x[1]), reverse=True)
        if cands and cands[0][0] >= 0.5 and (len(cands) == 1 or cands[0][1] - cands[1][1] >= 0.3):
            _, _, D, m = cands[0]
            pk = to_pick(t, t['h'], t['a'])
            if pk: res.setdefault((D, m['c']), []).append({**t, 'pick': pk, 'ko': t['ko'].isoformat()})
        else:
            miss.append(f"{t['h']} - {t['a']}")
    return res, miss

# ---------------- τζίροι ανταλλακτηρίων (σελίδα «Τζίροι» του Agones) ----------------
P_MONEY = ("Output ONLY raw lines, no commentary. For every match row on the page: M;match id (the two numbers in the match link, e.g. 5122-24957);"
           "home team;away team;money on 1;money on X;money on 2;money on Over;money on Under. Amounts as plain whole euros without "
           "thousands separators or % (0 if not shown). Greek names exactly as written. Include every row. If none, output NONE.")

def parse_money(text):
    out = {}
    for ln in text.splitlines():
        p = [x.strip() for x in ln.split(';')]
        if len(p) < 9 or p[0] != 'M' or not re.fullmatch(r'\d+-\d+', p[1]): continue
        try: v = [int(re.sub(r'[^\d]', '', x) or 0) for x in p[4:9]]
        except ValueError: continue
        out[p[1]] = (p[2], p[3], v)
    return out

MB_URL = ('https://api.matchbook.com/edge/rest/events?sport-ids=15&states=open&per-page=500&include-prices=false'
          '&include-event-participants=false&market-types=one_x_two&currency=EUR&after={a}&before={b}')
P_MB = ("Output ONLY raw lines, no commentary. For every event in this part of the JSON: MB;event id;start;event name;"
        "runner name=volume|runner name=volume|runner name=volume (the runners of its one_x_two / Match Odds market with each runner's own "
        "\"volume\" value as a plain number). Skip an event whose runners are cut off. Also output one line N;<value of the top-level "
        "\"total\" field> if that field is in this part. If this part has no events, output NONE.")

def parse_mb(text):
    ev, n = {}, None
    for ln in text.splitlines():
        p = [x.strip() for x in ln.split(';')]
        if len(p) == 2 and p[0] == 'N' and p[1].isdigit(): n = int(p[1]); continue
        if len(p) < 5 or p[0] != 'MB' or ' vs ' not in p[3]: continue
        try: ko = datetime.fromisoformat(p[2].replace('Z', '+00:00'))
        except ValueError: continue
        h, a = p[3].split(' vs ', 1); rn = {}
        for part in ';'.join(p[4:]).split('|'):
            if '=' not in part: continue
            k, v = part.rsplit('=', 1)
            try: rn[k.strip()] = float(v)
            except ValueError: pass
        if len(rn) != 3 or 'Draw' not in rn or h.strip() not in rn or a.strip() not in rn: continue
        ev[p[1]] = (ko, h.strip(), a.strip(), [rn[h.strip()], rn['Draw'], rn[a.strip()]])
    return ev, n

GENERIC = {'united','city','town','club','sport','sporting','real','athletic','atletico','olympique','borussia','deportivo','racing','union','dynamo','dinamo','rovers','wanderers','albion','county','football','calcio','hove','saint','inter','afc','fc'}
def sim_mb(e, g):
    best = sim(e, g)
    for w in re.split(r'[\s\-&/.]+', e):
        if len(w) >= 4 and w.lower() not in GENERIC and not w.isdigit(): best = max(best, sim(w, g))
    return best

def match_mb(ev, matches, d):
    """Ταιριάζει γεγονότα Matchbook με αγώνες του κουπονιού της ημέρας d: ώρα ±15', και οι δύο ομάδες όμοιες."""
    out = {}
    for eid, (ko, h, a, v) in ev.items():
        cands = []
        for m in matches:
            if abs((kickoff(d, m['t']) - ko).total_seconds()) > 900: continue
            sh, sa = sim_mb(h, m['h']), sim_mb(a, m['a'])
            cands.append((min(sh, sa), sh + sa, m))
        cands.sort(key=lambda x: (x[0], x[1]), reverse=True)
        if cands and cands[0][0] >= 0.5 and (len(cands) == 1 or cands[0][1] - cands[1][1] >= 0.3):
            out[str(cands[0][2]['c'])] = [int(round(x)) for x in v]
    return out

def draw_p(st):
    """Καρτέλα «Χ»: συχνότητα ισοπαλίας γηπεδούχου εντός, φιλοξενούμενου εκτός και μεταξύ τους (4+ αγώνες)."""
    parts = []
    hh, ah, hx = st.get('hh', ''), st.get('ah', ''), st.get('h2h') or {}
    if len(hh) >= 5: parts.append(hh.count('Ι') / len(hh))
    if len(ah) >= 5: parts.append(ah.count('Ι') / len(ah))
    if hx.get('n', 0) >= 4: parts.append(hx.get('d', 0) / hx['n'])
    if len(parts) < 2: return None
    return sum(parts) / len(parts), min(parts)

def money_x(doc, k, m):
    """Μερίδιο χρημάτων στο Χ μείον την πιθανότητα της απόδοσης (Agones + Matchbook, τζίρος 5.000 €+)."""
    a, b = (doc.get('m') or {}).get(k), (doc.get('mb') or {}).get(k)
    if not (a or b) or not m.get('o') or len(m['o']) != 3: return None
    v = [(a[-1][1 + i] if a else 0) + (b[-1][1 + i] if b else 0) for i in range(3)]
    if sum(v) < 5000: return None
    return v[1] / sum(v)   # v2.24: μόνο το μερίδιο των χρημάτων, χωρίς σύγκριση με την απόδοση

# ---------------- SmartBet v2 (v2.31): μοντέλο γκολ Poisson / Dixon–Coles ----------------
# Αναμενόμενα γκολ (λ) από πέντε πηγές, με βάρη που ορίστηκαν πριν από κάθε δοκιμή:
#   35% συνολική δύναμη σεζόν (όλοι οι αγώνες, βαθμολογία ΣΥΝΟΛΟ) + πλεονέκτημα έδρας του πρωταθλήματος
#   20% έδρα / εκτός σεζόν (βαθμολογία ΕΝΤΟΣ / ΕΚΤΟΣ)
#   30% φόρμα: γκολ υπέρ/κατά στους 8 τελευταίους αγώνες πρωταθλήματος (όλες οι έδρες)
#   15% οι 8 τελευταίοι εντός (γηπεδούχος) / εκτός (φιλοξενούμενος)
# και μετά προϊστορία: έως 20% του λ από τα γκολ των μεταξύ τους αγώνων (με 4+ αναμετρήσεις, αναλογικά με το πλήθος).
# Κάθε δείκτης «συγκρατείται» προς τον μέσο όρο όταν οι αγώνες είναι λίγοι (σαν να υπήρχαν 6 μέσοι αγώνες ακόμη).
import math

SB_RHO = -0.10
SB_K = 6
SB_W = {'tot': 0.35, 'ven': 0.20, 'form': 0.30, 'vrec': 0.15}
SB_H2H_MAX = 0.20
SB_NEED = {'win': 0.60, 'goals': 0.62, 'dc': 0.80}
SB_DEF_AVG = (1.45, 1.15)

def sb_shr(x, n, k=SB_K):
    return (x * n + k) / (n + k) if n > 0 else 1.0

def sb_league_avgs(rec):
    try:
        H, A = rec['home'], rec['away']
        gh = sum(v[0] + v[1] + v[2] for v in H.values()); ga = sum(v[0] + v[1] + v[2] for v in A.values())
        if gh < 20 or ga < 20: return SB_DEF_AVG
        return sum(v[3] for v in H.values()) / gh, sum(v[3] for v in A.values()) / ga
    except Exception:
        return SB_DEF_AVG

def _res(hg, ag): return 0 if hg > ag else 1 if hg == ag else 2

def sb_parts(m, st, rec, avg, minus=None):
    """Επιστρέφει λίστα (βάρος, {h_att,h_def,a_att,a_def}) από όσες πηγές υπάρχουν."""
    aH, aA = avg; aT = (aH + aA) / 2
    out = []
    h, a = m['h'], m['a']
    if rec and rec.get('total') and rec.get('home') and rec.get('away'):
        tot = {r['name']: r for r in rec['total']}
        th, ta = tot.get(h), tot.get(a)
        rh = list(rec['home'].get(h) or []); ra = list(rec['away'].get(a) or [])
        if th and ta and rh and ra:
            th = dict(th); ta = dict(ta)
            if minus:  # δοκιμή σε αγώνα που έχει παιχτεί: αφαιρείται ο ίδιος από τη βαθμολογία
                hg, ag = minus; r0 = _res(hg, ag)
                th['p'] -= 1; th['gf'] -= hg; th['ga'] -= ag; ta['p'] -= 1; ta['gf'] -= ag; ta['ga'] -= hg
                rh[r0] -= 1; rh[3] -= hg; rh[4] -= ag; ra[2 - r0] -= 1; ra[3] -= ag; ra[4] -= hg
            if th['p'] >= 3 and ta['p'] >= 3:
                # συνολική δύναμη· η έδρα μπαίνει από τον μέσο όρο του πρωταθλήματος (aH, aA)
                out.append((SB_W['tot'], {'h_att': sb_shr(th['gf'] / th['p'] / aT, th['p']), 'h_def': sb_shr(th['ga'] / th['p'] / aT, th['p']),
                                          'a_att': sb_shr(ta['gf'] / ta['p'] / aT, ta['p']), 'a_def': sb_shr(ta['ga'] / ta['p'] / aT, ta['p'])}))
            nh, na = sum(rh[:3]), sum(ra[:3])
            if nh >= 2 and na >= 2:
                out.append((SB_W['ven'], {'h_att': sb_shr(rh[3] / nh / aH, nh), 'h_def': sb_shr(rh[4] / nh / aA, nh),
                                          'a_att': sb_shr(ra[3] / na / aA, na), 'a_def': sb_shr(ra[4] / na / aH, na)}))
    hf, af = st.get('hfg'), st.get('afg'); nf_h, nf_a = len(st.get('hf') or ''), len(st.get('af') or '')
    if hf and af and nf_h >= 4 and nf_a >= 4:
        out.append((SB_W['form'], {'h_att': sb_shr(hf[0] / nf_h / aT, nf_h), 'h_def': sb_shr(hf[1] / nf_h / aT, nf_h),
                                   'a_att': sb_shr(af[0] / nf_a / aT, nf_a), 'a_def': sb_shr(af[1] / nf_a / aT, nf_a)}))
    hl, al = st.get('hhl') or [], st.get('ahl') or []
    if len(hl) >= 3 and len(al) >= 3:
        out.append((SB_W['vrec'], {'h_att': sb_shr(sum(x[0] for x in hl) / len(hl) / aH, len(hl)), 'h_def': sb_shr(sum(x[1] for x in hl) / len(hl) / aA, len(hl)),
                                   'a_att': sb_shr(sum(x[0] for x in al) / len(al) / aA, len(al)), 'a_def': sb_shr(sum(x[1] for x in al) / len(al) / aH, len(al))}))
    return out

def sb_pois(l, k): return math.exp(-l) * l ** k / math.factorial(k)

def sb_matrix(lh, la, rho=SB_RHO, n=11):
    M = [[sb_pois(lh, i) * sb_pois(la, j) for j in range(n)] for i in range(n)]
    M[0][0] *= 1 - lh * la * rho; M[0][1] *= 1 + lh * rho; M[1][0] *= 1 + la * rho; M[1][1] *= 1 - rho
    s = sum(map(sum, M)); return [[x / s for x in r] for r in M]

def sb_probs(lh, la):
    M = sb_matrix(lh, la); n = len(M)
    p1 = sum(M[i][j] for i in range(n) for j in range(n) if i > j)
    px = sum(M[i][i] for i in range(n)); p2 = 1 - p1 - px
    o25 = sum(M[i][j] for i in range(n) for j in range(n) if i + j >= 3)
    gg = sum(M[i][j] for i in range(1, n) for j in range(1, n))
    top = max(((i, j) for i in range(n) for j in range(n)), key=lambda x: M[x[0]][x[1]])
    return {'1': p1, 'Χ': px, '2': p2, '1Χ': p1 + px, 'Χ2': px + p2, 'Over 2.5': o25, 'GG': gg, 'top': top}

def sb_odd_of(m, mk, k):
    o = m.get('o') or []
    if k in ('1', 'Χ', '2') and len(o) == 3: return o[('1', 'Χ', '2').index(k)]
    if not mk: return None
    if k in ('1Χ', 'Χ2') and mk.get('dc'): return mk['dc'][0 if k == '1Χ' else 2]
    if k == 'Over 2.5' and mk.get('ou'): return mk['ou'][0]
    if k == 'GG' and mk.get('gg'): return mk['gg'][0]
    return None

def sb_predict(m, st, rec, mk=None, minus=None):
    if not st: return {'verdict': 'pending', 'why': 'χωρίς στοιχεία αγώνα'}
    avg = sb_league_avgs(rec) if rec and rec.get('home') else SB_DEF_AVG
    parts = sb_parts(m, st, rec, avg, minus)
    if sum(w for w, _ in parts) < 0.45: return {'verdict': 'pending', 'why': 'λίγα στοιχεία για το μοντέλο'}
    W = sum(w for w, _ in parts)
    X = {k: sum(w * p[k] for w, p in parts) / W for k in ('h_att', 'h_def', 'a_att', 'a_def')}
    lh = avg[0] * X['h_att'] * X['a_def']; la = avg[1] * X['a_att'] * X['h_def']
    # προϊστορία: τα γκολ των μεταξύ τους αγώνων (όποιος κι αν ήταν γηπεδούχος)
    hs = st.get('h2hs') or []; hw = 0.0
    if len(hs) >= 4:
        hw = SB_H2H_MAX * min(len(hs), 10) / 10
        gh = sum(x[0] for x in hs) / len(hs); ga = sum(x[1] for x in hs) / len(hs)
        lh = (1 - hw) * lh + hw * gh; la = (1 - hw) * la + hw * ga
    lh = max(0.2, min(4.5, lh)); la = max(0.15, min(4.0, la))
    P = sb_probs(lh, la)
    cands = []
    for k in ('1', '2'):
        if P[k] >= SB_NEED['win']: cands.append((0, -P[k], k))
    for k in ('Over 2.5', 'GG'):
        if P[k] >= SB_NEED['goals']: cands.append((1, -P[k], k))
    for k in ('1Χ', 'Χ2'):
        if P[k] >= SB_NEED['dc']: cands.append((2, -P[k], k))
    cands.sort()
    out = {'lh': round(lh, 2), 'la': round(la, 2), 'top': '%d-%d' % P['top'], 'h2hw': round(hw, 2), 'nsrc': len(parts),
           'p': {k: round(P[k], 3) for k in ('1', 'Χ', '2', 'Over 2.5', 'GG')}}
    if not cands:
        out.update(verdict='avoid', pick=None); return out
    k = cands[0][2]; odd = sb_odd_of(m, mk, k)
    out.update(pick=k, pp=round(P[k], 3), odd=odd, verdict='play' if odd and odd >= 1.30 else 'low')
    return out

def sb_grade(pick, hg, ag):
    t = hg + ag
    return {'1': hg > ag, 'Χ': hg == ag, '2': hg < ag, '1Χ': hg >= ag, 'Χ2': hg <= ag, 'Over 2.5': t >= 3, 'GG': hg > 0 and ag > 0}.get(pick)

def sb_compact(r):
    """v=verdict, k=επιλογή, p=πιθανότητα, o=απόδοση, l=[λ γηπ, λ φιλ], P=[1,Χ,2,O2.5,GG]."""
    out = {'v': r.get('verdict')}
    if r.get('pick'): out.update(k=r['pick'], p=r.get('pp'), o=r.get('odd'))
    if 'lh' in r: out['l'] = [r['lh'], r['la']]; out['P'] = [r['p'][x] for x in ('1', 'Χ', '2', 'Over 2.5', 'GG')]; out['top'] = r.get('top')
    return out

# ---------------- σχέδιο λήψεων ----------------
P_TABLES = ("Output ONLY raw lines, no commentary. The page has standings tables under the tabs «ΣΥΝΟΛΟ ΕΝΤΟΣ ΕΚΤΟΣ». "
            "Output ALL rows of ALL these tables in the order they appear on the page, as: "
            "T1;pos;team;games;points;W;D;L;goals_for;goals_against (then T2;… for the second table, T3;… for the third, T4;… if there are more). "
            "Keep Greek team names exactly.")
P_SS = ("Output ONLY raw lines, no commentary: every row of the main (overall) league table as "
        "pos;team;GP;Pts;W;D;L;GF;GA. Then one line LAST;<date of the most recent result shown on the page>.")
P_MATCH = ("Output ONLY raw lines, no commentary.\n"
           "Part 1 — odds: one line per odds label exactly as labelled on the page, format ODDS;label;value, for these labels: "
           "1, X, 2, 1X, 12, X2, Over, Under, Goal, No Goal, 0-1 Goals, 2-3 Goals, 4-6 Goals, 7+ Goals.\n"
           "Part 2 — Section A: every row of the home team's \"Τελ. αγώνες\" list. Section B: every row of the away team's \"Τελ. αγώνες\" list. "
           "Section C: every row of \"Αναμετρήσεις Ομάδων\". Format each row as: A;date;home team;away team;home goals;away goals;competition "
           "(and B;… / C;… for the other sections). Keep Greek names and the competition exactly as shown. Include every row, also upcoming ones without score.")

P_RESULTS = ("Output ONLY raw lines, no commentary: for every match row in this part that has an OPAP code (ΚΩΔ not \"-\") "
             "and has STARTED (live now, at half time, or finished), one line S;code;home;away;home_goals;away_goals;status "
             "where status is FT ONLY if the page marks the match as finished (e.g. «Τελ.»/«Τελικό»), HT at half time (e.g. «Ημ.»/«Ημίχρονο»), "
             "or the current minute (e.g. 67') if live; if unsure, write the exact status text shown. "
             "Skip matches that have not started or are postponed. Greek names exactly as written. If none in this part, output NONE.")

def parse_scores(text):
    out = {}
    for ln in text.splitlines():
        p = [x.strip() for x in ln.split(';')]
        if len(p) >= 6 and p[0] in ('S', 'R') and p[1].isdigit() and p[4].isdigit() and p[5].isdigit():
            stt = (p[6] if len(p) > 6 else 'FT').upper().replace('Τ', 'T')
            out[p[1]] = (p[2], p[3], int(p[4]), int(p[5]), 'FT' if stt.startswith('FT') or stt in ('ΤΕΛΙΚΟ', 'ΤΕΛ') else stt)
    return out

FS_URL = 'https://www.flashscore.mobi/'
P_FS = ("Output ONLY raw lines, no commentary: for every football match in this part that has STARTED (live, half time or finished), "
        "one line F;competition;status;home;away;home_goals;away_goals. status: the minute as shown (e.g. 67' or 90+'), HT for Half Time, "
        "FT for Finished (also after extra time or penalties). Skip matches not started, postponed or cancelled. Team names exactly as written. "
        "If none, output NONE.")

def parse_fs(text):
    out = []
    for ln in text.splitlines():
        p = [x.strip() for x in ln.split(';')]
        if len(p) >= 7 and p[0] == 'F' and p[5].isdigit() and p[6].isdigit():
            st = p[2]
            st = 'FT' if st.upper().startswith(('FT', 'FINISHED', 'AFTER')) else 'HT' if st.upper() in ('HT', 'HALF TIME') else st[:8]
            out.append((p[1], st, p[3], p[4], int(p[5]), int(p[6])))
    return out

def match_fs(rows, matches, sc_prev):
    """Flashscore (αγγλικά) → αγώνες κουπονιού που έχουν ξεκινήσει: και οι δύο ομάδες όμοιες· σε αμφιβολία βοηθά το ίδιο σκορ με το Agones."""
    out = {}
    for comp, st, h, a, hg, ag in rows:
        c = []
        for m in matches:
            sh, sa = sim_mb(h, m['h']), sim_mb(a, m['a'])
            pv = sc_prev.get(str(m['c'])); same = bool(pv and pv[0] == hg and pv[1] == ag)
            c.append((min(sh, sa), sh + sa, same, m))
        if not c: continue
        c.sort(key=lambda x: (x[0], x[1]), reverse=True)
        b = c[0]; gap = b[1] - c[1][1] if len(c) > 1 else 9
        if (b[0] >= 0.5 and gap >= 0.3) or (b[0] >= 0.4 and b[2] and gap >= 0.15):
            k = str(b[3]['c'])
            if k not in out: out[k] = (st, hg, ag)
    return out

def sane_status(d, m, stt, now):
    """Ένας αγώνας δεν μπορεί να είναι τελικός πριν περάσουν 105' από την έναρξη, ούτε σε λεπτό μεγαλύτερο από όσο έχει περάσει."""
    el = (now - kickoff(d, m['t'])).total_seconds() / 60
    if stt == 'FT': return 'FT' if el >= 105 else '?'
    mm = re.match(r'(\d+)', stt or '')
    if mm and int(mm.group(1)) > el + 5: return '?'
    return stt

def parse_results(text):
    return {k: v[:4] for k, v in parse_scores(text).items() if v[4] == 'FT'}

def grade(pick, hg, ag):
    t = hg + ag
    r = {'1': hg > ag, 'Χ': hg == ag, '2': hg < ag, '1Χ': hg >= ag, 'Χ2': hg <= ag, '12': hg != ag,
         'Over 2.5': t >= 3, 'Under 2.5': t <= 2, 'Over 1.5': t >= 2, 'GG': hg > 0 and ag > 0, 'NG': hg == 0 or ag == 0}
    return None if pick not in r else ('won' if r[pick] else 'lost')

def pick_odd(m, mk, pick):
    """Απόδοση της πρότασης τη στιγμή της βαθμολόγησης (ή εκτίμηση για Over 1.5)."""
    if pick in ('1', 'Χ', '2') and m.get('o') and len(m['o']) == 3: return m['o'][('1', 'Χ', '2').index(pick)], False
    if not mk: return None, False
    if pick in ('1Χ', '12', 'Χ2') and mk.get('dc'): return mk['dc'][('1Χ', '12', 'Χ2').index(pick)], False
    if pick == 'Over 2.5' and mk.get('ou'): return mk['ou'][0], False
    if pick == 'GG' and mk.get('gg'): return mk['gg'][0], False
    if pick == 'Over 1.5' and mk.get('g') and mk.get('ou'):
        sg = sum(1 / x for x in mk['g']); p01 = (1 / mk['g'][0]) / sg; so = 1 / mk['ou'][0] + 1 / mk['ou'][1]
        return max(1.01, round(1 / ((1 - p01) * so), 2)), True
    return None, False

def _coupons(dbdir):
    out = {}
    for f in sorted(os.listdir(dbdir)):
        mm = re.fullmatch(r'coupons_(\d{4}-\d\d-\d\d)\.json', f)
        if mm:
            c = load(os.path.join(dbdir, f))
            if c and c.get('matches'): out[mm.group(1)] = c
    return out

def _euro_matches(coupons, now):
    ms = []
    for d, c in coupons.items():
        for m in c['matches']:
            if is_euro(m['l']) and m.get('u') and kickoff(d, m['t']) > now:
                ms.append((d, m))
    return ms

def watch_names_from(standings, targets):
    s = {}
    for l, rec in (standings.get('L') or {}).items():
        for t in watch_league(rec, {}):
            s.setdefault(l, set()).add(norm(t['name']))
    for L in (targets or {}).get('leagues', []):
        for t in L.get('teams', []):
            s.setdefault(L.get('l') or L.get('match'), set()).add(norm(t['name']))
    return s

FORCE = False  # plan_extra: αγνοεί τα χρονικά όρια tipsters/τζίρων

def plan(dbdir, now_iso, cap_tables=40, cap_matches=90):
    now = datetime.fromisoformat(now_iso)
    coupons = _coupons(dbdir)
    standings = load(os.path.join(dbdir, 'standings.json'), {}) or {}
    stats = (load(os.path.join(dbdir, 'stats.json'), {}) or {}).get('m', {})
    targets = load(os.path.join(dbdir, 'targets.json'), {}) or {}
    ms = _euro_matches(coupons, now)
    jobs = []
    # 1) βαθμολογίες: λείπει, απέτυχε (μετά από 1 ώρα), ή παλιότερη από 3 ώρες
    byl = {}
    for d, m in sorted(ms, key=lambda x: kickoff(*[x[0], x[1]['t']])):
        byl.setdefault(m['l'], (d, m))
    L = standings.get('L') or {}
    def age_h(l):
        r = L.get(l)
        if not r or not r.get('at'): return 999
        return (now - datetime.fromisoformat(r['at'])).total_seconds() / 3600
    todo = [l for l in byl if (l not in L) or (L[l].get('status') == 'fail' and age_h(l) > 1) or age_h(l) > 3]
    todo.sort(key=lambda l: (l in L, -age_h(l)))
    for l in todo[:cap_tables]:
        d, m = byl[l]
        jobs.append({'id': 'T_' + str(len(jobs)), 'kind': 'tables', 'league': l, 'url': mobile(m['u']), 'prompt': P_TABLES})
        ssp = league_info(l)[2]
        if ssp:
            jobs.append({'id': 'S_' + str(len(jobs)), 'kind': 'ss', 'league': l, 'url': SS + ssp, 'prompt': P_SS})
    # 1β) μόνο SoccerStats ξανά, όπου η διασταύρωση δεν έγινε ή διαφώνησε (χωρίς νέα λήψη από Agones)
    sched = {j['league'] for j in jobs}
    for l in byl:
        r = L.get(l)
        if l in sched or not r or not r.get('total') or not league_info(l)[2]: continue
        if r.get('cross') in ('none', 'fail', 'stale') and len([j for j in jobs if j['kind'] == 'ss']) < cap_tables + 10:
            jobs.append({'id': 'S_' + str(len(jobs)), 'kind': 'ss', 'league': l, 'url': SS + league_info(l)[2], 'prompt': P_SS})
    # 2) αγώνες: πρώτα όσοι έχουν ομάδα της λίστας
    wn = watch_names_from(standings, targets)
    def prio(x):
        d, m = x
        st = stats.get(f"{d}|{m['c']}")
        w = norm(m['h']) in wn.get(m['l'], set()) or norm(m['a']) in wn.get(m['l'], set())
        ko = kickoff(d, m['t'])
        age = (now - datetime.fromisoformat(st['at'])).total_seconds() / 3600 if st and st.get('at') else 999
        soon = (ko - now).total_seconds() / 3600
        need = (not st) or ('hhl' not in st) or (soon <= 6 and age > 1) or age > 4  # 'hhl': στατιστικά χωρίς σκορ ανά αγώνα (παλιός κώδικας)
        return (not need, bool(st and st.get('hhl')), ko)  # v2.25: όλοι οι αγώνες ίσοι· πρώτα όσοι δεν έχουν στοιχεία, με σειρά έναρξης  # πρώτα όσοι δεν έχουν καθόλου σκορ ανά αγώνα (καρτέλα Γκολ), μετά οι ανανεώσεις
    cand = [x for x in sorted(ms, key=prio) if not prio(x)[0]]
    for d, m in cand[:cap_matches]:
        jobs.append({'id': f"M_{d}_{m['c']}", 'kind': 'match', 'date': d, 'code': m['c'], 'url': mobile(m['u']), 'prompt': P_MATCH})
    # 2β) προγνωστικά tipsters: ανά πρωτάθλημα, κάθε 3 ώρες
    TP = load(os.path.join(dbdir, 'tips.json'), {}) or {}
    tat = TP.get('at') or {}
    for l in sorted(byl):
        if l not in OLBG_PAGES: continue
        a = tat.get(l)
        if a and not FORCE and (now - datetime.fromisoformat(a)).total_seconds() < 3 * 3600: continue
        jobs.append({'id': 'P_' + str(len(jobs)), 'kind': 'tips', 'league': l, 'url': OLBG + OLBG_PAGES[l] + '/1', 'prompt': P_TIPS})
    # 2γ) τζίροι: σήμερα κάθε ενημέρωση, αύριο κάθε 3 ώρες
    for back, every in ((0, 0), (-1, 3)):
        d = (now.date() - timedelta(days=back)).isoformat()
        if d not in coupons: continue
        MO = load(os.path.join(dbdir, f'money_{d}.json'), {}) or {}
        if every and not FORCE and MO.get('updated') and (now - datetime.fromisoformat(MO['updated'])).total_seconds() < every * 3600: continue
        jobs.append({'id': f'Y_{d}', 'kind': 'money', 'date': d, 'url': f'https://www.agones.gr/m/tziros?date={d}', 'prompt': P_MONEY})
    # 2δ) Matchbook (τζίρος ανά σημείο, σε €): σήμερα ανά 2 ώρες, αύριο ανά 4 ώρες· μόνο αγώνες που δεν έχουν αρχίσει
    for back, every in ((0, 2), (-1, 4)):
        d = (now.date() - timedelta(days=back)).isoformat()
        if d not in coupons: continue
        MO = load(os.path.join(dbdir, f'money_{d}.json'), {}) or {}
        if not FORCE and MO.get('mbu') and (now - datetime.fromisoformat(MO['mbu'])).total_seconds() < every * 3600 - 600: continue
        a = max(now, kickoff(d, '05:00')); b = kickoff(d, '05:00') + timedelta(days=1)
        if a >= b: continue
        k = min(8, max(2, -(-int(MO.get('mbn') or 60) * 4300 // 100000) + 1))
        url = MB_URL.format(a=int(a.timestamp()), b=int(b.timestamp()))
        for i in range(k):
            jobs.append({'id': f'MB_{d}_{i}', 'kind': 'mb', 'date': d, 'url': url, 'offset': i * 100000, 'prompt': P_MB})
    # 3) αποτελέσματα: όπου υπάρχει πρόταση αγώνα που έχει τελειώσει (έναρξη + 2 ώρες) και δεν έχει επιβεβαιωμένο σκορ
    for back in (1, 0):
        d = (now.date() - timedelta(days=back)).isoformat()
        pk = (load(os.path.join(dbdir, f'picks_{d}.json'), {}) or {}).get('m') or {}
        rs = (load(os.path.join(dbdir, f'results_{d}.json'), {}) or {}).get('m') or {}
        cp = (coupons.get(d) or load(os.path.join(dbdir, f'coupons_{d}.json'), {}) or {}).get('matches') or []
        cm = {str(m['c']): m for m in cp}
        need = [k for k, v in pk.items() if v.get('verdict') in ('play', 'avoid', 'low') and k in cm
                and kickoff(d, cm[k]['t']) + timedelta(minutes=120) < now and not (rs.get(k) or {}).get('ok')]
        sc = (load(os.path.join(dbdir, f'scores_{d}.json'), {}) or {}).get('m') or {}
        live = [k for k, m in cm.items() if kickoff(d, m['t']) <= now < kickoff(d, m['t']) + timedelta(minutes=150)]
        unfinished = [k for k, v in sc.items() if v[2] != 'FT' and k in cm and kickoff(d, cm[k]['t']) + timedelta(minutes=120) < now]
        if (live or unfinished) and back == 0:
            for off in (0, 100000):
                jobs.append({'id': f'F_{d}_{off}', 'kind': 'fs', 'date': d, 'offset': off, 'url': FS_URL, 'prompt': P_FS})
        if need or live or unfinished:
            for off in (0, 100000, 200000, 300000):
                jobs.append({'id': f'R_{d}_{off}', 'kind': 'results', 'date': d, 'offset': off,
                             'url': f'https://www.agones.gr/?date={d}', 'prompt': P_RESULTS})
    # Το WebFetch κρατά «αποθηκευμένα αντίγραφα» σελίδων για ώρες: με μια παράμετρο που αλλάζει σε κάθε ενημέρωση
    # (ίδια για όλα τα κομμάτια της ίδιας σελίδας) παίρνουμε πάντα τη ζωντανή σελίδα. Όχι στο Matchbook (API).
    tag = now.strftime('%m%d%H%M')
    for j in jobs:
        if any(h in j['url'] for h in ('agones.gr', 'soccerstats.com', 'olbg.com', 'flashscore')):
            j['url'] += ('&' if '?' in j['url'] else '?') + 'v=' + tag
    return {'now': now_iso, 'jobs': jobs, 'n_tables': sum(j['kind'] == 'tables' for j in jobs),
            'n_matches': sum(j['kind'] == 'match' for j in jobs), 'euro_matches': len(ms)}

# ---------------- εκτέλεση ----------------
def run(dbdir, rawdir, outdir, now_iso):
    now = datetime.fromisoformat(now_iso)
    global RULES_CFG
    RULES_CFG = load(os.path.join(dbdir, 'rules.json'), {}) or {}
    os.makedirs(outdir, exist_ok=True)
    pl = json.load(open(os.path.join(rawdir, 'plan.json'), encoding='utf-8'))
    coupons = _coupons(dbdir)
    standings = load(os.path.join(dbdir, 'standings.json'), {}) or {}
    L = dict(standings.get('L') or {})
    stats_doc = load(os.path.join(dbdir, 'stats.json'), {}) or {}
    ST = dict(stats_doc.get('m') or {})
    mk = {d: dict((load(os.path.join(dbdir, f'markets_{d}.json'), {}) or {}).get('m') or {}) for d in coupons}
    raw = lambda j: open(os.path.join(rawdir, j['id'] + '.txt'), encoding='utf-8').read() if os.path.exists(os.path.join(rawdir, j['id'] + '.txt')) else ''
    rep = {'tables_ok': [], 'tables_one': [], 'tables_fail': [], 'match_ok': 0, 'match_fail': [], 'mk_ok': 0, 'mk_fail': []}
    # βαθμολογίες
    names = {}
    for c in coupons.values():
        for m in c['matches']: names.setdefault(m['l'], set()).update([m['h'], m['a']])
    jobs = pl['jobs']
    for j in jobs:
        if j['kind'] != 'tables': continue
        ssj = next((k for k in jobs if k['kind'] == 'ss' and k['league'] == j['league']), None)
        r = league_record(j['league'], raw(j), raw(ssj) if ssj else '', sorted(names.get(j['league'], [])), now_iso)
        old = L.get(j['league'])
        if r['status'] == 'fail' and old and old.get('status') in ('ok', 'one'):
            old = dict(old); old['last_fail'] = r.get('why'); old['last_fail_at'] = now_iso; L[j['league']] = old  # κρατά την προηγούμενη επιβεβαιωμένη
        else:
            L[j['league']] = r
        rep['tables_' + {'ok': 'ok', 'one': 'one'}.get(r['status'], 'fail')].append(j['league'] + ('' if r['status'] != 'fail' else ' (' + r.get('why', '') + ')'))
    tl = {j['league'] for j in jobs if j['kind'] == 'tables'}
    for j in jobs:
        if j['kind'] != 'ss' or j['league'] in tl: continue
        r = L.get(j['league'])
        if not r or not r.get('total') or not raw(j): continue
        r = apply_cross(dict(r), raw(j)); r['checked_at'] = now_iso; L[j['league']] = r
        rep['tables_' + {'ok': 'ok', 'one': 'one'}.get(r['status'], 'fail')].append(j['league'] + ' (διασταύρωση)' + ('' if r['status'] != 'fail' else ' (' + r.get('why', '') + ')'))
    # έλεγχος εντός/εκτός της βαθμολογίας με τις σελίδες αγώνων (πραγματικοί αγώνες εντός/εκτός κάθε ομάδας)
    votes = {}
    for j in jobs:
        if j['kind'] != 'match' or not raw(j): continue
        m = next((x for x in coupons.get(j['date'], {}).get('matches', []) if x['c'] == j['code']), None)
        rec = L.get(m['l']) if m else None
        if not rec or rec.get('status') not in ('ok', 'one'): continue
        st0, _ = compute(raw(j), m, kickoff(j['date'], m['t']).date())
        if not st0: continue
        for team, side, key in ((m['h'], '_allH', 'home'), (m['a'], '_allA', 'away')):
            other = 'away' if key == 'home' else 'home'
            a = rec[key].get(team); b = rec[other].get(team)
            if not a or not b: continue
            fa = all(x <= y for x, y in zip(st0[side], a[:3])); fb = all(x <= y for x, y in zip(st0[side], b[:3]))
            if fa != fb:
                v = votes.setdefault(m['l'], [0, 0]); v[0 if fa else 1] += 1
    for l, (ok_n, ok_s) in votes.items():
        if ok_s >= 2 and ok_n == 0:
            r = dict(L[l]); r['home'], r['away'] = r['away'], r['home']
            r['ha_fix'] = f'εντός/εκτός διορθώθηκαν από {ok_s} σελίδες αγώνων ({now_iso[:16]})'
            L[l] = r; rep.setdefault('ha_fix', []).append(l)
    # αγώνες
    for j in jobs:
        if j['kind'] != 'match': continue
        d, code = j['date'], j['code']
        m = next((x for x in coupons.get(d, {}).get('matches', []) if x['c'] == code), None)
        if not m: continue
        txt = raw(j)
        if not txt: rep['match_fail'].append(f'{code}: δεν διαβάστηκε'); continue
        mday = kickoff(d, m['t']).date()
        st, why = compute(txt, m, mday)
        if st:
            # διασταύρωση με τη βαθμολογία: η έδρα/εκτός των 8 τελευταίων δεν μπορεί να ξεπερνά τα σύνολα του πίνακα
            rec = L.get(m['l'])
            bad = None
            if rec and rec.get('status') in ('ok', 'one'):
                tab = {r['name']: r for r in rec['total']}
                for team, n_all, key, side in ((m['h'], st['_nH'], 'home', '_allH'), (m['a'], st['_nA'], 'away', '_allA')):
                    tr = tab.get(team)
                    if not tr: bad = f'{team} όχι στη βαθμολογία'; break
                    if n_all > tr['p']: bad = f'{team}: περισσότεροι αγώνες από τη βαθμολογία'; break
                    vrec = rec[key][team][:3]
                    if any(x > y for x, y in zip(st[side], vrec)):  # δεν γίνεται να έχει περισσότερες Ν/Ι/Η στην έδρα από όσες γράφει ο πίνακας
                        bad = f'{team}: ρεκόρ {"εντός" if key=="home" else "εκτός"} μεγαλύτερο από τη βαθμολογία'; break
                    if n_all == tr['p'] and st[side] != vrec:  # έχουμε όλη τη σεζόν: πρέπει να συμφωνεί ακριβώς
                        bad = f'{team}: ρεκόρ {"εντός" if key=="home" else "εκτός"} ≠ βαθμολογία'; break
            if bad:
                rep['match_fail'].append(f'{code}: {bad}'); continue
            for k in ('_allH', '_allA', '_nH', '_nA'): st.pop(k, None)
            st['at'] = now_iso
            ST[f'{d}|{code}'] = st; rep['match_ok'] += 1
        else:
            rep['match_fail'].append(f'{code}: {why}')
        mx, why2 = check_markets(parse_odds(txt), m)
        if mx:
            mx['at'] = now_iso; mk.setdefault(d, {})[str(code)] = mx; rep['mk_ok'] += 1
        else:
            rep['mk_fail'].append(f'{code}: {why2}')
    today = now.date().isoformat()
    ST = {k: v for k, v in ST.items() if k[:10] >= (now.date() - timedelta(days=1)).isoformat()}
    # λίστα παρακολούθησης + προτάσεις
    forms = {}
    for k, st in ST.items():
        d, code = k.split('|')
        m = next((x for x in coupons.get(d, {}).get('matches', []) if str(x['c']) == code), None)
        if not m: continue
        forms.setdefault(m['l'], {})
        forms[m['l']].setdefault(m['h'], st['hf']); forms[m['l']].setdefault(m['a'], st['af'])
    leagues = []
    euro_l = sorted({m['l'] for c in coupons.values() for m in c['matches'] if is_euro(m['l'])})
    # πρωταθλήματα εκτός κουπονιού (χειμερινή διακοπή / τέλος σεζόν): βαθμολογία από Flashscore + SoccerStats (off)
    euro_l += sorted(l for l, r in L.items() if r.get('off') and l not in euro_l)
    for l in euro_l:
        rec = L.get(l)
        if not rec:
            leagues.append({'l': l, 'status': 'pending', 'teams': []}); continue
        teams = watch_league(rec, forms.get(l, {}))
        leagues.append({'l': l, 'status': rec['status'], 'check': rec.get('check') or rec.get('why', ''), 'src': rec.get('src', []),
                        'at': rec.get('at'), 'top': rec.get('top'), 'spots': rec.get('spots'), 'tsize': len(rec.get('total') or []),
                        'last_fail': rec.get('last_fail'), 'off': rec.get('off'), 'teams': teams})
    wn = {Lg['l']: {norm(t['name']) for t in Lg['teams']} for Lg in leagues}
    old_picks = {d: ((load(os.path.join(dbdir, f'picks_{d}.json'), {}) or {}).get('m') or {}) for d in coupons}
    picks = {}
    for d, c in coupons.items():
        if d < today: continue
        for m in c['matches']:
            if not is_euro(m['l']): continue
            w = wn.get(m['l'], set())  # v2.25: πρόταση για ΟΛΟΥΣ τους ευρωπαϊκούς αγώνες, όχι μόνο της λίστας
            prev = old_picks.get(d, {}).get(str(m['c']))
            if prev and prev.get('verdict') in ('play', 'avoid', 'low') and kickoff(d, m['t']) <= now:
                prev = dict(prev); prev['frozen'] = True
                picks.setdefault(d, {})[str(m['c'])] = prev; continue  # μετά την έναρξη η πρόταση δεν αλλάζει
            st = ST.get(f"{d}|{m['c']}")
            rec = L.get(m['l'])
            if not st:
                picks.setdefault(d, {})[str(m['c'])] = {'verdict': 'pending', 'why': 'αναμένονται τα στοιχεία του αγώνα από το Agones'}; continue
            r = decide(m, st, rec, w, mk.get(d, {}).get(str(m['c'])))
            r['at'] = now_iso
            try: r['sb'] = sb_compact(sb_predict(m, st, rec if rec and rec.get('status') in ('ok', 'one') else None, mk.get(d, {}).get(str(m['c']))))
            except Exception as ex: r['sb'] = {'v': 'pending', 'err': str(ex)[:80]}
            picks.setdefault(d, {})[str(m['c'])] = r
    # προγνωστικά tipsters
    TP = load(os.path.join(dbdir, 'tips.json'), {}) or {}
    TPm, tat = dict(TP.get('m') or {}), dict(TP.get('at') or {})
    for j in jobs:
        if j['kind'] != 'tips' or not raw(j): continue
        l = j['league']
        tps = parse_tips(raw(j), now.astimezone(timezone.utc))
        cm = [(d, m) for d, c in coupons.items() for m in c['matches'] if m['l'] == l and kickoff(d, m['t']) > now]
        got, miss = match_tips(tps, cm, kickoff, ATH)
        for k in [k for k, v in TPm.items() if v.get('l') == l and kickoff(*k.split('|')[0:1], v.get('t', '00:00')) > now]:
            TPm.pop(k, None)  # αντικατάσταση των παλιών του ίδιου πρωταθλήματος (μόνο αγώνες που δεν άρχισαν)
        for (d, code), lst in got.items():
            m = next(x for dd, x in cm if dd == d and x['c'] == code)
            best = max(lst, key=lambda x: (x['w'], x['n']))
            TPm[f'{d}|{code}'] = {'l': l, 't': m['t'], 'pick': best['pick'], 'w': best['w'], 'n': best['n'], 'en': f"{best['h']} - {best['a']}",
                                  'all': [[x['pick'], x['w'], x['n'], x['mkt']] for x in lst], 'src': 'OLBG', 'at': now_iso}
        tat[l] = now_iso
        if miss: rep.setdefault('tips_miss', []).extend(miss[:5])
    keep_from = (now.date() - timedelta(days=1)).isoformat()
    TPm = {k: v for k, v in TPm.items() if k[:10] >= keep_from}
    # τζίροι
    money_docs = {}
    def mdoc(d):
        if d not in money_docs:
            old = load(os.path.join(dbdir, f'money_{d}.json'), {}) or {}
            money_docs[d] = {'date': d, 'updated': old.get('updated'), 'source': 'agones.gr/tziros + matchbook.com',
                             'm': dict(old.get('m') or {}), 'mb': dict(old.get('mb') or {}), 'mbu': old.get('mbu'), 'mbn': old.get('mbn')}
        return money_docs[d]
    for j in jobs:
        if j['kind'] != 'money' or not raw(j): continue
        d = j['date']; c = coupons.get(d)
        if not c: continue
        DOC = mdoc(d); DOC['updated'] = now_iso; MO = DOC['m']
        byid = {}
        for m in c['matches']:
            mm = re.search(r'/livescore/(\d+-\d+)/', m.get('u') or '')
            if mm: byid[mm.group(1)] = m
        for mid, (h, a, v) in parse_money(raw(j)).items():
            m = byid.get(mid)
            if not m or norm(h) != norm(m['h']) or norm(a) != norm(m['a']) or sum(v[:3]) <= 0: continue
            if kickoff(d, m['t']) <= now: continue  # μετά τη σέντρα κρατάμε την τελευταία εικόνα πριν από τον αγώνα
            k = str(m['c']); hist = list(MO.get(k) or [])
            if not hist or hist[-1][1:] != v: hist.append([now_iso[:16]] + v)
            MO[k] = hist[-24:]
    for d in sorted({j['date'] for j in jobs if j['kind'] == 'mb'}):
        c = coupons.get(d); txt = [raw(j) for j in jobs if j['kind'] == 'mb' and j['date'] == d]
        if not c or not txt or not txt[0]: continue
        ev, n = {}, None
        for t in txt:
            if not t: continue
            e, nn = parse_mb(t); ev.update(e); n = n if nn is None else nn
        if not ev and n is None: continue
        DOC = mdoc(d); DOC['mbu'] = now_iso
        if n is not None: DOC['mbn'] = n
        live = [m for m in c['matches'] if kickoff(d, m['t']) > now]
        for k, v in match_mb(ev, live, d).items():
            hist = list(DOC['mb'].get(k) or [])
            if not hist or hist[-1][1:] != v: hist.append([now_iso[:16]] + v)
            DOC['mb'][k] = hist[-24:]
    # σκορ όλων των αγώνων του κουπονιού (για τα δελτία) και ιστορικό αποδόσεων
    score_docs, odds_docs = {}, {}
    FS_FT = {}
    for back in (1, 0):
        d = (now.date() - timedelta(days=back)).isoformat()
        rj = [j for j in jobs if j['kind'] == 'results' and j['date'] == d]
        if not rj: continue
        got = {}
        for j in rj: got.update(parse_scores(raw(j)))
        cdoc = coupons.get(d) or load(os.path.join(dbdir, f'coupons_{d}.json'), {}) or {}
        cm = {str(m['c']): m for m in cdoc.get('matches') or []}
        SC = dict(((load(os.path.join(dbdir, f'scores_{d}.json'), {}) or {}).get('m') or {}))
        for k, v in list(SC.items()):  # παλιές λάθος αναγνώσεις «τελικό» πριν από την ώρα του
            m = cm.get(k)
            if m and v[2] == 'FT' and len(v) > 3 and v[3] and datetime.fromisoformat(v[3]) < kickoff(d, m['t']) + timedelta(minutes=95):
                SC[k] = [v[0], v[1], '?', v[3]]
        fsr = [r for j in jobs if j['kind'] == 'fs' and j['date'] == d for r in parse_fs(raw(j) or '')]
        started = [m for m in cm.values() if kickoff(d, m['t']) <= now < kickoff(d, m['t']) + timedelta(minutes=180)]
        FSd = match_fs(fsr, started, {k: (v[0], v[1]) for k, v in SC.items()}) if fsr else {}
        for k, (st, hg, ag) in FSd.items():
            m = cm[k]; el = (now - kickoff(d, m['t'])).total_seconds() / 60
            if st == 'FT' and el < 95: st = '?'
            mm = re.match(r'(\d+)', st)
            if mm and int(mm.group(1)) > el + 5: st = '?'
            SC[k] = [hg, ag, st, now_iso]
        FS_FT[d] = {k: (cm[k]['h'], cm[k]['a'], SC[k][0], SC[k][1]) for k in FSd if SC[k][2] == 'FT'}
        for k, (h, a, hg, ag, stt) in got.items():
            m = cm.get(k)
            if not m or norm(h) != norm(m['h']) or norm(a) != norm(m['a']) or hg > 15 or ag > 15: continue
            if kickoff(d, m['t']) > now: continue
            stt = sane_status(d, m, stt, now)
            if k in FSd: continue  # το Flashscore έχει προτεραιότητα στην κατάσταση (λεπτό/ημίχρονο/τελικό)
            if SC.get(k, [None, None, ''])[2] == 'FT' and stt != 'FT': continue  # δεν γυρνάμε πίσω από τελικό
            SC[k] = [hg, ag, stt, now_iso]
        score_docs[d] = SC
    for d, c in coupons.items():
        if d < today: continue
        OH = dict(((load(os.path.join(dbdir, f'odds_{d}.json'), {}) or {}).get('m') or {}))
        for m in c['matches']:
            if not m.get('o') or len(m['o']) != 3 or kickoff(d, m['t']) <= now: continue
            k = str(m['c']); hist = list(OH.get(k) or [])
            if not hist or hist[-1][1:] != list(m['o']):
                hist.append([now_iso[:16]] + list(m['o']))
            OH[k] = hist[-30:]
        odds_docs[d] = OH
    # αποτελέσματα (δύο ίδιες αναγνώσεις σε διαφορετικές ενημερώσεις = επιβεβαιωμένο σκορ)
    res_docs = {}
    for back in (1, 0):
        d = (now.date() - timedelta(days=back)).isoformat()
        rj = [j for j in jobs if j['kind'] == 'results' and j['date'] == d]
        if not rj: continue
        got = {}
        for j in rj: got.update(parse_results(raw(j)))
        _cd = coupons.get(d) or load(os.path.join(dbdir, f'coupons_{d}.json'), {}) or {}
        _cm = {str(m['c']): m for m in _cd.get('matches') or []}
        got = {k: v for k, v in got.items() if k in _cm and sane_status(d, _cm[k], 'FT', now) == 'FT'}
        got.update(FS_FT.get(d, {}))  # τελικά του Flashscore (έχουν ήδη ελεγχθεί για χρόνο)
        cdoc = coupons.get(d) or load(os.path.join(dbdir, f'coupons_{d}.json'), {}) or {}
        cm = {str(m['c']): m for m in cdoc.get('matches') or []}
        pk = picks.get(d) or ((load(os.path.join(dbdir, f'picks_{d}.json'), {}) or {}).get('m') or {})
        mkd = mk.get(d) or ((load(os.path.join(dbdir, f'markets_{d}.json'), {}) or {}).get('m') or {})
        RS = dict(((load(os.path.join(dbdir, f'results_{d}.json'), {}) or {}).get('m') or {}))
        for key, v in list(RS.items()):  # βαθμολογήσεις από λάθος «τελικό» (ανάγνωση πριν περάσουν 105')
            k = key.split('|')[-1]; m = cm.get(k)
            if m and not v.get('ok') and v.get('first') and datetime.fromisoformat(v['first']) < kickoff(d, m['t']) + timedelta(minutes=105):
                del RS[key]
        for k, v in pk.items():
            if v.get('verdict') not in ('play', 'avoid', 'low') or k not in cm or k not in got: continue
            m = cm[k]; h, a, hg, ag = got[k]
            if norm(h) != norm(m['h']) or norm(a) != norm(m['a']) or hg > 15 or ag > 15: rep['match_fail'].append(f'{k}: αποτέλεσμα με άλλα ονόματα'); continue
            if kickoff(d, m['t']) + timedelta(minutes=105) > now: continue
            old = RS.get(k) or {}
            ok = bool(old.get('s') == [hg, ag] and old.get('first') and old.get('first') != now_iso) or bool(old.get('ok') and old.get('s') == [hg, ag])
            odd, est = pick_odd(m, mkd.get(k), v.get('pick')) if v.get('verdict') in ('play', 'low') else (None, False)
            RS[k] = {'h': m['h'], 'a': m['a'], 'l': m['l'], 't': m['t'], 's': [hg, ag], 'verdict': v['verdict'], 'pick': v.get('pick'),
                     'res': grade(v.get('pick'), hg, ag) if v.get('verdict') in ('play', 'low') else None, 'odd': odd, 'est': est,
                     'team': (v.get('data') or {}).get('team'), 'p': (v.get('data') or {}).get('p'), 'pm': (v.get('data') or {}).get('pm'),
                     'val': (v.get('data') or {}).get('val'), 'first': old.get('first') if old.get('s') == [hg, ag] else now_iso,
                     'ok': ok, 'at': now_iso, 'src': 'agones'}
            if old.get('s') and old.get('s') != [hg, ag]: RS[k]['changed'] = old.get('s')
        for key, tv in TPm.items():
            if key[:10] != d: continue
            k = key.split('|')[1]
            if k not in cm or k not in got or tv['n'] < 5: continue
            m = cm[k]; h, a, hg, ag = got[k]
            if norm(h) != norm(m['h']) or norm(a) != norm(m['a']) or kickoff(d, m['t']) + timedelta(minutes=105) > now: continue
            old = RS.get('T|' + k) or {}
            ok = bool(old.get('s') == [hg, ag] and old.get('first') and old.get('first') != now_iso) or bool(old.get('ok') and old.get('s') == [hg, ag])
            odd, est = pick_odd(m, mkd.get(k), tv['pick'])
            RS['T|' + k] = {'h': m['h'], 'a': m['a'], 'l': m['l'], 't': m['t'], 's': [hg, ag], 'verdict': 'tip', 'pick': tv['pick'],
                            'res': grade(tv['pick'], hg, ag), 'odd': odd, 'est': est, 'p': round(tv['w'] / tv['n'], 3), 'w': tv['w'], 'n': tv['n'],
                            'first': old.get('first') if old.get('s') == [hg, ag] else now_iso, 'ok': ok, 'at': now_iso, 'src': 'OLBG + agones'}
        # καρτέλες στατιστικών (ίδια κριτήρια με την εφαρμογή): Προϊστορία 1/Χ/2, Φόρμα, Έδρες
        for k, (h, a, hg, ag) in got.items():
            m = cm.get(k); st = ST.get(f'{d}|{k}')
            if not m or not st or not m.get('o') or len(m['o']) != 3: continue
            if norm(h) != norm(m['h']) or norm(a) != norm(m['a']) or kickoff(d, m['t']) + timedelta(minutes=105) > now: continue
            cands = []
            hx = st.get('h2h') or {}; n = hx.get('n', 0)
            if 4 <= n <= 10:
                if hx.get('w', 0) / n >= 0.6: cands.append(('H1', 'h2h', '1', hx['w'] / n))
                if hx.get('d', 0) / n >= 0.4: cands.append(('HX', 'h2h', 'Χ', hx['d'] / n))
                if hx.get('l', 0) / n >= 0.6: cands.append(('H2', 'h2h', '2', hx['l'] / n))
            hf, af = st.get('hf', ''), st.get('af', '')
            if len(hf) >= 6 and len(af) >= 6:
                ph, pa = ppg(hf), ppg(af)
                if abs(ph - pa) >= 0.75: cands.append(('F', 'form', '1' if ph >= pa else '2', round(max(ph, pa), 2)))
            hh = st.get('hh', '')
            if len(hh) >= 5 and ppg(hh) >= 2.0: cands.append(('E', 'home', '1', round(ppg(hh), 2)))
            dp = draw_p(st)
            if dp and dp[0] >= 0.38 and dp[1] >= 0.25:
                cands.append(('XD', 'xd', 'Χ', dp[0]))
                tv = TPm.get(f'{d}|{k}') or {}; mx = money_x(money_docs.get(d) or load(os.path.join(dbdir, f'money_{d}.json'), {}) or {}, k, m)
                if (tv.get('pick') == 'Χ' and tv.get('n', 0) >= 5) or (mx is not None and mx >= 0.40): cands.append(('XA', 'xa', 'Χ', dp[0]))
            if st.get('hhl') and st.get('ahl'):
                EVG = {'o25': lambda f, a: f + a >= 3, 'gg': lambda f, a: f > 0 and a > 0, 'o15': lambda f, a: f + a >= 2}
                for gk, gpick, need in (('o25', 'Over 2.5', 0.6), ('gg', 'GG', 0.6), ('o15', 'Over 1.5', 0.75)):
                    parts = [L_ for L_ in (st['hhl'], st['ahl'], st.get('h2hs') if len(st.get('h2hs') or []) >= 4 else None) if L_]
                    rates = [sum(EVG[gk](x[0], x[1]) for x in L_) / len(L_) for L_ in parts]
                    if len(rates) >= 2 and sum(rates) / len(rates) >= need and min(rates) >= 0.5:
                        cands.append(('G' + gk, 'g_' + gk, gpick, sum(rates) / len(rates)))
            for pre, kind, pk, val in cands:
                key = f'{pre}|{k}'; old = RS.get(key) or {}
                ok = bool(old.get('s') == [hg, ag] and old.get('first') and old.get('first') != now_iso) or bool(old.get('ok') and old.get('s') == [hg, ag])
                RS[key] = {'h': m['h'], 'a': m['a'], 'l': m['l'], 't': m['t'], 's': [hg, ag], 'verdict': kind, 'pick': pk,
                           'res': grade(pk, hg, ag), 'odd': (m['o'][('1', 'Χ', '2').index(pk)] if pk in ('1', 'Χ', '2') else pick_odd(m, mkd.get(k), pk)[0]),
                           'est': pk == 'Over 1.5', 'p': round(val, 3),
                           'first': old.get('first') if old.get('s') == [hg, ag] else now_iso, 'ok': ok, 'at': now_iso, 'src': 'agones'}
        _md = money_docs.get(d) or load(os.path.join(dbdir, f'money_{d}.json'), {}) or {}
        MOd, MBd = (_md.get('m') or {}), (_md.get('mb') or {})
        for k, (h, a, hg, ag) in got.items():
            m = cm.get(k); hist = MOd.get(k); hmb = MBd.get(k)
            if not m or not (hist or hmb) or not m.get('o') or len(m['o']) != 3: continue
            if norm(h) != norm(m['h']) or norm(a) != norm(m['a']) or kickoff(d, m['t']) + timedelta(minutes=105) > now: continue
            v = [(hist[-1][1 + i] if hist else 0) + (hmb[-1][1 + i] if hmb else 0) for i in range(3)]; tot = sum(v)
            if tot < 5000: continue
            s3 = sum(1 / x for x in m['o']); imp = [1 / x / s3 for x in m['o']]; sh = [x / tot for x in v]
            # v2.24: μόνο τα χρήματα: Χ με 40%+, αλλιώς άσσος/διπλό με 70%+ (χωρίς σύγκριση με την απόδοση)
            if sh[1] >= 0.40: i = 1
            else:
                i = 0 if sh[0] >= sh[2] else 2
                if sh[i] < 0.70: continue
            if m['o'][i] < 1.30: continue
            pk = ('1', 'Χ', '2')[i]; key = f'Y|{k}'; old = RS.get(key) or {}
            ok = bool(old.get('s') == [hg, ag] and old.get('first') and old.get('first') != now_iso) or bool(old.get('ok') and old.get('s') == [hg, ag])
            RS[key] = {'h': m['h'], 'a': m['a'], 'l': m['l'], 't': m['t'], 's': [hg, ag], 'verdict': 'money', 'pick': pk, 'res': grade(pk, hg, ag),
                       'odd': m['o'][i], 'est': False, 'p': round(sh[i], 3), 'imp': round(imp[i], 3), 'tot': tot,
                       'first': old.get('first') if old.get('s') == [hg, ag] else now_iso, 'ok': ok, 'at': now_iso, 'src': 'agones'}
        res_docs[d] = RS
    # γραφή
    w = lambda name, obj: json.dump(obj, open(os.path.join(outdir, name), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    w('standings.json', {'updated': now_iso, 'L': L})
    # v2.29: το έγγραφο της βάσης έχει όριο 256 KB. Πρώτα σήμερα και μετά· τα χθεσινά μόνο όσο χωράνε (έως ~225 KB).
    out_st = {k: v for k, v in ST.items() if k[:10] >= today}
    size = len(json.dumps(out_st, ensure_ascii=False, separators=(',', ':')).encode())
    for k in sorted((k for k in ST if k[:10] < today), reverse=True):
        s1 = len(json.dumps({k: ST[k]}, ensure_ascii=False, separators=(',', ':')).encode())
        if size + s1 > 225000: break
        out_st[k] = ST[k]; size += s1
    w('stats.json', {'updated': now_iso, 'm': out_st})
    for d, x in mk.items():
        w(f'markets_{d}.json', {'date': d, 'updated': now_iso, 'source': 'agones.gr', 'm': x})
    w('targets.json', {'updated': now_iso, 'engine': 2, 'rule': RULE, 'leagues': leagues})
    for d in coupons:
        if d >= today: w(f'picks_{d}.json', {'date': d, 'updated': now_iso, 'm': picks.get(d, {})})
    w('tips.json', {'updated': now_iso, 'source': 'olbg.com', 'at': tat, 'm': TPm})
    for d, DOC in money_docs.items():
        w(f'money_{d}.json', {k: v for k, v in DOC.items() if v is not None})
    for d, SC in score_docs.items():
        w(f'scores_{d}.json', {'date': d, 'updated': now_iso, 'source': 'agones.gr', 'm': SC})
    for d, OH in odds_docs.items():
        w(f'odds_{d}.json', {'date': d, 'updated': now_iso, 'source': 'agones.gr', 'm': OH})
    for d, RS in res_docs.items():
        # v2.29: όριο 256 KB ανά έγγραφο — αν πλησιάζει, οι επιβεβαιωμένοι αγώνες κρατούν μόνο ό,τι χρειάζεται η εφαρμογή
        if len(json.dumps(RS, ensure_ascii=False, separators=(',', ':')).encode()) > 225000:
            for v in RS.values():
                if v.get('ok'):
                    for f in ('first', 'pm', 'val', 'est', 'src', 'at'): v.pop(f, None)
        w(f'results_{d}.json', {'date': d, 'updated': now_iso, 'source': 'agones.gr', 'm': RS})
    nw = sum(len(x['teams']) for x in leagues)
    np = sum(1 for d in picks for v in picks[d].values() if v['verdict'] == 'play')
    na = sum(1 for d in picks for v in picks[d].values() if v['verdict'] == 'avoid')
    nl = sum(1 for d in picks for v in picks[d].values() if v['verdict'] == 'low')
    nn = sum(1 for d in picks for v in picks[d].values() if v['verdict'] == 'pending')
    lines = [f"Βαθμολογίες: {len(rep['tables_ok'])} με 2 πηγές, {len(rep['tables_one'])} μόνο Agones, {len(rep['tables_fail'])} απέτυχαν",
             f"Αγώνες: {rep['match_ok']} στατιστικά, {rep['mk_ok']} αγορές· απορρίφθηκαν {len(rep['match_fail'])}",
             f"Λίστα παρακολούθησης: {nw} ομάδες· αγώνες της: {np} με πρόταση (απόδοση ≥1.30 με αξία), {nl} μόνο με χαμηλή απόδοση, {na} αποφυγή, {nn} αναμένουν στοιχεία"]
    for d, RS in res_docs.items():
        okr = [v for v in RS.values() if v['ok'] and v['res']]
        lines.append(f"Αποτελέσματα {d}: {sum(v['res']=='won' for v in okr)}/{len(okr)} προτάσεις κέρδισαν (επιβεβαιωμένα)· {sum(not v['ok'] for v in RS.values())} περιμένουν δεύτερη ανάγνωση")
    lines.append(f"Tipsters (OLBG): {len(TPm)} αγώνες του κουπονιού με προγνωστικά" + (f" · δεν ταίριαξαν: {', '.join(rep['tips_miss'][:6])}" if rep.get('tips_miss') else ''))
    if rep['tables_fail']: lines.append('Απέτυχαν: ' + '; '.join(rep['tables_fail'][:8]))
    if rep.get('ha_fix'): lines.append('Διορθώθηκαν εντός/εκτός βαθμολογίας: ' + ', '.join(rep['ha_fix']))
    if rep['match_fail']: lines.append('Απορρίψεις αγώνων: ' + '; '.join(x for x in rep['match_fail'] if 'δεν διαβάστηκε' not in x)[:900] + (f" (+{sum('δεν διαβάστηκε' in x for x in rep['match_fail'])} δεν διαβάστηκαν)" if any('δεν διαβάστηκε' in x for x in rep['match_fail']) else ''))
    open(os.path.join(outdir, 'report.txt'), 'w', encoding='utf-8').write('\n'.join(lines))
    return lines

if __name__ == '__main__':
    cmd = sys.argv[1]
    if cmd == 'plan':
        caps = [int(x) for x in sys.argv[4:6]]
        print(json.dumps(plan(sys.argv[2], sys.argv[3], *caps), ensure_ascii=False, indent=1))
    elif cmd == 'plan_scores':
        # «Σκορ τώρα»: μόνο οι λήψεις σκορ (τα κομμάτια της σελίδας ημέρας του Agones) για χθες/σήμερα
        p = plan(sys.argv[2], sys.argv[3])
        jobs = [j for j in p['jobs'] if j['kind'] in ('results', 'fs')]
        if not jobs:
            now = datetime.fromisoformat(sys.argv[3]); d = now.date().isoformat(); tag = now.strftime('%m%d%H%M')
            jobs = [{'id': f'R_{d}_{off}', 'kind': 'results', 'date': d, 'offset': off,
                     'url': f'https://www.agones.gr/?date={d}&v={tag}', 'prompt': P_RESULTS} for off in (0, 100000, 200000, 300000)]
        print(json.dumps({'now': sys.argv[3], 'jobs': jobs}, ensure_ascii=False, indent=1))
    elif cmd == 'plan_extra':
        # κουμπί «Ανανέωση» στους Tipsters / Τζίρους: μόνο αυτές οι λήψεις, χωρίς χρονικά όρια
        FORCE = True
        want = {'tips': ('tips',), 'money': ('money', 'mb')}.get(sys.argv[4], ('tips', 'money', 'mb'))
        p = plan(sys.argv[2], sys.argv[3])
        print(json.dumps({'now': sys.argv[3], 'what': sys.argv[4], 'jobs': [j for j in p['jobs'] if j['kind'] in want]}, ensure_ascii=False, indent=1))
    elif cmd == 'check':
        print(check_text(open(sys.argv[2], encoding='utf-8').read(), sys.argv[3]))
    elif cmd == 'run':
        print('\n'.join(run(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5])))
