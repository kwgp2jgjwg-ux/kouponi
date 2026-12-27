"""ΔΟΚΙΜΗ (27/12): 1-Χ-2 ΟΠΑΠ από το κουπόνι του sportbet.gr, με το οκ τους (το πήρε ο χρήστης, για όλες τις μέρες).
Λέει ποιος είναι, διαβάζει αραιά και σταματά αν η σελίδα ζητήσει έλεγχο. Γράφει μόνο data/spb_probe.json· η εφαρμογή δεν το διαβάζει."""
import gzip, html, json, os, re, time, urllib.error, urllib.parse, urllib.request
WWW, LIB = '/var/www/smartbet', '/var/lib/smartbet'; URL = 'https://sportbet.gr/kouponi-stoixima-opap/'; OUT = f'{WWW}/data/spb_probe.json'; RAW = f'{LIB}/spb_raw.html'; TRY = f'{LIB}/spb_try.json'; VER = 2

def get(u):
    """(κωδικός, κείμενο) — χωρίς να παριστάνει browser"""
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'SmartBet/1.0 (private coupon app)', 'Accept-Encoding': 'gzip', 'Accept-Language': 'el'}), timeout=40); b = r.read(8_000_000)
        return r.status, (gzip.decompress(b) if r.headers.get('Content-Encoding') == 'gzip' else b).decode('utf-8', 'replace')
    except urllib.error.HTTPError as e: return e.code, e.read(3000).decode('utf-8', 'replace')
    except Exception as e: return 0, f'{type(e).__name__} {str(e)[:150]}'

def rows(h):
    """γραμμές κουπονιού της σελίδας: [αριθμός ΟΠΑΠ, κωδικός, ώρα, γηπεδούχος, φιλοξενούμενη, διοργάνωση, [1, Χ, 2], αγορές, κατάσταση]"""
    out = []; T = lambda x: re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', x))).strip()
    for m in re.finditer(r'<tr class="m\b[^"]*"([^>]*)>(.*?)</tr>', h, re.S):
        a, b = m[1], m[2]; g = lambda k: html.unescape((re.search(k + r'="([^"]*)"', a) or [0, ''])[1])
        c = re.search(r'class="mcd">\s*#?(\d+)', b); t = re.search(r'class="mtm">\s*(\d\d:\d\d)', b); lg = re.search(r'<td class="lg[^"]*" title="([^"]*)"', b)
        tn = [T(x) for x in re.findall(r'<span class="tn">(.*?)</span>', b, re.S)]; od = [T(x) for x in re.findall(r'<td class="o\b[^"]*">(.*?)</td>', b, re.S)]
        try: mk = json.loads(g('data-mkt') or '{}')
        except ValueError: mk = {}
        out.append([g('data-eid'), int(c[1]) if c else 0, t[1] if t else '', tn[0] if tn else '', tn[1] if len(tn) > 1 else '', html.unescape(lg[1]) if lg else '', od, mk, g('data-f'), g('data-ko')])
    return out

def probe():
    """όλες οι μέρες που δείχνει η σελίδα, μία φορά, με παύση ανάμεσα"""
    try: T = json.load(open(TRY))
    except Exception: T = {}
    if T.get('v') == VER: return
    json.dump({'v': VER}, open(TRY, 'w')); st, h = get(URL); O = {'at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'days': {}}
    days = sorted(set(re.findall(r'kday=(\d{4}-\d\d-\d\d)', h))) if st == 200 else []
    for d in days:
        time.sleep(4); st, h = get(f'{URL}?kday={d}')
        O['days'][d] = {'st': st, 'size': len(h), 'more': [x[:300] for x in re.findall(r'<[^>]*data-(?:rest|limit|n)=[^>]*>', h)][:4], 'rows': rows(h) if st == 200 else []}
        if st != 200: break
    json.dump(O, open(OUT + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False); os.replace(OUT + '.tmp', OUT); print('spb δοκιμή 2', {d: len(v['rows']) for d, v in O['days'].items()}, flush=True)
