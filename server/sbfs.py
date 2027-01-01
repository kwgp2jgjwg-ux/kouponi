#!/usr/bin/env python3
"""SmartBet – η μία ανάλυση, με τα στοιχεία του flashscore.com (fsd/<id>.json) και το κουπόνι του Agones.
Χωρίς αποδόσεις στην πρόβλεψη: οι αποδόσεις μπαίνουν ΜΟΝΟ για να κρυφτούν όσα είναι κάτω από 1.30.
Πηγές: σεζόν συνολικά 35%, σεζόν έδρα/εκτός 20%, φόρμα 8 τελευταίων πρωταθλήματος 30%, 8 τελευταίοι εντός/εκτός 15%,
και προϊστορία έως 20% (4+ αναμετρήσεις) ή έως 28% (5+ τα τελευταία 3 χρόνια). Όλα με το σκορ της κανονικής διάρκειας.
Κανόνες ανά τύπο αγώνα (match_type): πρωτάθλημα · κύπελλο (διόρθωση κατηγορίας) · 1ος/ρεβάνς διπλών αγώνων ·
τελικός/Σούπερ Καπ (ουδέτερο γήπεδο χωρίς έδρα, γκολ ×0.90).
Γράφει /var/www/smartbet/data/sb_<D>.json = {"date","updated","m": {κωδικός: ανάλυση}} και, μέσω xsys.py, το data/xsys.json (Χ)."""
import json, math, os, re, sys, time
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sbcore as C
import fsguard as G

DAYS = 7   # πόσες μέρες μπροστά (σήμερα + 6): ίδιο με την επέκταση του υπολογιστή
WWW = '/var/www/smartbet'
DAY = 86400

TIER_UP, TIER_DOWN = 1.30, 0.66  # μεγάλη / μικρή κατηγορία σε κύπελλο/μπαράζ (ανά επίπεδο διαφοράς, έως 2)
# επίπεδο κατηγορίας (1 = πρώτη) για αγώνες κυπέλλου ανάμεσα σε ομάδες διαφορετικών πρωταθλημάτων
TIERS = {
 'ENGLAND': {'premier league': 1, 'championship': 2, 'league one': 3, 'league two': 4, 'national league': 5,
             'national league north': 6, 'national league south': 6, 'premier league 2': 4, 'u21 premier league': 4,
             'professional development league': 5, 'premier league cup': 4, 'premier league international cup': 4,
             'southern league': 7, 'isthmian league': 7, 'northern premier league': 7},
 'SCOTLAND': {'premiership': 1, 'championship': 2, 'league one': 3, 'league two': 4},
 'SPAIN': {'laliga': 1, 'laliga2': 2, 'laliga hypermotion': 2, 'primera rfef': 3, 'segunda rfef': 4, 'tercera rfef': 5},
 'ITALY': {'serie a': 1, 'serie b': 2, 'serie c': 3, 'serie d': 4, 'primavera 1': 4},
 'GERMANY': {'bundesliga': 1, '2. bundesliga': 2, '3. liga': 3, 'regionalliga': 4},
 'FRANCE': {'ligue 1': 1, 'ligue 2': 2, 'national': 3, 'national 2': 4},
 'PORTUGAL': {'liga portugal': 1, 'liga portugal 2': 2, 'liga 3': 3},
 'NETHERLANDS': {'eredivisie': 1, 'eerste divisie': 2},
 'BELGIUM': {'jupiler pro league': 1, 'challenger pro league': 2},
 'TURKEY': {'super lig': 1, '1. lig': 2, '2. lig': 3, '3. lig': 4},
 'GREECE': {'super league': 1, 'super league 2': 2},
 'CYPRUS': {'first division': 1, 'second division': 2},
 'AUSTRIA': {'bundesliga': 1, '2. liga': 2},
 'SWITZERLAND': {'super league': 1, 'challenge league': 2},
 'EGYPT': {'premier league': 1, 'division 2 a': 2, 'division 2': 2},
 'JAPAN': {'j1 league': 1, 'j2 league': 2, 'j3 league': 3, 'jfl': 4},
 'SAUDI ARABIA': {'saudi professional league': 1, 'division 1': 2, 'division 2': 3},
 'INDIA': {'isl': 1, 'i-league': 2, 'i-league 2': 3},
 'IRAN': {'persian gulf pro league': 1, 'azadegan league': 2},
 'WALES': {'cymru premier': 1, 'cymru north': 2, 'cymru south': 2},
 'ALGERIA': {'ligue 1': 1, 'ligue 2': 2},
 'MOROCCO': {'botola pro': 1, 'botola 2': 2},
 'TUNISIA': {'ligue professionnelle 1': 1, 'ligue 2': 2},
 'NORWAY': {'eliteserien': 1, 'obos-ligaen': 2, '1. division': 2},
 'SWEDEN': {'allsvenskan': 1, 'superettan': 2},
 'DENMARK': {'superliga': 1, '1st division': 2},
 'POLAND': {'ekstraklasa': 1, '1. liga': 2, '2. liga': 3},
 'CZECH REPUBLIC': {'chance liga': 1, 'fnl': 2},
 'ROMANIA': {'superliga': 1, 'liga 2': 2},
 'CROATIA': {'hnl': 1, 'prva nl': 2},
 'SERBIA': {'super liga': 1, 'prva liga': 2},
 'ISRAEL': {"ligat ha'al": 1, 'leumit league': 2},
 'QATAR': {'qsl': 1, 'qatar stars league': 1, 'second division': 2},
 'UNITED ARAB EMIRATES': {'uae league': 1, 'division 1': 2},
}
# νέοι/U21/U23 σε διοργανώσεις με πρώτες ομάδες: πάντα χαμηλότερα από κάθε επαγγελματική κατηγορία της χώρας
YOUTH_RE = re.compile(r'\b(u-?1[7-9]|u-?2[0-3]|primavera|youth|reserves?|next gen|development|premier league 2|premier league cup|ii)\b', re.I)
# αγώνες κυπέλλου / ευρωπαϊκών διοργανώσεων: η φάση και η μορφή βρίσκονται με αναζήτηση (cupinfo στον receiver), όχι από μνήμη
CUP_RE = re.compile(r'cup|trophy|pokal|coupe|copa|coppa|ta[çc]a|kupa|beker|pucar|cupa|super ?cup|supercopa|shield|play.?off|κύπελλο|'
                    r'champions\b|europa|conference|libertadores|sudamericana|nations league|qualif|world cup|euro|afc|caf|concacaf|club world', re.I)
SUPER_RE = re.compile(r'super ?cup|supercopa|supercoppa|super coupe|troph[ée]e des champions|community shield|supertaça|supertaca|s[üu]per kupa|супер', re.I)
FINAL_G = 0.90      # τελικός / Σούπερ Καπ: λιγότερα γκολ (ένας αγώνας για τρόπαιο, πιο κλειστός)
LEAD2_G = 0.85      # ρεβάνς με προβάδισμα 2+ γκολ από τον 1ο αγώνα: η ομάδα που προηγείται κλείνεται
LIST_MIN = 6        # λίστες Over/Γκολ-Γκολ: κάθε ομάδα με 6+ αγώνες σεζόν στο πρωτάθλημα που κρίνεται
CUPI = {}           # φάση/μορφή κυπέλλων (data/cupinfo.json, από την αναζήτηση του server)
def match_type(d, m, cc, comp, leg1):
    """Τι αγώνας είναι: 'league' πρωτάθλημα, 'cup' κύπελλο (ένας αγώνας / όμιλος), 'leg1'/'leg2' διπλοί αγώνες,
    'final' τελικός ή Σούπερ Καπ. Επιστρέφει (τύπος, ουδέτερο γήπεδο, σκορ 1ου αγώνα από τη σκοπιά του γηπεδούχου ή None)."""
    ci = (CUPI.get(d) or {}).get(str(m.get('c'))) or {}
    fmt = ci.get('fmt'); neutral = ci.get('neutral')
    if fmt == 'final' or SUPER_RE.search(comp or '') or SUPER_RE.search(m.get('l') or '') or re.search(r'σούπερ καπ', m.get('l') or '', re.I):
        return 'final', (neutral is not False), None
    if (leg1 and CUP_RE.search(comp or '')) or (fmt == 'two_legs' and ci.get('leg') == 2):
        sc = None
        if leg1:
            a, b = [int(x) for x in leg1['s'].split('-')]
            sc = (a, b) if leg1['h'] == m['h'] else (b, a)
        return 'leg2', False, sc
    if fmt == 'two_legs': return 'leg1', False, None
    if CUP_RE.search(comp or '') or fmt == 'single': return 'cup', bool(neutral), None
    return 'league', False, None

