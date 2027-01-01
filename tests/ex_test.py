import sys, os; sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'server'))
import sbfs as F
def t(o25, gg, o15, u, season=(10, 10), **k):
    r = {'p': {'1': .4, 'Χ': .3, '2': .3, 'Over 2.5': o25, 'GG': gg, 'Over 1.5': o15}, 'season': list(season), 'verdict': 'x', **k}
    F.lines_of({'o': [2.4, 3.3, 2.9]}, {'ou15': u, 'ou': [1.6, 2.2], 'gg': [1.6, 2.2]} if u else {}, r); return r.get('ex') or {}
a = t(.66, .65, .82, [1.22, 4.0]); assert a['o15'][1] == 1.22 and a['o15'][0] >= .75 and .5 < a['go'][0] < .65, a
assert 'o15' not in t(.5, .5, .85, [1.18, 4.5]); assert 'o15' not in t(.5, .5, .60, [1.35, 3.0]); assert 'o15' not in t(.5, .5, .9, None)
assert 'go' not in t(.61, .70, .8, None); assert 'go' not in t(.70, .61, .8, None); assert t(.7, .7, .85, [1.22, 4], nopick='x') == {}; assert t(.7, .7, .85, [1.22, 4], season=(2, 10)) == {}
for o in range(50, 86, 5):
    for g in range(50, 81, 5): x = F.gg_over(o / 100, g / 100); assert 0 < x <= min(o, g) / 100 and F.gg_over(o / 100 + .02, g / 100 + .02) > x
print('OK')
