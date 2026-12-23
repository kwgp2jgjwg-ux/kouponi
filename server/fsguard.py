"""Δεύτερη, ανεξάρτητη ασφάλεια για τα στοιχεία του Flashscore: ένας αγώνας του κουπονιού παίρνει στοιχεία
μόνο από σελίδα Flashscore της ΙΔΙΑΣ μέρας και με τις ΙΔΙΕΣ ομάδες. Ελέγχει τον τίτλο της σελίδας που
κατέβηκε (π.χ. «ARB - INV | Arbroath v Inverness LIVE 23/12/2026 | …»), όχι την αντιστοίχιση."""
import re
import engine as E

def _sim(r_h, r_a, m):
    sh, sa = E.sim_mb(r_h, m['h']), E.sim_mb(r_a, m['a'])
    if m.get('he'): sh, sa = max(sh, E.sim_mb(r_h, m['he'])), max(sa, E.sim_mb(r_a, m.get('ae') or ''))
    return sh, sa

def names_ok(sh, sa):
    lo, tot = min(sh, sa), sh + sa
    return tot >= 1.2 and lo >= 0.4

def check(fd, d, m):
    """None αν ταιριάζει, αλλιώς ο λόγος. Οι «αντικαταστάτες» (proxy: άλλος αγώνας των ίδιων ομάδων) ελέγχονται μόνο στα ονόματα."""
    t = (fd or {}).get('title') or ''
    mm = re.search(r'\|\s*(.+?)\s+v\s+(.+?)\s+LIVE\s+(\d\d)/(\d\d)/(\d{4})', t)
    if not mm: return 'χωρίς τίτλο αγώνα'
    if not fd.get('proxy') and f'{mm[5]}-{mm[4]}-{mm[3]}' != d: return f'άλλη μέρα ({mm[3]}/{mm[4]})'
    if not names_ok(*_sim(mm[1], mm[2], m)): return f'άλλες ομάδες ({mm[1]} – {mm[2]})'
    return None
