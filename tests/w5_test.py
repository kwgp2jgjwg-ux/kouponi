import sys, os; sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'server'))
import sbfs as F
def t(p1, o, season=(10, 10), **k):
    r = {'p': {'1': p1, 'Χ': (1 - p1) * .6, '2': (1 - p1) * .4, 'Over 2.5': .5, 'GG': .5}, 'season': list(season), 'verdict': 'x', **k}
    F.lines_of({'o': [o, 3.8, 5.0]}, {}, r); return r.get('w5'), r['L']['w'][3]
assert t(.57, 1.60) == (1, 0); assert t(.57, 1.45) == (None, 0); assert t(.54, 1.7) == (None, 0); assert t(.546, 1.7) == (1, 0)
assert t(.67, 1.55) == (None, 1); assert t(.60, 1.55, nopick='x') == (None, 0); assert t(.60, 1.50) == (1, 0)
print('OK')
