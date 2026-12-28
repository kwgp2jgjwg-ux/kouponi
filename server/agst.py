"""Στατιστικά, Top Facts, τζίροι, προτάσεις tipsters και σελίδες αγώνων του Agones — από τον server, χωρίς υπολογιστή (27/12).
Ίδιες σελίδες και ίδια πεδία με την επέκταση του Chrome· τα γράφουν οι ίδιες συναρτήσεις του δέκτη (save_stats, save_extra, save_agm).
Μία φορά την ώρα, με παύσεις. Λέει ποιος είναι· αν η σελίδα αρνηθεί ή ζητήσει έλεγχο, σταματά και ξαναδοκιμάζει μετά από 3 ώρες."""
import gzip, json, os, re, time, urllib.error, urllib.request
from datetime import datetime, timedelta
from difflib import SequenceMatcher
from html.parser import HTMLParser
from zoneinfo import ZoneInfo
WWW, LIB = '/var/www/smartbet', '/var/lib/smartbet'; A = 'https://agones.gr'; ST = f'{LIB}/agst_state.json'; ATH = ZoneInfo('Europe/Athens')
EVERY, PAUSE, DAYS = 3600, 2, 4; LINKS = f'{LIB}/aglinks.json'
LGF = f'{WWW}/data/lgs.json'   # πρωτάθλημα → [θέση, ομάδα] για τη λίστα «Όλες οι ομάδες»
EUR = set('ΕΛΛΑΔΑ ΚΥΠΡΟΣ ΑΓΓΛΙΑ ΣΚΩΤΙΑ ΟΥΑΛΙΑ ΙΡΛΑΝΔΙΑ ΙΣΠΑΝΙΑ ΙΤΑΛΙΑ ΓΕΡΜΑΝΙΑ ΓΑΛΛΙΑ ΠΟΡΤΟΓΑΛΙΑ ΟΛΛΑΝΔΙΑ ΒΕΛΓΙΟ ΑΥΣΤΡΙΑ ΕΛΒΕΤΙΑ ΤΟΥΡΚΙΑ ΔΑΝΙΑ ΣΟΥΗΔΙΑ ΝΟΡΒΗΓΙΑ ΦΙΝΛΑΝΔΙΑ ΙΣΛΑΝΔΙΑ ΠΟΛΩΝΙΑ ΤΣΕΧΙΑ ΣΛΟΒΑΚΙΑ ΣΛΟΒΕΝΙΑ ΚΡΟΑΤΙΑ ΣΕΡΒΙΑ ΒΟΣΝΙΑ ΜΑΥΡΟΒΟΥΝΙΟ ΑΛΒΑΝΙΑ ΟΥΓΓΑΡΙΑ ΡΟΥΜΑΝΙΑ ΒΟΥΛΓΑΡΙΑ ΡΩΣΙΑ ΟΥΚΡΑΝΙΑ ΙΣΡΑΗΛ ΛΟΥΞΕΜΒΟΥΡΓΟ ΜΑΛΤΑ ΓΕΩΡΓΙΑ ΑΡΜΕΝΙΑ ΚΟΣΟΒΟ ΛΕΤΟΝΙΑ ΛΙΘΟΥΑΝΙΑ ΕΣΘΟΝΙΑ ΛΕΥΚΟΡΩΣΙΑ ΚΑΖΑΚΣΤΑΝ ΑΖΕΡΜΠΑΪΤΖΑΝ ΜΟΛΔΑΒΙΑ'.split()) | {'ΒΟΡΕΙΑ ΙΡΛΑΝΔΙΑ', 'ΒΟΣΝΙΑ-ΕΡΖΕΓΟΒΙΝΗ', 'ΒΟΣΝΙΑ ΕΡΖΕΓΟΒΙΝΗ', 'ΒΟΡΕΙΑ ΜΑΚΕΔΟΝΙΑ', 'ΔΗΜΟΚΡΑΤΙΑ ΤΣΕΧΙΑΣ', 'ΝΗΣΟΙ ΦΕΡΟΕ', 'ΦΕΡΟΕ'}
men = lambda R: sum(bool(re.search(r'\(Γ\)|U-?\d\d', x[1])) for x in R) * 2 < len(R)   # όχι γυναικεία και νέοι
NOLG = re.compile('κυπελλο|κύπελλο|καπ\\b|cup|φιλικ|σουπερ καπ|πλει|μπαραζ|γυναικ|νεοι|νέων|u-?\\d\\d|youth|\\(γ\\)|λιγκ 2 \\(', re.I)

