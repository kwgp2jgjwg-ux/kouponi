#!/usr/bin/env python3
"""Φτιάχνει το data/bundle.json του SmartBet από τα έγγραφα της εφαρμογής Κουπόνι.
Χρήση από την εργασία των 2 ωρών:  python3 tools/make_bundle.py k ./k/db ./k/out data/bundle.json
(τα αρχεία του ./k/out υπερισχύουν αυτών του ./k/db). Δεν εξάγει ποτέ δελτία (slips), αγαπημένες, κώδικα ή κατάσταση live."""
import json, os, re, sys, glob
from datetime import datetime, timezone, timedelta

DATED = ('coupons', 'markets', 'picks', 'odds', 'money', 'results', 'scores', 'smartbet')
SINGLE = {'stats.json': 'stats/current', 'standings.json': 'standings/current', 'targets.json': 'targets/current',
          'tips.json': 'tips/current', 'rules.json': 'config/rules'}

def path_for(fn):
    if fn in SINGLE: return SINGLE[fn]
    m = re.fullmatch(r'([a-z]+)_(\d{4}-\d\d-\d\d)\.json', fn)
    if m and m.group(1) in DATED: return f'{m.group(1)}/{m.group(2)}'
    return None

def from_k(dirs):
    docs = {}
    for d in dirs:
        for f in sorted(glob.glob(os.path.join(d, '*.json'))):
            p = path_for(os.path.basename(f))
            if not p: continue
            try: v = json.load(open(f, encoding='utf-8'))
            except Exception: continue
            if isinstance(v, dict) and set(v) >= {'data'} and 'notice' in v: v = v['data']
            if isinstance(v, dict) and v: docs[p] = v
    return docs

def main():
    a = sys.argv[1:]
    if a[0] == 'k': docs, out = from_k(a[1:-1]), a[-1]
    elif a[0] == 'list':  # coll=file με db_list (μία γραμμή JSON ανά έγγραφο)
        docs, out = {}, a[-1]
        for spec in a[1:-1]:
            coll, fn = spec.split('=', 1)
            for ln in open(fn, encoding='utf-8'):
                ln = ln.strip()
                if not ln: continue
                r = json.loads(ln); v = r.get('data')
                if isinstance(v, dict) and v and r.get('id'): docs[f"{coll}/{r['id']}"] = v
    else: sys.exit('χρήση: make_bundle.py k DIR... OUT | list coll=file... OUT')
    # κρατά μόνο χθες/σήμερα/αύριο (ώρα Ελλάδας) για τα έγγραφα ανά ημερομηνία
    now = datetime.now(timezone.utc) + timedelta(hours=2)
    keep = {(now.date() + timedelta(days=i)).isoformat() for i in (-1, 0, 1)}
    docs = {p: v for p, v in docs.items() if p.split('/')[0] not in DATED or p.split('/')[1] in keep}
    if not any(p.startswith('coupons/') for p in docs): sys.exit('κανένα κουπόνι: δεν γράφτηκε τίποτα')
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    tmp = out + '.tmp'
    json.dump({'updated': now.strftime('%Y-%m-%dT%H:%M:%S+02:00'), 'docs': docs}, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    os.replace(tmp, out)
    print('bundle:', len(docs), 'έγγραφα,', os.path.getsize(out) // 1024, 'KB')

main()