def cup_format(cc, comp, leg1):
    """Μόνο ό,τι ξέρουμε σίγουρα από τα δεδομένα: αν είναι επαναληπτικός (υπάρχει 1ος αγώνας τις τελευταίες 21 μέρες)."""
    if not CUP_RE.search(comp or ''): return None
    if leg1: return f"Επαναληπτικός: 1ος αγώνας {leg1['h']} {leg1['s']} {leg1['a']} ({leg1['d']})."
    return ''

def tier_of(cc, comp):
    """Επίπεδο κατηγορίας από τη χώρα και το όνομα του πρωταθλήματος· None αν είναι άγνωστο.
    Ονόματα με όμιλο ή περιοχή («2. Lig White Group», «Regionalliga West») βρίσκονται από την αρχή του ονόματος."""
    c = re.sub(r'\s+', ' ', (comp or '').strip().lower().replace('ü', 'u').replace('ş', 's').replace('ı', 'i'))
    T = TIERS.get((cc or '').upper()) or {}
    t = T.get(c)
    if t is None and YOUTH_RE.search(c): t = max(T.values()) + 1 if T else 9   # νέοι/Β' ομάδες: κάτω από κάθε επαγγελματική
    w = c.split(' ')
    while t is None and len(w) > 1:
        w = w[:-1]; t = T.get(' '.join(w))
    return t

# ---------- δεύτερη πηγή: βαθμολογίες και στατιστικά Agones ----------
AG = {'st': {}, 'facts': {}}
CUR = {'d': ''}
ELN = {}   # ταυτότητα ομάδας → ελληνικό όνομα (για τις λίστες αποτελεσμάτων της φόρμας, 28/12)
AGM = {}
def _nz(x):
    import unicodedata
    x = unicodedata.normalize('NFD', str(x or '')).lower()
    return re.sub(r'[^a-z0-9α-ω]+', '', ''.join(ch for ch in x if unicodedata.category(ch) != 'Mn'))

def ag_load():
    X = load(f'{WWW}/data/agextra.json', {}) or {}; S = load(f'{WWW}/data/agstats.json', {}) or {}
    AG['st'] = {_nz(k): v for k, v in (X.get('st') or {}).items()}
    F = {}
    for k, rows in (S.get('facts') or {}).items():
        d = k.split('_')[0]
        for r in rows or []:
            if r[1]: F.setdefault((d, int(r[1])), []).append(str(r[6] or ''))
    AG['facts'] = F

def _find(rows, name):
    n = _nz(name)
    for r in rows:
        if _nz(r[1]) == n: return r
    c = [r for r in rows if n and (_nz(r[1]).startswith(n) or n.startswith(_nz(r[1])))]
    return c[0] if len(c) == 1 else None

def ag_names(m, g=None):
    """Πώς γράφει ο εφεδρικός πίνακας (agextra) τις δύο ομάδες του αγώνα: [γηπεδούχος, φιλοξενούμενη], ή None αν δεν είναι σίγουρες και οι δύο.
    Μόνο ίδιο όνομα (του κουπονιού ή της σελίδας του ίδιου αγώνα) ή αρχή ονόματος που ταιριάζει σε ΜΙΑ μόνο ομάδα του πίνακα."""
    L = AG['st'].get(_nz(m.get('l')))
    if not L or not L.get('total'): return None
    T = L['total']; ex = lambda n: next((r for r in T if n and _nz(r[1]) == _nz(n)), None); o = []
    for k in ('h', 'a'):
        r = ex((g or {}).get(k)) or ex(m[k]) or (_find(T, g[k]) if g and g.get(k) else None) or _find(T, m[k])
        if not r: return None
        o.append(r[1])
    return o if o[0] != o[1] else None

def ag_rec(m, g=None):
    """Πλήρης βαθμολογία του πρωταθλήματος από το Agones (όλες οι ομάδες) σε μορφή rec του μοντέλου.
    g: τα στοιχεία της σελίδας του αγώνα (βαθμολογία και ονόματα ομάδων όπως τα γράφει το Agones)."""
    L = (g or {}).get('st') if g and (g.get('st') or {}).get('total') else AG['st'].get(_nz(m.get('l')))
    if not L or not L.get('total'): return None
    th = _find(L['total'], (g or {}).get('h') or m['h']) or _find(L['total'], m['h'])
    ta = _find(L['total'], (g or {}).get('a') or m['a']) or _find(L['total'], m['a'])
    if not th or not ta: return None
    ren = lambda nm: m['h'] if nm == th[1] else m['a'] if nm == ta[1] else nm
    rec = {'total': [{'name': ren(r[1]), 'p': r[2], 'gf': r[7], 'ga': r[8]} for r in L['total']],
           'home': {ren(r[1]): [r[4], r[5], r[6], r[7], r[8]] for r in L.get('home') or []},
           'away': {ren(r[1]): [r[4], r[5], r[6], r[7], r[8]] for r in L.get('away') or []}}
    return rec if rec['home'] and rec['away'] else None

def fs_draws(fd):
    """[Χ, αγώνες] της σεζόν για κάθε ομάδα από τις βαθμολογίες του Flashscore (27/12: αντί για το Agones, που ήταν 1-2 αγωνιστικές πίσω)."""
    st = (fd or {}).get('st') or {}; T = (fd or {}).get('teams') or []
    if len(T) != 2: return [None, None]
    out = []
    for i, t in enumerate(T):
        k = st.get('k') or ((st.get('own') or [None, None]) + [None, None])[i]
        r = next((r for r in ((load(f'{WWW}/fsd/st/{k}.json') or {}).get('total') or []) if r[2] == t[1]), None) if k else None
        out.append([r[5], r[3]] if r and r[3] else None)
    return out

def xinfo(m, g, h2hs, fd=None):
    """Στοιχεία για τον βαθμό Χ (xsys.py): ισοπαλίες των ομάδων στη σεζόν [Χ, αγώνες] και στην προϊστορία."""
    out = {k: v for k, v in zip(('htr', 'atr'), fs_draws(fd)) if v}
    h2 = list(h2hs or [])
    if not h2 and g:
        for r in g.get('h2') or []:
            mm = re.match(r'\s*(\d+)\s*-\s*(\d+)', str(r[4] or ''))
            if mm: h2.append((int(mm.group(1)), int(mm.group(2))))
        h2 = h2[:10]  # η γραμμή του τωρινού αγώνα δεν έχει σκορ, οπότε δεν μετράει
    if h2: out['h2r'] = [sum(a == b for a, b in h2), len(h2)]
    return out or None

def _comp(t):
    """«ΚΥΠΡΟΣ: 1η Κατηγορία: PHASE 1» → ('ΚΥΠΡΟΣ', '1η Κατηγορία')"""
    p = [x.strip() for x in str(t or '').split(':')]
    return (p[0], p[1]) if len(p) >= 2 else ('', p[0] if p else '')

def fd_from_ag(g, d):
    """Η σελίδα του αγώνα στο Agones (τελευταίοι αγώνες των δύο ομάδων, προϊστορία) στη μορφή που διαβάζει η ανάλυση."""
    today = datetime.fromisoformat(d)
    def conv(rows):
        out = []
        for r in rows or []:
            try: dd, mm, yy = [int(x) for x in r[0].split('/')]; day = datetime(yy, mm, dd)
            except Exception: continue
            sc = re.match(r'\s*(\d+)\s*-\s*(\d+)', r[4] or '')
            if not sc or day >= today: continue
            cc, comp = _comp(r[1])
            out.append({'ts': day.replace(tzinfo=timezone.utc).timestamp(), 'comp': comp, 'cc': cc, 'hid': _nz(r[2]), 'aid': _nz(r[3]),
                        'hg': int(sc[1]), 'ag': int(sc[2]), 'h': r[2], 'a': r[3]})
        return out
    cc, comp = _comp(g.get('lg'))
    for r in (g.get('hl') or [])[:1]:  # η πρώτη γραμμή είναι ο ίδιος ο αγώνας, με την πλήρη ονομασία της διοργάνωσης
        if r[1]: cc, comp = _comp(r[1])
    return {'bc': f'Soccer > {cc} > {comp}', 'src': 'ag',
            'hh': {'Overall': {'Last matches: H': conv(g.get('hl')), 'Last matches: A': conv(g.get('al')), 'Head-to-head matches': conv(g.get('h2'))}}}

def repick(res, lh, la):
    P = C.sb_probs(lh, la)
    cands = sorted([(0, -P[k], k) for k in ('1', '2') if P[k] >= C.SB_NEED['win']] +
                   [(1, -P[k], k) for k in ('Over 2.5', 'GG') if P[k] >= C.sb_need(k)] +
                   [(2, -P[k], k) for k in ('1Χ', 'Χ2') if P[k] >= C.SB_NEED['dc']])
    k = cands[0][2] if cands else None
    res.update(lh=round(lh, 2), la=round(la, 2), top='%d-%d' % P['top'], p={x: round(P[x], 3) for x in ('1', 'Χ', '2', 'Over 2.5', 'GG')},
               pick=k, pp=round(P[k], 3) if k else None, verdict='play' if k else 'avoid')
    return res