def load(p, d=None):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return d
def save(p, v):
    with open(p + '.tmp', 'w', encoding='utf-8') as f: json.dump(v, f, ensure_ascii=False, separators=(',', ':'))
    os.replace(p + '.tmp', p)

# ---- μικρό δέντρο HTML (πίνακες, γραμμές, κελιά) ----
VOID = {'img', 'br', 'hr', 'input', 'meta', 'link', 'source', 'col', 'wbr', 'area', 'base', 'embed', 'track'}
class N:
    __slots__ = ('tag', 'at', 'ch', 'up')
    def __init__(s, tag, at=(), up=None): s.tag, s.at, s.ch, s.up = tag, dict(at), [], up
    def cls(s): return (s.at.get('class') or '').split()
    def all(s, *tags):
        for c in s.ch:
            if isinstance(c, N):
                if c.tag in tags: yield c
                yield from c.all(*tags)
    def one(s, tag): return next(s.all(tag), None)
    def text(s): return re.sub(r'\s+', ' ', ''.join(s._t())).strip()
    def _t(s):
        for c in s.ch:
            if isinstance(c, N):
                if c.tag not in ('script', 'style'): yield from c._t()
            else: yield c
    def rows(s):   # γραμμές αυτού του πίνακα, όχι των πινάκων που έχει μέσα του
        out = []
        for c in s.ch:
            if isinstance(c, N): out += [c] if c.tag == 'tr' else c.rows() if c.tag in ('thead', 'tbody', 'tfoot') else []
        return out
    def cells(s): return [c for c in s.ch if isinstance(c, N) and c.tag in ('td', 'th')]
class P(HTMLParser):
    def __init__(s): super().__init__(convert_charrefs=True); s.root = s.cur = N('root')
    def _close(s, tags, stop):
        x = s.cur
        while x is not s.root and x.tag not in stop:
            if x.tag in tags: s.cur = x.up; return
            x = x.up
    def handle_starttag(s, t, at):
        if t in ('td', 'th'): s._close(('td', 'th'), ('tr', 'table'))
        elif t == 'tr': s._close(('tr',), ('table',))
        elif t in ('tbody', 'thead', 'tfoot'): s._close(('tbody', 'thead', 'tfoot'), ('table',))
        n = N(t, at, s.cur); s.cur.ch.append(n)
        if t not in VOID: s.cur = n
    def handle_startendtag(s, t, at): s.cur.ch.append(N(t, at, s.cur))
    def handle_endtag(s, t):
        x = s.cur
        while x is not s.root and x.tag != t:
            if x.tag == 'table' and t != 'table': return   # ξένο κλείσιμο μέσα σε πίνακα: δεν βγαίνει έξω
            x = x.up
        if x is not s.root: s.cur = x.up
    def handle_data(s, d): s.cur.ch.append(d)
def dom(h): p = P(); p.feed(h); p.close(); return p.root

class Stop(Exception): pass   # η σελίδα αρνήθηκε ή ζήτησε έλεγχο: όχι επιμονή
def get(path):
    time.sleep(PAUSE)
    try:
        r = urllib.request.urlopen(urllib.request.Request(A + path, headers={'User-Agent': 'SmartBet/1.0 (private coupon app)', 'Accept-Language': 'el', 'Accept-Encoding': 'gzip'}), timeout=40)
        b = r.read(12_000_000); h = (gzip.decompress(b) if r.headers.get('Content-Encoding') == 'gzip' else b).decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        if e.code in (401, 403, 429, 503): raise Stop(f'{e.code} {path}')
        raise
    if re.search(r'challenge-platform|cf-chl', h, re.I) and 'ii__' not in h: raise Stop('ζητά έλεγχο ' + path)
    return dom(h)

num = lambda x: float(re.sub(r'[^\d.\-]', '', x.replace(',', '.')) or 0)
int_ = lambda x: int(re.sub(r'\D', '', x) or 0)
def tid(n):
    a = n.one('a') if n else None; m = re.search(r'/team/(\d+)', (a.at.get('href') or '') if a else ''); return int(m[1]) if m else 0
def rows_of(t):
    out = []
    for r in t.rows()[1:]:
        c = r.cells()
        if len(c) >= 4 and c[0].text() and re.search(r'\d', c[1].text()): out.append([c[0].text(), tid(c[0]), num(c[1].text()), int_(c[2].text()), int_(c[3].text())])
    return out

