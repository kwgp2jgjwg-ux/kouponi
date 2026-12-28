#!/usr/bin/env python3
"""Αντίγραφο ασφαλείας SmartBet (28/12): φτιάχνει τα αρχεία που ανεβαίνουν στο artifact «SmartBet: αντίγραφο ασφαλείας».
  python3 tools/antigrafo.py ΦΑΚΕΛΟΣ [ΔΕΔΟΜΕΝΑ] [ΠΑΛΙΟ_ZIP]
ΔΕΔΟΜΕΝΑ: φάκελος με τα data/*.json του server. ΠΑΛΙΟ_ZIP: το προηγούμενο SmartBet_apotelesmata.zip, για να μη χάνεται καμία παλιά μέρα.
Δεν μπαίνουν ποτέ κλειδιά ή κωδικοί: ο κώδικας είναι ό,τι έχει το GitHub."""
import json, os, subprocess, sys, tempfile, zipfile
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); out = sys.argv[1]; data = sys.argv[2] if len(sys.argv) > 2 else ''; old = sys.argv[3] if len(sys.argv) > 3 else ''
g = lambda *a: subprocess.run(['git', '-C', R, *a], check=True, capture_output=True, text=True).stdout
os.makedirs(out, exist_ok=True); ver = g('rev-parse', '--short=7', 'HEAD').strip(); day = g('log', '-1', '--date=format:%d/%m/%Y', '--format=%cd').strip(); n = g('rev-list', '--count', 'HEAD').strip()
g('archive', '--format=zip', '--prefix=kodikas/', '-o', os.path.join(os.path.abspath(out), 'kodikas.zip'), 'HEAD')
open(f'{out}/RULES.txt', 'w', encoding='utf-8').write(g('show', 'HEAD:RULES.md'))
open(f'{out}/ALLAGES.txt', 'w', encoding='utf-8').write(g('log', '--date=format:%d/%m/%Y %H:%M', '--format=%cd  %h  %s'))
with tempfile.TemporaryDirectory() as t:
    g('bundle', 'create', f'{t}/kouponi-istoriko.bundle', 'HEAD', 'main')
    with zipfile.ZipFile(f'{out}/istoriko_kodika.zip', 'w', zipfile.ZIP_DEFLATED) as z: z.write(f'{t}/kouponi-istoriko.bundle', 'kouponi-istoriko.bundle')
if data:
    P = {}
    if old:
        with zipfile.ZipFile(old) as z: P = {f: json.loads(z.read(f)) for f in z.namelist() if f.endswith('.json')}
    isday = lambda v: isinstance(v, dict) and v and all(len(k) == 10 and k[4] == '-' for k in v)
    for f in sorted(os.listdir(data)):
        if not f.endswith('.json'): continue
        v = json.load(open(f'{data}/{f}', encoding='utf-8')); p = P.get(f)
        P[f] = {**p, **v} if isday(v) and isday(p) else v   # ανά μέρα: οι παλιές μέρες μένουν
    with zipfile.ZipFile(f'{out}/SmartBet_apotelesmata.zip', 'w', zipfile.ZIP_DEFLATED) as z:
        for f, v in sorted(P.items()): z.writestr(f, json.dumps(v, ensure_ascii=False, separators=(',', ':')))
print(ver, day, n)