# αντίθετα σημεία: αν τα στατιστικά του αγώνα δείχνουν το αντίθετο από την πρόταση
_AGAINST = {'1': {'2', 'Χ2'}, '2': {'1', '1Χ'}, '1Χ': {'2'}, 'Χ2': {'1'}, 'Over 2.5': {'Under'}, 'Under 2.5': {'Over', 'Goal'}, 'GG': {'NoGoal', 'NG', 'Under'}, 'NG': {'Goal', 'Over'}}
_FOR = {'1': {'1', '1Χ'}, '2': {'2', 'Χ2'}, '1Χ': {'1', '1Χ', 'Χ'}, 'Χ2': {'2', 'Χ2', 'Χ'}, 'Over 2.5': {'Over', 'Goal'}, 'Under 2.5': {'Under', 'NoGoal'}, 'GG': {'Goal', 'Over'}, 'NG': {'NoGoal', 'NG', 'Under'}}
def facts_check(d, m, res):
    tags = [t.replace('X', 'Χ').replace(' ', '') for t in AG['facts'].get((d, int(m.get('c') or 0)), [])]
    k = res.get('pick')
    if not tags or not k: return
    sup = sum(t in _FOR.get(k, ()) for t in tags); con = sum(t in _AGAINST.get(k, ()) for t in tags)
    res['agx'] = [sup, con]
    if con >= 2 and con > sup:
        res.update(pick=None, pp=None, odd=None, tops=None, fav=None, verdict='avoid',
                   nopick='Η ανάλυση έβγαζε ' + k + ', αλλά τα στατιστικά του αγώνα δείχνουν το αντίθετο. Δεν δίνεται πρόταση.')

def load(p, d=None):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return d

def league_of(bc):
    parts = [x.strip() for x in (bc or '').split('>') if x.strip()]
    if len(parts) < 3: return None, None
    return parts[1].upper(), re.split(r'\s+-\s+', parts[-1])[0].strip()

def team_rows(lst, team_id):
    """Από τη σκοπιά της ομάδας: (ts, comp, country, gf, ga, venue H/A, αντίπαλος)."""
    out = []
    for x in lst:
        home = x['hid'] == team_id if team_id else x.get('side') == 'home'
        if team_id and x['hid'] != team_id and x['aid'] != team_id: continue
        out.append({'ts': x['ts'], 'comp': x['comp'], 'cc': (x.get('cc') or '').upper(), 'gf': x['hg'] if home else x['ag'],
                    'ga': x['ag'] if home else x['hg'], 'v': 'H' if home else 'A', 'opp': x['a'] if home else x['h'], 'oid': x['aid'] if home else x['hid']})
    return sorted(out, key=lambda r: -r['ts'])

def season(rows):
    """Αγώνες της τρέχουσας σεζόν: σταματά στο πρώτο κενό 40+ ημερών (καλοκαιρινή διακοπή)."""
    out = []
    for i, r in enumerate(rows):
        if i and rows[i - 1]['ts'] - r['ts'] > 40 * DAY: break
        out.append(r)
    return out

def form_str(rows): return ''.join('Ν' if r['gf'] > r['ga'] else 'Ι' if r['gf'] == r['ga'] else 'Η' for r in rows)

def reg_time(hh):
    """Στους αγώνες που κρίθηκαν στην παράταση ή στα πέναλτι το Flashscore γράφει το τελικό (π.χ. 1-0 για νίκη στα πέναλτι)
    και στο «et» το σκορ πριν από αυτά, π.χ. «(0:0)». Η ανάλυση μετράει το σκορ της κανονικής διάρκειας."""
    out = {}
    for bk, blk in (hh or {}).items():
        nb = {}
        for k, L in (blk or {}).items():
            nl = []
            for x in L or []:
                mm = re.match(r'\((\d+):(\d+)\)', str(x.get('et') or ''))
                nl.append(dict(x, hg=int(mm[1]), ag=int(mm[2])) if mm else x)
            nb[k] = nl
        out[bk] = nb
    return out