def tables_x12(d, S):
    for t in d.all('table'):
        k = next((m[1] for m in (re.match(r'ii__(?:win|tie|loss)toggle(\w+)$', c) for c in t.cls()) if m and m[1] != 'r'), None); R = t.rows()
        if k: S['x12'][k] = rows_of(t)
        elif R:
            h = (R[0].text().split(' ') or [''])[-1]
            if h in ('1', 'X', '2'): S['lg']['x12_' + h] = rows_of(t)
def tables_ou(d, S):
    for t in d.all('table'):
        m = next((m for m in (re.match(r'ii__(over|under|overl|underl)toggle(\d+)$', c) for c in t.cls()) if m), None)
        if m: S['lg' if m[1].endswith('l') else 'ou'][f'{m[1]}_{m[2]}'] = rows_of(t)
def facts(d):
    t = next((t for t in d.all('table') if 'ii__livescores' in t.cls()), None); cur, out = None, []
    for r in t.rows()[1:] if t else []:
        c = r.cells(); ti = next((i for i, x in enumerate(c) if 'teams' in x.cls()), -1)
        if ti >= 0:
            ln = c[ti].one('a'); im = c[3].one('img') if len(c) > 3 else None; k = c[2].text() if len(c) > 2 else ''
            u = ((ln.at.get('href') or '') if ln else '').split('?')[0]
            cur = [c[1].text(), int(k) if k.isdigit() else 0, (im.at.get('title') or '') if im else '', A + u if u.startswith('/') else u]; c = c[ti + 1:]
        else:
            k = next((i for i, x in enumerate(c) if 'text-left' in x.cls()), -1)
            if k < 0: continue
            c = c[k:]
        if c and cur: out.append(cur + [re.sub(r'^•\s*', '', c[0].text()), tid(c[0]), c[1].text() if len(c) > 1 else ''])
    return out
def tziros(d):
    t = d.one('table'); o = {}
    for r in t.rows()[1:] if t else []:
        c = r.cells()
        if len(c) < 10 or not c[2].text().isdigit(): continue
        v = [re.search(r'€\s*([\d.,]+)\s+([\d.,]+)%', c[i].text()) for i in range(5, 10)]
        o[c[2].text()] = [[int_(m[1]), num(m[2])] if m else [0, 0] for m in v]
    return o
def tips(d):
    o, user = {}, None
    for el in d.all('h3', 'table'):
        if el.tag == 'h3': m = re.search(r'Χρήστης\s+(.+?)\s+\(Score:\s*([\d.,-]+)\)', el.text()); user = (m[1], num(m[2])) if m else None; continue
        R = el.rows()
        if not user or not R or 'ΠΡΟΤΑΣΗ' not in R[0].text(): continue
        for r in R[1:]:
            c = r.cells()
            if len(c) > 5 and c[2].text().isdigit(): o.setdefault(c[2].text(), []).append([*user, c[4].text(), num(c[5].text()) if re.search(r'\d', c[5].text()) else 0])
    return o
def day_rows(d):
    """όλοι οι αγώνες της μέρας: [ώρα, κωδικός, διοργάνωση, ομάδα, ομάδα, σύνδεσμος]"""
    out = []
    for r in d.all('tr'):
        if 'ii__match_row' not in r.cls(): continue
        c = [x for x in r.ch if isinstance(x, N)]; a = next((x for x in r.all('a') if '/livescore/' in (x.at.get('href') or '')), None)
        if len(c) < 5 or not a: continue
        im = c[1].one('img'); sp = [s.text() for w in c[4].all('div', 'p', 'span', 'a') if 'table--matches__team_row' in w.cls() for s in w.all('span')]
        out.append([c[2].text(), c[3].text(), (im.at.get('title') or '') if im else '', sp[0] if sp else '', sp[1] if len(sp) > 1 else '', re.sub(r'^https?://(?:www\.)?agones\.gr|[?#].*$', '', a.at['href'])])
    return out
