# ---------------- SmartBet v2 (v2.31): μοντέλο γκολ Poisson / Dixon–Coles ----------------
# Αναμενόμενα γκολ (λ) από πέντε πηγές, με βάρη που ορίστηκαν πριν από κάθε δοκιμή:
#   35% συνολική δύναμη σεζόν (όλοι οι αγώνες, βαθμολογία ΣΥΝΟΛΟ) + πλεονέκτημα έδρας του πρωταθλήματος
#   20% έδρα / εκτός σεζόν (βαθμολογία ΕΝΤΟΣ / ΕΚΤΟΣ)
#   30% φόρμα: γκολ υπέρ/κατά στους 8 τελευταίους αγώνες πρωταθλήματος (όλες οι έδρες)
#   15% οι 8 τελευταίοι εντός (γηπεδούχος) / εκτός (φιλοξενούμενος)
# και μετά προϊστορία: έως 20% του λ από τα γκολ των μεταξύ τους αγώνων (με 4+ αναμετρήσεις, αναλογικά με το πλήθος),
# ή έως 28% με 5+ αναμετρήσεις τα τελευταία 3 χρόνια (μόνο αυτές μετράνε τότε).
# Ουδέτερο γήπεδο (τελικός): χωρίς τις πηγές έδρας/εκτός και με τον ίδιο μέσο όρο γκολ για τις δύο ομάδες.
# Με λίγους αγώνες (π.χ. αρχή σεζόν) μετράει ό,τι υπάρχει, έστω και 1 αγώνας.
# Κάθε δείκτης «συγκρατείται» προς τον μέσο όρο όταν οι αγώνες είναι λίγοι (σαν να υπήρχαν 6 μέσοι αγώνες ακόμη).
import math

SB_RHO = -0.10
SB_K = 6
SB_W = {'tot': 0.35, 'ven': 0.20, 'form': 0.30, 'vrec': 0.15}
SB_H2H_MAX = 0.20
SB_H2H_RECENT = 0.28   # 5+ μεταξύ τους αγώνες τα τελευταία 3 χρόνια: η προϊστορία μετράει έως 28%
# Μόνο για τον ενδιάμεσο υπολογισμό (έλεγχος με τα στατιστικά του αγώνα). Τα όρια των ✅ είναι στο sbfs.LN / LN_UNDER.
SB_NEED = {'win': 0.60, 'goals': 0.62, 'gg': 0.66, 'dc': 0.80}
def sb_need(k):
    """Όριο πρότασης ανά επιλογή (δοκιμή 23/12 σε 31.000 αγώνες: το Γκολ-Γκολ χρειάζεται 66% για να είναι εξίσου σίγουρο)."""
    return SB_NEED['win'] if k in ('1', '2') else SB_NEED['gg'] if k in ('GG', 'NG') else SB_NEED['dc'] if k in ('1Χ', 'Χ2') else SB_NEED['goals']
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

def sb_parts(m, st, rec, avg, minus=None, neutral=False):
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
            if th['p'] >= 1 and ta['p'] >= 1:
                # συνολική δύναμη· η έδρα μπαίνει από τον μέσο όρο του πρωταθλήματος (aH, aA)
                out.append((SB_W['tot'], {'h_att': sb_shr(th['gf'] / th['p'] / aT, th['p']), 'h_def': sb_shr(th['ga'] / th['p'] / aT, th['p']),
                                          'a_att': sb_shr(ta['gf'] / ta['p'] / aT, ta['p']), 'a_def': sb_shr(ta['ga'] / ta['p'] / aT, ta['p'])}))
            nh, na = sum(rh[:3]), sum(ra[:3])
            if nh >= 1 and na >= 1 and not neutral:   # ουδέτερο γήπεδο: η έδρα/εκτός δεν μετράει
                out.append((SB_W['ven'], {'h_att': sb_shr(rh[3] / nh / aH, nh), 'h_def': sb_shr(rh[4] / nh / aA, nh),
                                          'a_att': sb_shr(ra[3] / na / aA, na), 'a_def': sb_shr(ra[4] / na / aH, na)}))
    hf, af = st.get('hfg'), st.get('afg'); nf_h, nf_a = len(st.get('hf') or ''), len(st.get('af') or '')
    if hf and af and nf_h >= 1 and nf_a >= 1:
        out.append((SB_W['form'], {'h_att': sb_shr(hf[0] / nf_h / aT, nf_h), 'h_def': sb_shr(hf[1] / nf_h / aT, nf_h),
                                   'a_att': sb_shr(af[0] / nf_a / aT, nf_a), 'a_def': sb_shr(af[1] / nf_a / aT, nf_a)}))
    hl, al = st.get('hhl') or [], st.get('ahl') or []
    if len(hl) >= 1 and len(al) >= 1 and not neutral:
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
    if k in ('Over 2.5', 'Under 2.5') and mk.get('ou'): return mk['ou'][0 if k == 'Over 2.5' else 1]
    if k in ('GG', 'NG') and mk.get('gg'): return mk['gg'][0 if k == 'GG' else 1]
    return None