def analyse(m, fd, now_ts, mk=None, g=None):
    hh = reg_time(fd.get('hh') or {})
    ov = hh.get('Overall') or {}
    blocks = [k for k in ov if k.startswith('Last matches')]
    h2h = ov.get('Head-to-head matches') or []
    if len(blocks) < 2: return {'verdict': 'pending', 'why': 'το Flashscore δεν έχει φόρμα για αυτόν τον αγώνα'}
    lh_all, la_all = ov[blocks[0]], ov[blocks[1]]
    # ταυτότητες ομάδων: η ομάδα που υπάρχει σε όλους τους αγώνες της λίστας της
    def tid(lst):
        from collections import Counter
        c = Counter([x['hid'] for x in lst] + [x['aid'] for x in lst]); return c.most_common(1)[0][0] if c else None
    hid, aid = tid(lh_all), tid(la_all)
    cc, comp = league_of(fd.get('bc'))
    if not comp: return {'verdict': 'pending', 'why': 'άγνωστη διοργάνωση'}
    lg = lambda rows: [r for r in rows if r['comp'] == comp and r['cc'] == cc and r['ts'] < now_ts]
    TH, TA = team_rows(lh_all, hid), team_rows(la_all, aid)
    H, A = lg(TH), lg(TA)
    basis = None; bcc = [cc, cc]
    if len(H) < 4 or len(A) < 4 or CUP_RE.search(comp or ''):
        # κύπελλο: κάθε ομάδα κρίνεται ΠΑΝΤΑ από το πρωτάθλημά της (με διόρθωση κατηγορίας), όχι από τους λίγους αγώνες κυπέλλου
        # κύπελλο, μπαράζ, ομάδες άλλης κατηγορίας ή αρχή σεζόν: κάθε ομάδα κρίνεται από το δικό της πρωτάθλημα·
        # αν δεν έχει ούτε εκεί αγώνες, από όλους τους επίσημους αγώνες της. Μετράει ό,τι υπάρχει.
        def own(rows):
            from collections import Counter
            rr = [r for r in rows if r['ts'] < now_ts and r['ts'] > now_ts - 365 * DAY and 'friendly' not in (r['comp'] or '').lower()]
            # το πρωτάθλημα της ΤΡΕΧΟΥΣΑΣ σεζόν (μετά την καλοκαιρινή διακοπή), όχι κύπελλα: μια ομάδα που υποβιβάστηκε
            # κρίνεται από τη νέα της κατηγορία (π.χ. ΑΕΛ 2026-27 στη Super League 2, όχι στη Super League της περασμένης σεζόν)
            cur = [r for r in season(sorted(rr, key=lambda r: -r['ts'])) if not CUP_RE.search(r['comp'] or '')]
            if cur: rr = cur
            c = Counter((r['cc'], r['comp']) for r in rr)
            if not c: return [], None
            best = max(c, key=lambda k: (c[k], max(r['ts'] for r in rr if (r['cc'], r['comp']) == k)))
            return [r for r in rr if (r['cc'], r['comp']) == best], best
        (H2, kh), (A2, ka) = own(TH), own(TA)
        if (kh and kh[1] == comp) and (ka and ka[1] == comp) and len(H) >= 1 and len(A) >= 1:
            pass  # ίδιο πρωτάθλημα, απλώς λίγοι αγώνες ακόμη: μετράνε όσοι υπάρχουν
        elif H2 and A2:
            H, A = H2, A2; basis = [kh[1], ka[1]]; bcc = [kh[0], ka[0]]
        elif not H or not A:
            return {'verdict': 'pending', 'why': 'δεν υπάρχουν αγώνες των ομάδων', 'league': f'{cc}: {comp}'}
    sH, sA = season(H), season(A)
    # στοιχεία σε μορφή που περιμένει το μοντέλο SmartBet v2
    def tot(rows): return {'p': len(rows), 'gf': sum(r['gf'] for r in rows), 'ga': sum(r['ga'] for r in rows)}
    def rec3(rows):
        w = sum(r['gf'] > r['ga'] for r in rows); d = sum(r['gf'] == r['ga'] for r in rows)
        return [w, d, len(rows) - w - d, sum(r['gf'] for r in rows), sum(r['ga'] for r in rows)]
    shH, saA = [r for r in sH if r['v'] == 'H'], [r for r in sA if r['v'] == 'A']
    rec = {'total': [{'name': m['h'], **tot(sH)}, {'name': m['a'], **tot(sA)}],
           'home': {m['h']: rec3(shH)}, 'away': {m['a']: rec3(saA)}} if len(sH) >= 1 and len(sA) >= 1 else None
    f8h, f8a = H[:8], A[:8]
    hl = [r for r in H if r['v'] == 'H'][:8]; al = [r for r in A if r['v'] == 'A'][:8]
    hs = [x for x in h2h if x['ts'] < now_ts and x['ts'] > now_ts - 6 * 365 * DAY and 'Friendly' not in (x['comp'] or '')][:10]
    h2hs = [((x['hg'], x['ag']) if x['hid'] == hid else (x['ag'], x['hg'])) for x in hs]
    h2hs3 = [((x['hg'], x['ag']) if x['hid'] == hid else (x['ag'], x['hg'])) for x in hs if x['ts'] > now_ts - 3 * 365 * DAY]
    l1x = [x for x in hs if now_ts - x['ts'] < 21 * DAY]
    leg1x = None
    if l1x:
        x = l1x[0]; leg1x = {'h': m['h'] if x['hid'] == hid else m['a'], 's': f"{x['hg']}-{x['ag']}"}
    mt, neutral, lead1 = match_type(CUR['d'], m, cc, comp, leg1x)
    st = {'hf': form_str(f8h), 'af': form_str(f8a), 'hfg': [sum(r['gf'] for r in f8h), sum(r['ga'] for r in f8h)],
          'afg': [sum(r['gf'] for r in f8a), sum(r['ga'] for r in f8a)],
          'hhl': [(r['gf'], r['ga']) for r in hl], 'ahl': [(r['gf'], r['ga']) for r in al], 'h2hs': h2hs,
          'h2hs3': h2hs3, 'h2hn3': len(h2hs3)}
    res = C.sb_predict(m, st, rec, None, neutral=neutral)
    # δεύτερη πηγή: η πλήρης βαθμολογία του πρωταθλήματος (όλες οι ομάδες → σωστοί μέσοι όροι γκολ εντός/εκτός)
    agr = ag_rec(m, g) if not basis else None
    if agr:
        r2 = C.sb_predict(m, st, agr, None, neutral=neutral)
        if 'lh' in res and 'lh' in r2:
            repick(res, (res['lh'] + r2['lh']) / 2, (res['la'] + r2['la']) / 2); res['src2'] = 1
        elif 'lh' in r2: res = r2; res['src2'] = 1
    if 'lh' in res:
        M0 = C.sb_matrix(res['lh'], res['la'])
        res['p']['Over 1.5'] = round(sum(M0[i][j] for i in range(len(M0)) for j in range(len(M0)) if i + j >= 2), 3)
    if res.get('pick') and 'lh' in res:
        # πιθανότερο σκορ ΜΕΣΑ στην πρόταση (π.χ. για Over 2.5 μόνο σκορ με 3+ γκολ), ώστε να μη δείχνει 1-1 δίπλα σε Over
        M = C.sb_matrix(res['lh'], res['la']); n = len(M)
        ok = [(M[i][j], i, j) for i in range(n) for j in range(n) if C.sb_grade(res['pick'], i, j)]
        ok.sort(reverse=True)
        res['tops'] = [f'{i}-{j}' for _, i, j in ok[:3]]
    ab = fd.get('absent') or {}
    res.update({'league': f'{cc}: {comp}', 'hf': st['hf'], 'af': st['af'],
                'hhf': form_str(hl), 'aaf': form_str(al),
                'fg': [[sum(r['gf'] for r in x), sum(r['ga'] for r in x)] for x in (f8h, hl, f8a, al)],   # γκολ υπέρ-κατά: 8 τελευταίοι, εντός, 8 τελευταίοι, εκτός
                'h2h': [f"{a}-{b}" for a, b in h2hs],
                'h2hl': [{'d': time.strftime('%d/%m/%Y', time.gmtime(x['ts'])), 'h': m['h'] if x['hid'] == hid else m['a'], 'a': m['a'] if x['hid'] == hid else m['h'],
                          's': f"{x['hg']}-{x['ag']}", 'c': x['comp'] or ''} for x in hs],
                'h2hr': [sum(a > b for a, b in h2hs), sum(a == b for a, b in h2hs), sum(a < b for a, b in h2hs)],
                'out': {s: [p['n'] for p in (ab.get('out') or {}).get(s, [])] for s in ('home', 'away')},
                'doubt': {s: [p['n'] for p in (ab.get('doubt') or {}).get(s, [])] for s in ('home', 'away')},
                'season': [len(sH), len(sA)], 'mid': fd.get('mid'), 'at': fd.get('at')})
    if hid and aid and not fd.get('proxy'): ELN[hid] = m['h']; ELN[aid] = m['a']
    res['_fr'] = [[[time.strftime('%d/%m', time.gmtime(r['ts'] + 7200)), r['oid'], r['v'], r['gf'], r['ga'], r['opp']] for r in x] for x in (f8h, f8a, hl, al)]
    if basis: res['basis'] = basis
    # φάκελος για τη «Γνώμη AI» (μόνο στον server, δεν δημοσιεύεται): ωμά στοιχεία, χωρίς αποδόσεις και χωρίς το μοντέλο μας
    try:
        def drow(r): return f"{time.strftime('%d/%m/%y', time.gmtime(r['ts']))} {'εντός' if r['v'] == 'H' else 'εκτός'} με {r['opp']} {r['gf']}-{r['ga']} ({r['comp']})"
        off = lambda rows: [r for r in rows if r['ts'] < now_ts and 'friendly' not in (r['comp'] or '').lower()][:10]
        R3 = lambda x: f"Ν{x[0]}-Ι{x[1]}-Η{x[2]}, γκολ {x[3]}-{x[4]}"
        res['_ai'] = {'h': m['h'], 'a': m['a'], 't': m['t'], 'l': m.get('l', ''), 'league': f'{cc}: {comp}', 'basis': basis,
                      'hs': R3(rec3(sH)), 'as': R3(rec3(sA)), 'hh': R3(rec3(shH)), 'aa': R3(rec3(saA)),
                      'hl': [drow(r) for r in off(TH)], 'al': [drow(r) for r in off(TA)],
                      'h2h': [f"{x['d']} {x['h']} – {x['a']} {x['s']} ({x['c']})" for x in res['h2hl']],
                      'out': res['out'], 'doubt': res['doubt']}
    except Exception as e:
        print('dossier', m.get('c'), e)
    # πρώτος αγώνας ζευγαριού (μπαράζ/κύπελλο με δύο αγώνες): μεταξύ τους αγώνας τις τελευταίες 21 μέρες
    l1 = [x for x in hs if now_ts - x['ts'] < 21 * DAY]
    if l1:
        x = l1[0]; res['leg1'] = {'d': time.strftime('%d/%m', time.gmtime(x['ts'])), 'h': m['h'] if x['hid'] == hid else m['a'],
                                   'a': m['a'] if x['hid'] == hid else m['h'], 's': f"{x['hg']}-{x['ag']}"}
    fmt = cup_format(cc, comp, res.get('leg1'))
    if fmt is not None:
        res['cup'] = 1
        if fmt: res['fmt'] = fmt
        if isinstance(res.get('_ai'), dict): res['_ai'].update(cup=1, **({'fmt': fmt} if fmt else {}))
    if basis and basis[0] != basis[1] and 'lh' in res:
        # ομάδες διαφορετικής κατηγορίας: η ομάδα της μεγάλης κατηγορίας είναι αυτή που το πρωτάθλημά της δίνει το όνομα στο μπαράζ
        top = 'h' if basis[0] == comp else 'a' if basis[1] == comp else None
        gap = 1
        if not top:
            # κύπελλο / Trophy: ποια ομάδα είναι σε μεγαλύτερη κατηγορία, από τον πίνακα κατηγοριών
            th, ta = tier_of(bcc[0], basis[0]), tier_of(bcc[1], basis[1])
            if th and ta and th != ta:
                top = 'h' if th < ta else 'a'; gap = min(abs(th - ta), 2)
            elif th and ta and th == ta:
                top, gap = None, 0   # ίδιο επίπεδο (π.χ. δύο τοπικά πρωταθλήματα): συγκρίνονται κανονικά
            else:
                res.update(pick=None, pp=None, odd=None, verdict='avoid', tops=None, fav=None,
                           nopick=f'Κύπελλο ανάμεσα σε {basis[0]} και {basis[1]}: δεν ξέρουμε ποια κατηγορία είναι μεγαλύτερη, οπότε δεν δίνεται πρόταση.')
                res.update(mt=mt, ls={})   # άγνωστη κατηγορία: τα ποσοστά δεν είναι αξιόπιστα, ούτε στις λίστες
                if neutral: res['nt'] = 1
                return res
        # διόρθωση κατηγορίας: τα γκολ της μικρής κατηγορίας μετράνε λιγότερο απέναντι σε ομάδα της μεγάλης
        lh, la = res['lh'], res['la']
        up, dn = TIER_UP ** gap, TIER_DOWN ** gap
        if top == 'h': lh, la = lh * up, la * dn
        elif top == 'a': lh, la = lh * dn, la * up
        P = C.sb_probs(lh, la); M = C.sb_matrix(lh, la); n = len(M)
        P['Over 1.5'] = sum(M[i][j] for i in range(n) for j in range(n) if i + j >= 2)
        cands = sorted([(0, -P[k], k) for k in ('1', '2') if P[k] >= C.SB_NEED['win']] +
                       [(1, -P[k], k) for k in ('Over 2.5', 'GG') if P[k] >= C.sb_need(k)] +
                       [(2, -P[k], k) for k in ('1Χ', 'Χ2') if P[k] >= C.SB_NEED['dc']])
        k = cands[0][2] if cands else None
        res.update(lh=round(lh, 2), la=round(la, 2), top='%d-%d' % P['top'], fav=None,
                   p={x: round(P[x], 3) for x in ('1', 'Χ', '2', 'Over 2.5', 'GG', 'Over 1.5')},
                   tier=(m['h'] if top == 'h' else m['a'] if top == 'a' else None), tgap=gap, odd=None, pick=k, pp=round(P[k], 3) if k else None,
                   verdict='avoid' if not k else 'play',
                   tops=[f'{i}-{j}' for _, i, j in sorted(((M[i][j], i, j) for i in range(n) for j in range(n) if C.sb_grade(k, i, j)), reverse=True)[:3]] if k else None)
    if res.get('tier') and isinstance(res.get('_ai'), dict): res['_ai'].update(tier=res['tier'], tgap=res.get('tgap', 1))
    # τύπος αγώνα: τελικός (λιγότερα γκολ) / ρεβάνς με μεγάλο προβάδισμα (η ομάδα που προηγείται κλείνεται)
    res['mt'] = mt
    if neutral: res['nt'] = 1
    if lead1: res['lead1'] = list(lead1)
    fac = FINAL_G if mt == 'final' else LEAD2_G if (mt == 'leg2' and lead1 and abs(lead1[0] - lead1[1]) >= 2) else 1
    if fac != 1 and 'lh' in res:
        lh, la = res['lh'] * fac, res['la'] * fac
        P = C.sb_probs(lh, la); M = C.sb_matrix(lh, la); n = len(M)
        P['Over 1.5'] = sum(M[i][j] for i in range(n) for j in range(n) if i + j >= 2)
        cands = sorted([(0, -P[k], k) for k in ('1', '2') if P[k] >= C.SB_NEED['win']] +
                       [(1, -P[k], k) for k in ('Over 2.5', 'GG') if P[k] >= C.sb_need(k) and mt != 'leg2'] +
                       [(2, -P[k], k) for k in ('1Χ', 'Χ2') if P[k] >= C.SB_NEED['dc']])
        k = cands[0][2] if cands else None
        res.update(lh=round(lh, 2), la=round(la, 2), top='%d-%d' % P['top'], fav=None,
                   p={x: round(P[x], 3) for x in ('1', 'Χ', '2', 'Over 2.5', 'GG', 'Over 1.5')}, odd=None,
                   pick=k, pp=round(P[k], 3) if k else None, verdict='avoid' if not k else 'play',
                   tops=[f'{i}-{j}' for _, i, j in sorted(((M[i][j], i, j) for i in range(n) for j in range(n) if C.sb_grade(k, i, j)), reverse=True)[:3]] if k else None)
    if isinstance(res.get('_ai'), dict): res['_ai'].update(mt=mt, **({'neutral': 1} if neutral else {}), **({'lead1': list(lead1)} if lead1 else {}))
    try:
        import xg; xg.adjust(res, fd, C)   # xG στο Over/Under και στο Γκολ-Γκολ, όπου υπάρχει και για τις δύο ομάδες (27/12)
    except Exception as e: print('xg', m.get('c'), e)
    mix(m, mk, res, mt, lead1)
    if h2h_over(h2hs): res['h2o'] = 1
    try:
        xd = xinfo(m, g, h2hs, fd)
        if xd: res['xd'] = xd
    except Exception as e:
        print('xinfo', m.get('c'), e)
    lines_of(m, mk, res)
    facts_check(CUR['d'], m, res)   # αν τα στατιστικά δείχνουν το αντίθετο: καμία ✅ (nopick)
    lines_of(m, mk, res)
    return res

