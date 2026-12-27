"""ΔΟΚΙΜΗ (27/12): 1-Χ-2 ΟΠΑΠ από το κουπόνι του sportbet.gr, με το οκ τους (το πήρε ο χρήστης, για όλες τις μέρες).
Λέει ποιος είναι, διαβάζει αραιά και σταματά αν η σελίδα ζητήσει έλεγχο. Γράφει μόνο data/spb_probe.json· η εφαρμογή δεν το διαβάζει."""
import gzip, json, os, re, time, urllib.error, urllib.parse, urllib.request
WWW, LIB = '/var/www/smartbet', '/var/lib/smartbet'; URL = 'https://sportbet.gr/kouponi-stoixima-opap/'; OUT = f'{WWW}/data/spb_probe.json'; RAW = f'{LIB}/spb_raw.html'; TRY = f'{LIB}/spb_try.json'; VER = 1

def get(u):
    """(κωδικός, κείμενο) — χωρίς να παριστάνει browser"""
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'SmartBet/1.0 (private coupon app)', 'Accept-Encoding': 'gzip', 'Accept-Language': 'el'}), timeout=40); b = r.read(8_000_000)
        return r.status, (gzip.decompress(b) if r.headers.get('Content-Encoding') == 'gzip' else b).decode('utf-8', 'replace')
    except urllib.error.HTTPError as e: return e.code, e.read(3000).decode('utf-8', 'replace')
    except Exception as e: return 0, f'{type(e).__name__} {str(e)[:150]}'

def probe():
    try: T = json.load(open(TRY))
    except Exception: T = {}
    if T.get('v') == VER: return
    json.dump({'v': VER}, open(TRY, 'w'))
    st, h = get(URL); O = {'at': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), 'st': st, 'size': len(h), 'chk': bool(re.search(r'challenge-platform|cf-chl|captcha', h, re.I))}
    if st == 200:
        open(RAW, 'w', encoding='utf-8').write(h); b = re.sub(r'<(script|style|svg)\b.*?</\1>', '', h, flags=re.S | re.I)
        i = b.find('Γκενκ'); O['row'] = b[max(0, i - 2500):i + 3000] if i > 0 else ''
        O['dates'] = sorted(set(re.findall(r'href="([^"]*(?:date=|2026-12-|2027-01-)[^"]*)"', h)))[:20]; O['data'] = sorted(set(re.findall(r'\b(data-[a-z-]+)=', h)))[:60]
        O['api'] = sorted(set(re.findall(r'["\'](https?:[^"\']*(?:wp-json|admin-ajax)[^"\']*)["\']', h.replace('\\/', '/'))))[:15]
        O['tabs'] = [x[:400] for x in re.findall(r'<[^>]*(?:data-date|day-tab|date)[^>]*>[^<]{0,60}', b)][:14]
    else: O['body'] = h[:600]
    json.dump(O, open(OUT + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False); os.replace(OUT + '.tmp', OUT); print('spb δοκιμή', st, len(h), flush=True)