def sb_predict(m, st, rec, mk=None, minus=None, neutral=False):
    if not st: return {'verdict': 'pending', 'why': 'χωρίς στοιχεία αγώνα'}
    avg = sb_league_avgs(rec) if rec and rec.get('home') else SB_DEF_AVG
    parts = sb_parts(m, st, rec, avg, minus, neutral)
    if not parts: return {'verdict': 'pending', 'why': 'δεν υπάρχουν αγώνες των ομάδων'}
    W = sum(w for w, _ in parts)
    X = {k: sum(w * p[k] for w, p in parts) / W for k in ('h_att', 'h_def', 'a_att', 'a_def')}
    aT = (avg[0] + avg[1]) / 2
    lh = (aT if neutral else avg[0]) * X['h_att'] * X['a_def']; la = (aT if neutral else avg[1]) * X['a_att'] * X['h_def']
    # προϊστορία: τα γκολ των μεταξύ τους αγώνων (όποιος κι αν ήταν γηπεδούχος)
    hs = st.get('h2hs') or []; hw = 0.0
    n3 = st.get('h2hn3') or 0
    if n3 >= 5: hw = SB_H2H_RECENT * min(n3, 8) / 8   # πρόσφατη και αρκετή προϊστορία
    elif len(hs) >= 4: hw = SB_H2H_MAX * min(len(hs), 10) / 10
    if hw:
        if n3 >= 5: hs = (st.get('h2hs3') or hs)   # με την αυξημένη βαρύτητα μετράνε μόνο οι πρόσφατοι (3 χρόνια)
        gh = sum(x[0] for x in hs) / len(hs); ga = sum(x[1] for x in hs) / len(hs)
        lh = (1 - hw) * lh + hw * gh; la = (1 - hw) * la + hw * ga
    lh = max(0.2, min(4.5, lh)); la = max(0.15, min(4.0, la))
    P = sb_probs(lh, la)
    cands = []
    for k in ('1', '2'):
        if P[k] >= SB_NEED['win']: cands.append((0, -P[k], k))
    for k in ('Over 2.5', 'GG'):
        if P[k] >= sb_need(k): cands.append((1, -P[k], k))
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
    return {'1': hg > ag, 'Χ': hg == ag, '2': hg < ag, '1Χ': hg >= ag, 'Χ2': hg <= ag, 'Over 2.5': t >= 3, 'Under 2.5': t <= 2,
            'GG': hg > 0 and ag > 0, 'NG': hg == 0 or ag == 0}.get(pick)

def sb_compact(r):
    """v=verdict, k=επιλογή, p=πιθανότητα, o=απόδοση, l=[λ γηπ, λ φιλ], P=[1,Χ,2,O2.5,GG]."""
    out = {'v': r.get('verdict')}
    if r.get('pick'): out.update(k=r['pick'], p=r.get('pp'), o=r.get('odd'))
    if 'lh' in r: out['l'] = [r['lh'], r['la']]; out['P'] = [r['p'][x] for x in ('1', 'Χ', '2', 'Over 2.5', 'GG')]; out['top'] = r.get('top')
    return out