# ---------- Τελική πιθανότητα: 65% αποδόσεις ΟΠΑΠ + 35% η ανάλυση (23/12) ----------
# Δοκιμή σε 31.447 αγώνες (19 πρωταθλήματα, 2019-2026, και 2.315 φετινούς): οι αποδόσεις μόνες είναι η πιο ακριβής
# εκτίμηση, η ανάλυση μόνη η λιγότερο· ο συνδυασμός 65/35 έβγαλε τις περισσότερες σωστές προτάσεις (≈69-71% έναντι 61-64%).
# Φόρμα, γκολ υπέρ/κατά, εντός/εκτός και προϊστορία μετράνε μέσα στην ανάλυση (και για τις δύο ομάδες)· δεν υπάρχει πια
# κανόνας «καλή φόρμα → νίκη». Χωρίς αποδόσεις (π.χ. εκτός κουπονιού) μένει μόνο η ανάλυση.
W_MKT = 0.65
def market_q(m, mk):
    q = {}
    o = m.get('o') or []
    if len(o) == 3 and all(x and x > 1 for x in o):
        s = sum(1 / x for x in o); q1, qx, q2 = (1 / x / s for x in o)
        q.update({'1': q1, 'Χ': qx, '2': q2, '1Χ': q1 + qx, 'Χ2': qx + q2})
    for key, k in (('ou', 'Over 2.5'), ('gg', 'GG')):
        v = (mk or {}).get(key)
        if v and len(v) == 2 and all(x and x > 1 for x in v):
            q[k] = (1 / v[0]) / (1 / v[0] + 1 / v[1])
    return q

def odd_est(m, mk, k):
    """Απόδοση επιλογής· αν λείπει η διπλή ευκαιρία, εκτίμηση από το 1Χ2 του κουπονιού (μόνο για τον έλεγχο του 1.30)."""
    o = C.sb_odd_of(m, mk, k)
    if o or k not in ('1Χ', 'Χ2'): return o
    x = m.get('o') or []
    if len(x) == 3 and all(v and v > 1 for v in x):
        a, b = (x[0], x[1]) if k == '1Χ' else (x[1], x[2])
        return round(1 / (1 / a + 1 / b), 2)
    return None

def h2h_over(h2hs):
    """⭐ στο Over 2.5: 2+ προηγούμενες αναμετρήσεις (οι 6 πιο πρόσφατες) και Over στο 60%+ από αυτές."""
    h = list(h2hs or [])[:6]
    return len(h) >= 2 and sum(a + b >= 3 for a, b in h) / len(h) >= 0.6

def mix(m, mk, res, mt, lead1):
    if res.get('verdict') == 'pending' or not res.get('p') or res.get('nopick'): return
    Q = market_q(m, mk)
    if not Q: return
    P0 = dict(res['p']); P0['1Χ'] = P0['1'] + P0['Χ']; P0['Χ2'] = P0['Χ'] + P0['2']
    P = {k: (W_MKT * Q[k] + (1 - W_MKT) * P0[k]) if k in Q else P0[k] for k in P0}
    res['pa'] = {k: res['p'][k] for k in ('1', 'Χ', '2', 'Over 2.5', 'GG') if k in res['p']}   # η ανάλυση μόνη (για τον έλεγχο)
    res['p'] = {k: round(P[k], 3) for k in ('1', 'Χ', '2', 'Over 2.5', 'GG', 'Over 1.5') if k in P}
    res['mix'] = 1

# ---------- Οι 4 γραμμές κάθε αγώνα (23/12) ----------
# Νίκη, Διπλή, Over/Under 2.5, Γκολ-Γκολ: για κάθε είδος η πιο πιθανή επιλογή, με την πιθανότητα και την απόδοση ΟΠΑΠ.
# ✅ (ok=1) όταν περνά το όριο (νίκη 66%, διπλή 80%, Over 62%, Under 68%, Γκολ-Γκολ 66%, από 28/12) και την ελάχιστη απόδοση·
# αλλιώς 🟡. 🛡️ (6ο πεδίο) στη διπλή: 80%+ με απόδοση 1.10-1.29. Από εδώ βγαίνουν ΟΛΑ: φύλλο, λίστες, προτάσεις, δελτίο, ειδοποίηση.
# L[x] = [επιλογή, πιθανότητα, απόδοση ΟΠΑΠ ή None, ok, απόδοση για τον έλεγχο του 1.30 (εκτίμηση αν λείπει η διπλή), 🛡️]
LN = {'w': 0.66, 'd': 0.80, 'o': 0.62, 'g': 0.66}
LN_UNDER = 0.68   # το Under θέλει περισσότερο από το Over (28/12)
LN_ODD = {'w': 1.20, 'd': 1.30, 'o': 1.30, 'g': 1.30}   # ελάχιστη απόδοση για ✅ (νίκη 1.20 από 23/12, τα άλλα 1.30)
LN_ORDER = {'w': 0, 'o': 1, 'g': 1, 'd': 2}   # σειρά για την «κύρια» πρόταση (δελτίο/ειδοποίηση): νίκη, γκολ, διπλή
def gg_over(o, g):
    """Πιθανότητα Γκολ-Γκολ ΚΑΙ Over 2.5 από τις δύο μόνες τους: GG μείον το 1-1 (Poisson με τα ίδια Over και GG)."""
    lo, hi = .1, 8
    for _ in range(40):
        T = (lo + hi) / 2
        if 1 - math.exp(-T) * (1 + T + T * T / 2) < o: lo = T
        else: hi = T
    a, b = .02, T / 2; f = lambda x: (1 - math.exp(-x)) * (1 - math.exp(x - T)); x = b
    if f(b) > g:
        for _ in range(40):
            x = (a + b) / 2
            if f(x) < g: a = x
            else: b = x
    return max(0, min(o, g, g - math.exp(-T) * x * (T - x)))

