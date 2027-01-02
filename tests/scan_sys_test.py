"""Σύστημα από φωτογραφία (02/01): κάθε μορφή που μπορεί να γυρίσει η ανάγνωση βγαίνει «3/6+4/6+…»."""
import os, re, sys
src = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'server', 'receiver.py'), encoding='utf-8').read()
i = src.index('def sys_norm'); ns = {'re': re}; exec(src[i:src.index('def scan_slip')], ns); f = ns['sys_norm']
A = '3/6+4/6+5/6+6/6'
for t, n, c, w in ((A, 6, 42, A), ('3-4-5-6', 6, 42, A), ('3, 4, 5, 6', 6, 0, A), (None, 6, 42, A), (None, 6, 1, None), (None, 6, 0, None), (None, 6, 35, None), ('4/5+5/5', 5, 6, '4/5+5/5'), ('3/5', 5, 10, '3/5'),
                   (None, 5, 6, '4/5+5/5'), (None, 2, 1, None), (None, 4, 11, '2/4+3/4+4/4'), ('3/6 4/6', 6, 35, '3/6+4/6'), ('Trixie', 3, 4, 'Trixie')):
    assert f(t, n, c) == w, (t, n, c, f(t, n, c))
print('OK')
