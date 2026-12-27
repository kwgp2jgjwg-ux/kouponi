"""ΠΡΟΣΩΡΙΝΟ (28/12): δοκιμή AI σε 100 παλιούς αγώνες, με τα τωρινά στοιχεία (A) και με επιπλέον (B). Δεν αγγίζει τίποτα στην εφαρμογή. Σταματά στα $3."""
import json, os, threading, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
OUT, CAP, MAXCALLS = '/var/www/smartbet/data/aitest.json', 3.0, 230
EXTRA = "\nΣε αυτόν τον αγώνα έχεις και επιπλέον στοιχεία: πώς παίζεται το πρωτάθλημα, βαθμολογία, xG (πόσο καλές ευκαιρίες έκανε και δέχτηκε κάθε ομάδα), τους τελευταίους αντιπάλους με τη θέση τους, και ξεκούραση. Ζύγισέ τα όλα μαζί."
def run(R):
    base = os.path.dirname(os.path.abspath(__file__)); T = json.load(open(os.path.join(base, 'aitest.json'), encoding='utf-8'))
    try: S = json.load(open(OUT, encoding='utf-8'))
    except Exception: S = {'usd': 0.0, 'calls': 0, 'r': {}, 'err': []}
    if S.get('done'): return
    if 'sys' not in S: S['sys'] = R.STYLE + R.lessons_text()   # ίδια μαθήματα σε όλη τη δοκιμή
    L = threading.Lock(); key = R.aikey()
    if not key: return
    def save():
        json.dump(S, open(OUT + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False); os.replace(OUT + '.tmp', OUT)
    def one(job):
        i, v, txt = job; k = f'{i}|{v}'
        for _ in range(2):
            with L:
                if k in S['r'] or S['usd'] >= CAP - 0.10 or S['calls'] >= MAXCALLS: return
                S['calls'] += 1; save()
            p = {'model': 'claude-sonnet-5-5', 'max_tokens': 1200, 'system': R.AI7_PROMPT + (EXTRA if v == 'B' else '') + S['sys'], 'messages': [{'role': 'user', 'content': txt}],
                 'tools': [R.AI4_TOOL], 'tool_choice': {'type': 'auto'}}
            try:
                q = urllib.request.Request('https://api.anthropic.com/v1/messages', method='POST', data=json.dumps(p).encode(), headers={'x-api-key': key, 'anthropic-version': '2023-06-01', 'content-type': 'application/json'})
                r = json.loads(urllib.request.urlopen(q, timeout=120).read().decode())
            except Exception as e:
                with L: S['err'].append(f'{k} {type(e).__name__} {getattr(e, "code", "")}'); save()
                time.sleep(15); continue
            j = next((x.get('input') for x in r.get('content') or [] if x.get('type') == 'tool_use'), None) or {}
            row = {x: [j[x].get('k'), j[x].get('pc')] for x in 'wdog' if isinstance(j.get(x), dict)}
            with L:
                u = R.usd_of(r.get('usage') or {}); S['usd'] = round(S['usd'] + u, 5)
                with R.COST_LOCK:   # μετράει στον μήνα, όχι στο ημερήσιο όριο
                    C, _d = R.cost_get(); C['musd'] = round(C.get('musd', 0) + u, 4); json.dump(C, open(R.COST + '.tmp', 'w'), separators=(',', ':')); os.replace(R.COST + '.tmp', R.COST)
                if len(row) == 4: S['r'][k] = {**row, 'why': str(j.get('why') or '')[:400]}
                else: S['err'].append(f'{k} ελλιπής {r.get("stop_reason")}')
                save()
            if len(row) == 4: return
    with ThreadPoolExecutor(3) as ex: list(ex.map(one, [(o['id'], v, o[v]) for o in T for v in 'AB']))
    S['done'] = 1; save()
def start(R):
    time.sleep(20)
    try: run(R)
    except Exception as e: print('aitest', type(e).__name__, e)