def extra_of(P, L, mk, ok):
    """Χωριστές λίστες στα Γκολ (01/01), όχι ✅: o15 = Over 1.5 με 75%+ και απόδοση ΟΠΑΠ 1.20+ · go = Γκολ-Γκολ & Over 2.5 όταν έχουν και τα δύο 62%+.
    {o15: [πιθανότητα, απόδοση], go: [πιθανότητα]} · Over 1.5: 65% απόδοση ΟΠΑΠ + 35% ανάλυση, όπως τα άλλα."""
    ex = {}; u = (mk or {}).get('ou15') or []
    if not ok: return ex
    if len(u) == 2 and all(u) and P.get('Over 1.5') is not None:
        p = .65 * (1 / u[0]) / (1 / u[0] + 1 / u[1]) + .35 * P['Over 1.5']
        if round(p * 100) >= 75 and u[0] >= 1.20: ex['o15'] = [round(p, 3), u[0]]
    o, g = L.get('o'), L.get('g')
    if o and g and o[0] == 'Over 2.5' and g[0] == 'GG' and round(o[1] * 100) >= 62 and round(g[1] * 100) >= 62: ex['go'] = [round(gg_over(o[1], g[1]), 3)]
    return ex

def lines_of(m, mk, res):
    P = res.get('p') or {}
    for x in ('L', 'sg', 'ls', 'gm', 'w5', 'ex'): res.pop(x, None)
    if res.get('verdict') == 'pending' or not all(k in P for k in ('1', 'Χ', '2')):
        res.update(pick=None, pp=None, odd=None, tops=None, fav=None, verdict=res.get('verdict') if res.get('verdict') == 'pending' else 'avoid'); return
    lead = res.get('lead1')
    # γκολ: ✅ μόνο με 6+ αγώνες σεζόν κάθε ομάδας, όχι σε ρεβάνς με 2+ γκολ διαφορά
    goals_ok = min(res.get('season') or [0, 0]) >= LIST_MIN and not (res.get('mt') == 'leg2' and lead and abs(lead[0] - lead[1]) >= 2)
    L = {}
    def put(key, k, p, oc=None):
        o = C.sb_odd_of(m, mk, k); oc = o if oc is None else oc
        pc = round(p * 100)   # όπως φαίνεται στην εφαρμογή (π.χ. 79,9% = 80%)
        ok = pc >= round((LN_UNDER if k == 'Under 2.5' else LN[key]) * 100) and bool(oc) and oc >= LN_ODD[key] and not res.get('nopick') and (goals_ok or key in ('w', 'd'))
        L[key] = [k, round(p, 3), o, 1 if ok else 0, oc, 1 if key == 'd' and pc >= 80 and oc and 1.10 <= oc < 1.30 else 0]
    k = '1' if P['1'] >= P['2'] else '2'; put('w', k, P[k])
    p1x, px2 = P['1'] + P['Χ'], P['Χ'] + P['2']
    k = '1Χ' if p1x >= px2 else 'Χ2'; put('d', k, max(p1x, px2), C.sb_odd_of(m, mk, k) or odd_est(m, mk, k))
    if P.get('Over 2.5') is not None:
        po = P['Over 2.5']; put('o', 'Over 2.5' if po >= 0.5 else 'Under 2.5', max(po, 1 - po))
    if P.get('GG') is not None:
        pg = P['GG']; put('g', 'GG' if pg >= 0.5 else 'NG', max(pg, 1 - pg))
    res['L'] = {x: v[:4] + ([1] if v[5] else []) for x, v in L.items()}
    v = L.get('g')   # 🟡 «Πιθανά» στην καρτέλα Γκολ-Γκολ (24/12): 62-65%, οι ίδιοι άλλοι όροι με το ✅· δεν είναι πρόταση
    if v and 62 <= round(v[1] * 100) < 66 and v[4] and v[4] >= LN_ODD['g'] and goals_ok and not res.get('nopick'): res['gm'] = 1
    v = L['w']   # «Νίκες από 1.50» (28/12): 1 ή 2 με 55%+ και απόδοση ΟΠΑΠ 1.50+, όχι ✅· χωριστή λίστα και χωριστός απολογισμός
    if not v[3] and round(v[1] * 100) >= 55 and v[2] and v[2] >= 1.50 and not res.get('nopick'): res['w5'] = 1
    ex = extra_of(P, L, mk, goals_ok and not res.get('nopick'))
    if ex: res['ex'] = ex
    c = sorted((LN_ORDER[x], -v[1], x) for x, v in L.items() if v[3])
    if c:
        v = L[c[0][2]]
        res.update(pick=v[0], pp=v[1], odd=v[2], verdict='play', fav=None)
        if 'lh' in res:
            M = C.sb_matrix(res['lh'], res['la']); n = len(M)
            res['tops'] = [f'{i}-{j}' for _, i, j in sorted(((M[i][j], i, j) for i in range(n) for j in range(n) if C.sb_grade(v[0], i, j)), reverse=True)[:3]]
    else: res.update(pick=None, pp=None, odd=None, tops=None, fav=None, verdict='avoid')
    d = L['d']
    if d[5]: res['sg'] = [d[0], d[1], d[4]]   # 🛡️ (για τα Χ/παλιό αρχείο)
    ls = {kk: [L[x][1], L[x][2]] for x, kk, k in (('o', 'o', 'Over 2.5'), ('g', 'gg', 'GG')) if x in L and L[x][3] and L[x][0] == k}
    if ls: res['ls'] = ls

def coupons_merged(B):
    """Κουπόνι ανά μέρα από το ενιαίο cpl.json (ΟΠΑΠ + Agones + bundle)."""
    import cplmerge
    try: cplmerge.build()
    except Exception as e: print('cpl', e)
    return cplmerge.coupons()[0]

def markets_merged():
    import cplmerge
    return cplmerge.coupons()[1]

ARCH = f'{WWW}/data/arch.json'