def match_page(d):
    st, tb = {}, []
    for k, cl in (('total', 'ii__atogglerall'), ('home', 'ii__atogglerhome'), ('away', 'ii__atoggleraway')):
        t = next((t for t in d.all('table') if cl in t.cls()), None); R = []
        for r in t.rows()[1:] if t else []:
            c = [x.text() for x in r.cells()]
            if len(c) >= 9 and c[2]: g = (c[8] + ':').split(':'); R.append([int_(c[1]), c[2], *(int_(x) for x in c[3:8]), int_(g[0]), int_(g[1])])
        if R: st[k] = R
    for t in d.all('table'):
        if (t.at.get('class') or '').strip() != 'table table--no-border': continue
        R = []
        for r in t.rows():
            c = r.cells()
            if len(c) >= 5 and re.fullmatch(r'\d{1,2}/\d{1,2}/\d{4}', c[0].text()): im = c[1].one('img'); R.append([c[0].text(), (im.at.get('title') or '') if im else '', c[2].text(), c[3].text(), c[4].text()])
        if R: tb.append(R[:30])
    return st, tb

def pick(m, R):
    """η γραμμή του Agones για αγώνα του κουπονιού: ίδιος κωδικός, αλλιώς ίδια ώρα και οι δύο ομάδες ίδιες· σε αμφιβολία τίποτα"""
    code = '' if m.get('xo') else str(m.get('kc') or m['c'])
    x = [r for r in R if code and r[1] == code]
    if len(x) == 1: return x[0]
    nm = lambda s: re.sub(r'[^a-zα-ω0-9]', '', s.lower().translate(str.maketrans('άέήίόύώϊϋΐΰς', 'αεηιουωιυιυσ')))
    s = sorted(((min(SequenceMatcher(None, nm(m['h']), nm(r[3])).ratio(), SequenceMatcher(None, nm(m['a']), nm(r[4])).ratio()), i) for i, r in enumerate(R) if r[0] == m['t'] and not r[1].isdigit()), reverse=True)
    return R[s[0][1]] if s and s[0][0] >= .8 and (len(s) < 2 or s[0][0] - s[1][0] >= .1) else None

