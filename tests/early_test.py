"""Over / Γκολ-Γκολ κερδίζουν μόλις πιαστούν (31/12) και συστήματα στις ειδοποιήσεις δελτίων."""
import sys, os, json, tempfile, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'server'))
import types; sys.modules.setdefault('pywebpush', types.SimpleNamespace(webpush=None, WebPushException=Exception))   # εδώ δεν στέλνεται τίποτα
import notifier as N
R = lambda st, hg, ag, mn=None: {'id': 'x', 'st': st, 'hg': hg, 'ag': ag, 'min': mn, 'h': 'Α', 'a': 'Β', 't': '20:00'}
for k, r, w in [('Over 2.5', R('live', 2, 1, "60'"), 1), ('Over 2.5', R('live', 1, 1, "60'"), 0), ('Over 1.5', R('ht', 1, 1), 1), ('GG', R('live', 1, 1, "45'+1"), 1), ('GG', R('live', 3, 0, "80'"), 0),
                ('GG', R('live', 1, 1, "105'"), 0), ('Over 2.5', R('live', 2, 1, "90'+4"), 1), ('Under 2.5', R('live', 0, 0, "89'"), 0), ('1', R('live', 3, 0, "89'"), 0), ('NG', R('live', 1, 0, "80'"), 0), ('Over 2.5', R('sched', None, None), 0)]:
    assert N.early(k, r) == bool(w), (k, r)
T = tempfile.mkdtemp(); os.makedirs(T + '/data'); os.makedirs(T + '/fsd'); N.WWW = T; N.LIB = T; N.SUBS = T + '/subs.json'; N.STATE = T + '/state.json'; N.meta_write = lambda *a: None
OUT = []; N.send = lambda sub, t, b, tag, dead: OUT.append(t) if tag.startswith('w') else None
clock = [time.time()]; real = time.time; N.time.time = lambda: clock[0]
D = time.strftime('%Y-%m-%d'); W = lambda p: open(p[0], 'w').write(json.dumps(p[1], ensure_ascii=False))
W((T + '/data/cpl.json', {'coupons': {D: {'matches': [{'c': i, 'h': f'Ο{i}', 'a': f'Φ{i}', 't': '20:00'} for i in range(1, 6)]}}})); W((T + '/fsd/map.json', {f'{D}|{i}': f'm{i}' for i in range(1, 6)}))
def step(rows, dt=20):
    clock[0] += dt; OUT.clear(); W((T + '/live.json', {'days': {D: [{**R(*x), 'id': f'm{i+1}'} for i, x in enumerate(rows)]}})); N.loop(); return list(OUT)
def run(watch): 
    if os.path.exists(N.STATE): os.remove(N.STATE)
    W((N.SUBS, {'s1': {'id': 's1', 'at': clock[0], 'prefs': {'slips': True, 'goals': False}, 'watch': [{'d': D, 'slip': 'Δ', **w} for w in watch]}})); S = ('sched', None, None); step([S]*5); step([S]*5)
S = ('sched', None, None)
run([{'c': 1, 'k': 'Over 2.5'}, {'c': 2, 'k': 'GG'}])
assert not any('κερδισμένο' in x for x in step([('live', 2, 1, "50'"), ('live', 1, 0, "50'"), S, S, S]))
a = step([('live', 2, 1, "60'"), ('live', 1, 1, "60'"), S, S, S]); assert not any('κερδισμένο' in x for x in a), a
b = step([('live', 2, 1, "63'"), ('live', 1, 1, "63'"), S, S, S], 130); assert b == ['🏆 Δελτίο κερδισμένο'], b
assert step([('fin', 2, 1), ('fin', 1, 1), S, S, S], 3000) == []        # στη λήξη δεν ξαναστέλνει
run([{'c': 1, 'k': 'Over 2.5'}])                                          # γκολ που ακυρώνεται μέσα στα 2 λεπτά: δεν στέλνει
step([('live', 1, 1, "50'"), S, S, S, S]); assert step([('live', 2, 1, "60'"), S, S, S, S]) == []; assert step([('live', 1, 1, "61'"), S, S, S, S], 60) == []; assert step([('live', 1, 1, "70'"), S, S, S, S], 200) == []
x = step([('fin', 1, 1), S, S, S, S]); assert x == ['✖ Δελτίο χαμένο'], x
L5 = [{'c': i, 'k': k, 'mn': 4} for i, k in enumerate(['1', '2', '2', 'Over 2.5', 'Χ'], 1)]   # σύστημα 4/5+5/5: ένα χαμένο δεν το χάνει
run(L5); z = step([('fin', 2, 2), S, S, S, S]); assert z == [], z
z = step([('fin', 2, 2), ('fin', 1, 2), ('fin', 1, 2), ('fin', 0, 4), ('fin', 0, 0)]); assert z == ['🏆 Δελτίο κερδισμένο'], z
print('OK')