def archive(d, c, R, M, now, MK=None):
    """Απολογισμός: κρατά την πρόταση κάθε αγώνα όπως ήταν στην έναρξη και το τελικό σκορ (60 μέρες).
    Κρατά και ό,τι χρειάζονται οι λίστες της εφαρμογής για να δείχνουν τον αγώνα «κλειδωμένο» μετά τη σέντρα:
    πιθανότητες (P) και αποδόσεις ΟΠΑΠ (mo, mk) της στιγμής πριν την έναρξη."""
    A = load(ARCH, {}) or {}
    day = A.setdefault(d, {})
    LJ = load(f'{WWW}/live.json', {}) or {}
    live = {r['id']: r for r in (LJ.get('days') or {}).get(d, [])}
    agl = (LJ.get('ag') or {}).get(d) or {}
    for m in c.get('matches') or []:
        k = str(m['c']); a = R.get(k) or {}; xc = str(m.get('xc') or '')
        if xc in day:   # πήρε κωδικό: η πρόταση και το σκορ περνάνε στον κωδικό, ο παλιός αριθμός φεύγει (μία φορά στον απολογισμό)
            z = day.pop(xc)
            if not (day.get(k) or {}).get('L'): day[k] = {**z, **{f: v for f, v in (day.get(k) or {}).items() if f in ('s', 'agu')}, 'x': 0}
            elif z.get('s') and not day[k].get('s'): day[k]['s'] = z['s']
        e = day.get(k) or {}
        ko = datetime.fromisoformat(f"{d}T{m['t']}:00+02:00")
        if now < ko and (a.get('pick') or a.get('ls') or a.get('p')):   # πριν την έναρξη ενημερώνεται, μετά μένει όπως ήταν
            e.clear()
            e.update(h=m['h'], a=m['a'], t=m['t'], l=m.get('l', ''), x=1 if m.get('xo') else 0)
            if m.get('kc'): e['kc'] = m['kc']   # κωδικός από το Agones
            if a.get('pick'): e.update(k=a['pick'], p=a.get('pp'), o=a.get('odd'), v=a.get('verdict'))
            if a.get('sg'): e['sg'] = a['sg']   # 🛡️ (διπλή ευκαιρία 80%+, απόδοση 1.10-1.29)
            if a.get('L'): e['L'] = a['L']   # οι 4 γραμμές, κλειδωμένες στη σέντρα
            if a.get('h2o'): e['h2o'] = 1
            if a.get('lk'): e['lk'] = a['lk']   # πότε κλείδωσε η πρόταση
            if a.get('w5'): e['w5'] = 1   # «Νίκες από 1.50»
            if a.get('ex'): e['ex'] = a['ex']   # Over 1.5 και Γκολ-Γκολ & Over
            if a.get('gm'): e['gm'] = 1   # 🟡 «Πιθανό» Γκολ-Γκολ στη σέντρα: για να μετρηθεί πώς πήγαν
            if a.get('ls'): e['ls'] = a['ls']   # λίστες Over 2.5 / Γκολ-Γκολ (από τις ✅ γραμμές)
            if a.get('p'): e['P'] = a['p']
            if a.get('nt'): e['nt'] = 1
            if m.get('o'): e['mo'] = m['o']
            q = {kk: v for kk, v in ((MK or {}).get(k) or {}).items() if kk in ('dc', 'ou', 'ou15', 'gg')}
            if q: e['mk'] = q
        elif now < ko and e: e.clear()
        r = live.get(M.get(f"{d}|{m['c']}")) or agl.get(a.get('agu') or e.get('agu') or '')
        if a.get('agu') and e: e['agu'] = a['agu']
        if e and r and r.get('st') == 'fin' and r.get('hg') is not None: e['s'] = [r['hg'], r['ag']]; e.pop('off', None)
        q = (((LJ.get('cp') or {}).get(d) or {}).get(k)) or {}
        off = next((x.get('st') for x in (q, r or {}) if x.get('st') in ('post', 'canc', 'abn')), None)
        if e and off and 's' not in e: e['off'] = off   # αναβολή / ακύρωση / διακοπή: δεν μετράει στον απολογισμό
        if e: day[k] = e
        elif k in day and now < ko: del day[k]
    keep = (now + timedelta(hours=2) - timedelta(days=60)).date().isoformat()
    try:   # τελικά σκορ για τη «Γνώμη AI» (ο Απολογισμός του AI)
        AI = (load(f'{WWW}/data/ai.json', {}) or {}).get(d) or {}
        AI = {**AI, **{str(e['c']): 1 for e in ((load(f'{WWW}/data/aifav.json', {}) or {}).get(d) or {}).get('play') or []}}
        if AI:
            AR = load(f'{WWW}/data/ai_res.json', {}) or {}; ad = AR.setdefault(d, {})
            for m in c.get('matches') or []:
                k = str(m['c'])
                if k not in AI or k in ad: continue
                a = R.get(k) or {}
                r = live.get(M.get(f"{d}|{m['c']}")) or agl.get(a.get('agu') or '')
                if r and r.get('st') == 'fin' and r.get('hg') is not None: ad[k] = [r['hg'], r['ag']]
            AR = {k: v for k, v in AR.items() if k >= keep and v}
            json.dump(AR, open(f'{WWW}/data/ai_res.json.tmp', 'w', encoding='utf-8'), separators=(',', ':')); os.replace(f'{WWW}/data/ai_res.json.tmp', f'{WWW}/data/ai_res.json')
    except Exception as e: print('ai_res', e)
    A = {k: v for k, v in A.items() if k >= keep and v}
    json.dump(A, open(ARCH + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(ARCH + '.tmp', ARCH)

def shadow_day(d, c, MK, R, ath):
    """Κρυφή δοκιμή Over / Γκολ-Γκολ (shadow.py, 28/12): μόνο καταγραφή, δεν πειράζει τίποτα άλλο."""
    try:
        import shadow, cplmerge
        now = ath.replace(tzinfo=None); G = shadow.load()
        shadow.step(d, c.get('matches') or [], MK, R, (load(cplmerge.ODDS0, {}) or {}).get(d) or {}, (load(ARCH, {}) or {}).get(d) or {}, now, cplmerge.lock_at, G); shadow.save(G, now)
    except Exception as e: print('g2', d, e)

def stkey(k):
    """Κλειδί πίνακα ανά περιεχόμενο: αγώνες του ίδιου πρωταθλήματος μοιράζονται τον ίδιο πίνακα στο data/fst.json."""
    if not k.startswith('m_'): return k
    t = load(f'{WWW}/fsd/st/{k}.json') or {}
    import hashlib
    return 'p_' + hashlib.sha1(json.dumps([t.get('total'), t.get('home'), t.get('away')]).encode()).hexdigest()[:12]

def moved(o0, o1):
    """Άλλαξε πολύ το 1-Χ-2 (27/12): 8+ μονάδες πιθανότητας σε κάποιο σημείο, ή άλλαξε το φαβορί με 5+."""
    if not (o0 and o1 and len(o0) == len(o1) == 3 and all(o0) and all(o1)): return False
    q = [[1 / x / sum(1 / y for y in o) for x in o] for o in (o0, o1)]; df = max(abs(a - b) for a, b in zip(*q))
    return df >= .08 or (df >= .05 and q[0].index(max(q[0])) != q[1].index(max(q[1])))

LKF = ('p', 'pa', 'mix', 'L', 'sg', 'ls', 'gm', 'w5', 'ex', 'pick', 'pp', 'odd', 'tops', 'fav', 'verdict', 'nopick', 'lh', 'la', 'top', 'h2o', 'lead1', 'mt', 'season')
def lock(d, c, R, bad, ath):
    """Κλείδωμα προτάσεων (24/12): μετά την ώρα του (cplmerge.lock_at) ο αγώνας κρατά ποσοστά, γραμμές και ✅ όπως ήταν στον τελευταίο υπολογισμό πριν.
    Αλλάζουν μόνο η απόδοση (από το κουπόνι) και οι πληροφορίες (απουσίες, φόρμα). Αγώνας που μπήκε αργότερα κλειδώνει στην πρώτη του ανάλυση.
    Εξαίρεση: αν βρεθεί ότι τα στοιχεία ήταν άλλου αγώνα (bad), ξαναβγαίνει."""
    import cplmerge
    prev = (load(f'{WWW}/data/sb_{d}.json', {}) or {}).get('m') or {}; now = ath.replace(tzinfo=None); Z0 = (load(cplmerge.ODDS0, {}) or {}).get(d) or {}
    for m in c.get('matches') or []:
        k = str(m['c']); at = cplmerge.lock_at(d, m['t'])
        if now < at or k in bad: continue
        # αν υπάρχει και με τον παλιό αριθμό (πριν πάρει κωδικό), μένει η πρόταση που κλείδωσε πρώτη
        P = [q for q in (prev.get(k), prev.get(str(m.get('xc') or ''))) if q]; PL = sorted((q for q in P if q.get('L')), key=lambda q: q.get('lk') or '9')
        p = (PL or P or [{}])[0]; r = R.get(k) or {}
        ko = f"{d}T{m['t']}"
        if now.strftime('%Y-%m-%dT%H:%M') >= ko and (not p.get('L') or (p.get('lk') or '') > ko):   # πρώτη ανάλυση μετά τη σέντρα (25/12): δεν δίνεται πρόταση για αγώνα που παίζεται ήδη
            for f in ('ls', 'gm', 'sg', 'w5', 'ex'): r.pop(f, None)
            for v in (r.get('L') or {}).values():
                if len(v) > 3: v[3:] = [0] * len(v[3:])
            if r.get('L'): r.update(pick=None, pp=None, odd=None, tops=None, fav=None, verdict='avoid', nopick='Μπήκε στον ΟΠΑΠ αφού είχε αρχίσει. Δεν δίνεται πρόταση.', lk=p.get('lk') or now.strftime('%Y-%m-%dT%H:%M'))
            continue
        if p.get('L') and p.get('p'):
            if not r.get('L') and r.get('verdict') == 'pending': R[k] = r = dict(p)
            for f in LKF:
                r.pop(f, None)
                if f in p: r[f] = p[f]
            r['lk'] = p.get('lk') or at.strftime('%Y-%m-%dT%H:%M'); r['ol'] = p.get('ol') or (Z0.get(k) or {}).get('o') or m.get('o') or []   # το 1-Χ-2 όταν κλείδωσε
            if now.strftime('%Y-%m-%dT%H:%M') < ko and moved(r['ol'], m.get('o')): r['mv'] = 1
        elif r.get('L'): r['lk'] = now.strftime('%Y-%m-%dT%H:%M'); r['ol'] = m.get('o') or []

ELNF = '/var/lib/smartbet/elnames.json'
def names_seed():
    """Ελληνικά ονόματα ομάδων ανά ταυτότητα: όσα έχουμε μάθει, οι ομάδες που ακολουθούμε και (την πρώτη φορά) οι αγώνες των προηγούμενων ημερών."""
    E = load(ELNF)
    if E: return E
    E = {v['id']: v['n'] for v in ((load(f'{WWW}/data/fx.json', {}) or {}).get('teams') or {}).values() if v.get('id') and v.get('n')}
    for d, day in (load(ARCH, {}) or {}).items():
        S = (load(f'{WWW}/data/sb_{d}.json', {}) or {}).get('m') or {}
        for c, e in day.items():
            fd = load(f"{WWW}/fsd/{(S.get(c) or {}).get('mid')}.json") or {}; T = fd.get('teams') or []
            if len(T) == 2 and not fd.get('proxy') and e.get('h'): E[T[0][1]] = e['h']; E[T[1][1]] = e['a']
    return E

def save_fr(FR):
    """data/fr_<D>.json: οι αγώνες της φόρμας (8 τελευταίοι, εντός, εκτός) για την καρτέλα Φόρμα. Αντίπαλος που δεν ξέρουμε στα ελληνικά μένει κενός."""
    json.dump(ELN, open(ELNF + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(ELNF + '.tmp', ELNF)
    gr = lambda i, o: ELN.get(i) or (o if re.search('[Α-Ωα-ω]', o or '') else '')
    for d, day in FR.items():
        p = f'{WWW}/data/fr_{d}.json'; o = {c: [[[r[0], gr(r[1], r[5]), 1 if r[2] == 'H' else 0, r[3], r[4]] for r in x] for x in v] for c, v in day.items()}
        json.dump(o, open(p + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(p + '.tmp', p)

def run(now=None):
    B = (load(f'{WWW}/data/bundle.json', {}) or {}).get('docs') or {}
    M = load(f'{WWW}/fsd/map.json', {}) or {}
    MX = dict(M)   # για τα στοιχεία μόνο (όχι για σκορ): και οι αγώνες που λείπουν από το πρόγραμμα του Flashscore
    for k, v in (load(f'{WWW}/fsd/proxy.json', {}) or {}).items():
        if v.get('mid') and k not in MX: MX[k] = v['mid']
    now = now or datetime.now(timezone.utc)
    ath = now + timedelta(hours=2)
    out = {}
    CP = coupons_merged(B)
    MKS = markets_merged()
    ag_load()
    global AGM, CUPI; AGM = load(f'{WWW}/data/agmatch.json', {}) or {}
    CUPI = load(f'{WWW}/data/cupinfo.json', {}) or {}
    yd = (ath.date() - timedelta(days=1)).isoformat()
    if CP.get(yd):  # χθεσινοί αγώνες που τελείωσαν μετά τα μεσάνυχτα
        try: archive(yd, CP[yd], (load(f'{WWW}/data/sb_{yd}.json', {}) or {}).get('m') or {}, M, now)
        except Exception as e: print('arch', e)
        shadow_day(yd, CP[yd], {}, {}, ath)
    FKEYS = set(); FR = {}; ELN.update(names_seed())
    for i in range(DAYS):  # σήμερα και οι 6 επόμενες μέρες: όλο το κουπόνι του ΟΠΑΠ (βγαίνει έως και μία εβδομάδα μπροστά)
        d = (ath.date() + timedelta(days=i)).isoformat()
        c = CP.get(d)
        if not c: continue
        MK = (MKS.get(d) or {}).get('m') or (B.get(f'markets/{d}') or {}).get('m') or {}
        R = {}; CUR['d'] = d; WRONG = set()
        for m in c.get('matches') or []:
            # σειρά πηγών: 1) ο ίδιος ο αγώνας στο Flashscore 2) η σελίδα του ίδιου αγώνα στο Agones
            # 3) άλλος αγώνας των ίδιων ομάδων στο Flashscore (μόνο φόρμα/προϊστορία)
            g = ((AGM.get('days') or {}).get(d) or {}).get(str(m['c']))
            mid = M.get(f"{d}|{m['c']}") or (None if g else MX.get(f"{d}|{m['c']}"))
            fd = load(f'{WWW}/fsd/{mid}.json') if mid else None
            ko = datetime.fromisoformat(f"{d}T{m['t']}:00+02:00").timestamp()
            # σημάδι «αντικαταστάτης» που έμεινε κατά λάθος (25/12: η αναζήτηση έτρεξε στις 00:00, πριν μπει η νέα μέρα στο πρόγραμμα): αν η σελίδα
            # είναι της ίδιας μέρας με τις ίδιες ομάδες, είναι ο ίδιος ο αγώνας → έχει κανονικά ομάδες (id) και βαθμολογία
            stale = bool(fd and fd.get('proxy') and not G.check({**fd, 'proxy': 0}, d, m))
            if stale: fd = {**fd, 'proxy': 0}
            bad = G.check(fd, d, m) if fd else None
            if bad:   # η σελίδα Flashscore είναι άλλου αγώνα (άλλη μέρα ή άλλες ομάδες): ποτέ ανάλυση με ξένα στοιχεία
                fd = None; mid = None; WRONG.add(str(m['c']))
                if not g: R[str(m['c'])] = {'verdict': 'pending', 'why': 'τα στοιχεία Flashscore ξαναψάχνονται'}
            if fd:
                R[str(m['c'])] = analyse(m, fd, ko, MK.get(str(m['c'])), g)
                if fd.get('proxy') or stale: R[str(m['c'])].pop('out', None); R[str(m['c'])].pop('doubt', None)   # απουσίες άλλου αγώνα: δεν ισχύουν
                st = fd.get('st') or {}; rr = R[str(m['c'])]
                if not fd.get('proxy') and len(fd.get('teams') or []) == 2:
                    rr['tids'] = [t[1] for t in fd['teams']]
                    if st.get('k'): rr['stk'] = stkey(st['k']); FKEYS.add(st['k'])
                    elif st.get('own'): rr['own'] = st['own']; FKEYS.update(k for k in st['own'] if k)
            elif g:  # δεν υπάρχει στο Flashscore: ανάλυση από τη σελίδα του αγώνα στο Agones (+ βαθμολογία του)
                r = analyse(m, fd_from_ag(g, d), ko, MK.get(str(m['c'])), g)
                r['src'] = 'ag'; r.pop('out', None); r.pop('doubt', None); R[str(m['c'])] = r
            elif str(m['c']) in R: pass
            else:
                R[str(m['c'])] = {'verdict': 'pending', 'why': 'δεν υπάρχει στο Flashscore' if not mid else ('άρχισε πριν μαζευτούν στοιχεία' if ko <= now.timestamp() else 'τα στοιχεία Flashscore μαζεύονται τώρα')}
            an = ag_names(m, g)
            if an: R[str(m['c'])]['agn'] = an
            if g and g.get('u'): R[str(m['c'])]['agu'] = g['u']   # για ζωντανό σκορ από το Agones
        try: lock(d, c, R, WRONG, ath)
        except Exception as e: print('lock', d, e)
        DOS = {k: v.pop('_ai') for k, v in R.items() if isinstance(v, dict) and '_ai' in v}
        try:
            json.dump(DOS, open(f'/var/lib/smartbet/dos_{d}.json.tmp', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
            os.replace(f'/var/lib/smartbet/dos_{d}.json.tmp', f'/var/lib/smartbet/dos_{d}.json')
        except Exception as e: print('dos', e)
        FR[d] = {k: v.pop('_fr') for k, v in R.items() if isinstance(v, dict) and '_fr' in v}
        archive(d, c, R, M, now, MK)
        shadow_day(d, c, MK, R, ath)
        doc = {'date': d, 'updated': ath.strftime('%Y-%m-%dT%H:%M'), 'm': R}
        p = f'{WWW}/data/sb_{d}.json'
        json.dump(doc, open(p + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(p + '.tmp', p)
        out[d] = {k: sum(1 for v in R.values() if v.get('verdict') == k) for k in ('play', 'low', 'avoid', 'pending')}
    try: save_fr(FR)
    except Exception as e: print('fr', e)
    try:   # βαθμολογίες Flashscore που χρειάζονται οι αγώνες των 7 ημερών, σε ένα αρχείο για την εφαρμογή
        FST = {}
        for k in sorted(FKEYS):
            t = load(f'{WWW}/fsd/st/{k}.json')
            if t and t.get('total'): FST[stkey(k)] = t   # ίδιος πίνακας (π.χ. όλο το πρωτάθλημα) μία φορά
        p = f'{WWW}/data/fst.json'
        json.dump(FST, open(p + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(p + '.tmp', p)
    except Exception as e: print('fst', e)
    try:   # Χ της ημέρας και Σύστημα Χ (ο μόνος τρόπος για Χ)
        import xsys; out['x'] = xsys.build(now)
    except Exception as e: print('xsys', e)
    return out

if __name__ == '__main__':
    print(json.dumps(run(), ensure_ascii=False))