def feed(put, force=False):
    """Ένα πέρασμα. put(είδος, στοιχεία) γράφει με τους ελέγχους του δέκτη. Κάθε κομμάτι γράφεται μόνο του."""
    S = load(ST, {}) or {}; t0 = time.time()
    if not force and t0 < S.get('next', 0): return
    S.update(next=t0 + EVERY, at=datetime.now(ATH).strftime('%Y-%m-%dT%H:%M')); S.pop('err', None); save(ST, S); res, err, RW = {}, [], {}
    D = [(datetime.now(ATH).date() + timedelta(days=i)).isoformat() for i in range(DAYS)]
    try:
        def part(name, f):
            try: res[name] = f()
            except Stop: raise
            except Exception as e: err.append(f'{name}: {type(e).__name__} {str(e)[:120]}')
        def stats():
            PF = (load(f'{WWW}/data/agstats.json', {}) or {}).get('facts') or {}
            Q = {'x12': {}, 'ou': {}, 'lg': {}, 'facts': {}}; tables_x12(get('/1_x_2'), Q); tables_ou(get('/over_under'), Q)
            for d in D:
                for ty in (1, 2, 3, 4): Q['facts'][f'{d}_{ty}'] = facts(get(f'/facts?date={d}&type={ty}')) or PF.get(f'{d}_{ty}') or []   # άδεια σελίδα στο Agones: μένουν τα προηγούμενα
            n = sum(len(v) for z in ('x12', 'ou') for v in Q[z].values())
            if n < 200: raise ValueError(f'λίγες γραμμές ({n})')   # άλλαξε η σελίδα: μένουν τα προηγούμενα
            return put('stats', Q)
        def extra():
            X = {'tz': {}, 'tips': {}, 'st': {}}
            for d in D:
                for k, v in (('tz', tziros(get(f'/tziros?date={d}'))), ('tips', tips(get(f'/protaseis?date={d}')))):
                    if v: X[k][d] = v   # άδειο δεν σβήνει ό,τι υπάρχει
            return put('extra', X)
        def links():   # ποια σελίδα και ποια ονόματα έχει στο Agones κάθε αγώνας του κουπονιού (για Top Facts και λίστες)
            CP = (load(f'{WWW}/data/cpl.json', {}) or {}).get('coupons') or {}; K = {k: v for k, v in (load(LINKS, {}) or {}).items() if k[:10] >= D[0]}
            for d in D:
                RW[d] = day_rows(get(f'/?date={d}'))
                for m in (CP.get(d) or {}).get('matches') or []:
                    r = pick(m, RW[d])
                    if r: K[f"{d}|{m['c']}"] = [A + r[5], r[3], r[4]]
            save(LINKS, K); return put('links', 0) or {d: [len(RW[d]), sum(k.startswith(d) for k in K)] for d in D}
        def pages():   # μόνο όσοι δεν έχουν Flashscore ή βαθμολογία εκεί: φόρμα, προϊστορία και βαθμολογία από τη σελίδα τους (κάθε 6 ώρες)
            CP = (load(f'{WWW}/data/cpl.json', {}) or {}).get('coupons') or {}; MP = load(f'{WWW}/fsd/map.json', {}) or {}; LG = {}
            PG = {k: v for k, v in (S.get('pg') or {}).items() if v > t0 - 6 * 3600}; n = 0; out = {}; now = datetime.now(ATH).strftime('%Y-%m-%dT%H:%M')
            for d in D:
                SB = (load(f'{WWW}/data/sb_{d}.json', {}) or {}).get('m') or {}; tb_ok = lambda m: bool(MP.get(f"{d}|{m['c']}") and ((SB.get(str(m['c'])) or {}).get('stk') or any((SB.get(str(m['c'])) or {}).get('own') or [])))
                W = [m for m in (CP.get(d) or {}).get('matches') or [] if not tb_ok(m) and f"{d}T{m['t']}" > now and f"{d}|{m['c']}" not in PG]
                if not W: continue
                R = RW.get(d) or []; new = {}
                for m in W:
                    r = pick(m, R); PG[f"{d}|{m['c']}"] = t0
                    if not r or n >= 40: continue
                    n += 1; st, tb = match_page(get(r[5]))
                    if len(st.get('total') or []) >= 4: LG[m['l']] = st
                    if len(tb) >= 2: new[str(m['c']) if m['c'] < 10000 else 'o' + str(m.get('oid') or '')] = {'u': r[5], 'lg': r[2], 'h': r[3], 'a': r[4], 'st': st, 'hl': tb[0], 'al': tb[1], 'h2': tb[2] if len(tb) > 2 else []}
                if new: out[d] = new
            S['pg'] = PG
            if LG: put('extra', {'st': LG})
            return put('agm', out) if out else 0
        def leagues():   # «Ομάδες μου»: όλες οι ομάδες των ευρωπαϊκών πρωταθλημάτων, και όσων έχουν διακοπή (28/12). Την πρώτη φορά 10 εβδομάδες πίσω, μετά μία φορά την εβδομάδα
            P = load(LGF, {}) or {}; L = {k: v for k, v in (P.get('st') or {}).items() if not NOLG.search(k) and men(v)}; at = dict(P.get('at') or {}); seen = set(P.get('days') or [])
            T = datetime.now(ATH).date(); sat = T - timedelta(days=(T.weekday() + 2) % 7)
            W = [x for i in range(10) for x in ((sat - timedelta(days=7 * i)).isoformat(), (sat - timedelta(days=7 * i - 1)).isoformat()) if x not in seen and x < T.isoformat()]
            n = 0
            for d in W[:20]:
                U = {}
                for r in day_rows(get(f'/?date={d}')):
                    lg = r[2].strip()
                    if lg.split(':')[0].strip() in EUR and not NOLG.search(lg) and at.get(lg, '') < (datetime.fromisoformat(d) - timedelta(days=5)).strftime('%Y-%m-%d'): U.setdefault(lg, r[5])
                for lg, u in U.items():
                    if n >= 90: break
                    n += 1; tt = match_page(get(u))[0].get("total") or []
                    if len(tt) >= 6 and men(tt): at[lg] = d; L[lg] = [[x[0], x[1]] for x in tt][:40]
                if n < 90: seen.add(d)
                save(LGF, {'updated': datetime.now(ATH).strftime('%Y-%m-%dT%H:%M'), 'st': L, 'at': at, 'days': sorted(seen)[-40:]})
            if len(L) != len(P.get('st') or {}) and not W: save(LGF, {**P, 'st': L})
            return [len(L), n]
        part('στατιστικά', stats); part('τζίροι/tipsters', extra); part('σύνδεσμοι', links); part('αγώνες', pages); part('πρωταθλήματα', leagues)
    except Stop as e: err.append('ΣΤΟΠ ' + str(e)); S['next'] = t0 + 3 * 3600
    if err: S['err'] = err
    S['res'] = res; save(ST, S); save(f'{WWW}/data/agst.json', {'at': S['at'], 'sec': round(time.time() - t0), 'res': res, 'err': err}); print('agst', json.dumps(res, ensure_ascii=False)[:600], err, flush=True)
    return res, err
