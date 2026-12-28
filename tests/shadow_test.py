import sys, os; sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'server'))
import shadow as S; from datetime import datetime as D, timedelta
assert S.rule([1.40, 2.90], [1.45, 2.7]) == 1; assert S.rule([1.40, 2.90], [1.38, 2.9]) == 0; assert S.rule([1.28, 3.6], None) == 0
assert S.rule([1.60, 2.2], None) == 0; assert S.rule(None, None) is None; assert S.rule([1.4, None], None) is None
lk = lambda d, t: D.strptime(d, '%Y-%m-%d') + (timedelta(hours=11) if t >= '11:00' else -timedelta(hours=2))
G = {}; d = '2026-12-29'; m = [{'c': 5, 't': '17:00', 'h': 'Α', 'a': 'Β'}]; R = {'5': {'L': {'o': ['Over 2.5', .63, 1.45, 1], 'g': ['GG', .6, 1.6, 0]}}}
S.step(d, m, {'5': {'ou': [1.45, 2.7], 'gg': [1.6, 2.2]}}, R, {}, {}, D(2026, 12, 29, 9), lk, G); e = G[d]['5']; assert 'L' not in e and e['ou0'] == [1.45, 2.7]
S.step(d, m, {'5': {'ou': [1.40, 2.9], 'gg': [1.42, 2.8]}}, R, {}, {}, D(2026, 12, 29, 11), lk, G); assert e['L']['o'] == 1 and e['L']['g'] == 1
S.step(d, m, {'5': {'ou': [1.50, 2.5], 'gg': [1.40, 2.8]}}, R, {}, {}, D(2026, 12, 29, 16), lk, G); assert e['K']['o'] == 0 and e['L']['o'] == 1
S.step(d, m, {'5': {'ou': [7.0, 1.05]}}, R, {}, {'5': {'s': [2, 1]}}, D(2026, 12, 29, 19), lk, G); assert e['K']['ou'] == [1.50, 2.5] and e['s'] == [2, 1]
print(S.report(G)); assert S.report(G) == {'GG · νέο 11:00': [1, 1, .42], 'GG · νέο πριν τη σέντρα': [1, 1, .4], 'Over 2.5 · νέο 11:00': [1, 1, .4], 'Over 2.5 · τώρα': [1, 1, .45]}
S.step(d, [{'c': 312, 'xc': 5, 't': '17:00', 'h': 'Α', 'a': 'Β'}], {}, {}, {}, {}, D(2026, 12, 30, 1), lk, G); assert list(G[d]) == ['312']
print('OK')
