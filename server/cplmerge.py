#!/usr/bin/env python3
"""SmartBet – ενιαίο κουπόνι (data/cpl.json) από τρεις πηγές:
  1. bundle.json (ενημέρωση Claude, παλαιότερη),
  2. agones.json (Chrome του χρήστη: κωδικοί, ελληνικά ονόματα όπως στο Agones, σύνδεσμος αγώνα),
  3. opap.json  (Chrome του χρήστη, επίσημα δεδομένα Pamestoixima: κωδικοί, όλες οι αποδόσεις ΟΠΑΠ, αγώνες εκτός κουπονιού).
Αποδόσεις: πάντα του ΟΠΑΠ όταν υπάρχουν. Αγώνες εκτός κουπονιού: ψευδο-κωδικός 100000+ και x=1."""
import json, os

WWW = '/var/www/smartbet'
OUT = f'{WWW}/data/cpl.json'

def load(p, d=None):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return d

def pseudo(eid):
    try: return 100000 + int(eid) % 900000
    except Exception: return 0

def build():
    B = (load(f'{WWW}/data/bundle.json', {}) or {}).get('docs') or {}
    A = (load(f'{WWW}/data/agones.json', {}) or {}).get('days') or {}
    O = (load(f'{WWW}/data/opap.json', {}) or {}).get('days') or {}
    days = sorted(set(k[8:] for k in B if k.startswith('coupons/')) | set(A) | set(O))
    coupons, markets = {}, {}
    for d in days:
        base = B.get(f'coupons/{d}')
        ag = A.get(d)
        if ag and ag.get('matches') and (not base or str(ag.get('updated', '')) > str(base.get('updated', ''))): base = ag
        ms = [dict(m) for m in ((base or {}).get('matches') or [])]
        upd = [str((base or {}).get('updated', ''))]
        byc = {m['c']: m for m in ms}
        mk = dict(((B.get(f'markets/{d}') or {}).get('m')) or {})
        od = O.get(d)
        if od and od.get('matches'):
            upd.append(str(od.get('updated', '')))
            for e in od['matches']:
                c = int(e.get('c') or 0)
                if c and not e.get('x'):
                    m = byc.get(c)
                    if not m:
                        m = {'c': c, 't': e['t'], 'l': e.get('l', ''), 'h': e['h'], 'a': e['a'], 'o': [], 'u': ''}
                        ms.append(m); byc[c] = m
                else:
                    c = pseudo(e.get('id'))
                    if not c: continue
                    m = byc.get(c)
                    if not m:
                        m = {'c': c, 'xo': 1, 't': e['t'], 'l': e.get('l', ''), 'h': e['h'], 'a': e['a'], 'o': [], 'u': ''}
                        ms.append(m); byc[c] = m
                if e.get('he'): m['he'], m['ae'] = e['he'], e.get('ae', '')
                m['oid'] = str(e.get('id', ''))
                if len(e.get('o') or []) == 3: m['o'] = e['o']
                x = e.get('mk') or {}
                if x.get('dc') or x.get('ou') or x.get('gg'):
                    mk[str(c)] = {k: v for k, v in x.items() if v} | {'at': od.get('updated', '')}
        if not ms: continue
        coupons[d] = {'date': d, 'updated': max(upd), 'source': 'ΟΠΑΠ + Agones' if od else (base or {}).get('source', ''), 'matches': sorted(ms, key=lambda m: (m.get('xo', 0), m['c']))}
        if mk: markets[d] = {'date': d, 'm': mk, 'updated': max(upd)}
    doc = {'updated': max([c['updated'] for c in coupons.values()] or ['']), 'coupons': coupons, 'markets': markets}
    tmp = OUT + '.tmp'
    json.dump(doc, open(tmp, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(tmp, OUT)
    return doc

def coupons(B=None):
    """Για sbfs/fscollect: κουπόνι + αγορές ανά μέρα (ξαναχτίζει αν λείπει)."""
    d = load(OUT) or build()
    return d.get('coupons') or {}, d.get('markets') or {}

if __name__ == '__main__':
    d = build(); print({k: len(v['matches']) for k, v in d['coupons'].items()}, {k: len(v['m']) for k, v in d['markets'].items()})
