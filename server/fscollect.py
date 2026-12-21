#!/usr/bin/env python3
"""SmartBet – συλλογή στοιχείων από το flashscore.com για κάθε αγώνα του κουπονιού.
Ο server ανοίγει τη σελίδα του αγώνα σαν κανονικός browser (Chrome χωρίς οθόνη) και κρατά ό,τι φορτώνει η ίδια η σελίδα:
όλους τους πρόσφατους αγώνες των δύο ομάδων (με διοργάνωση, έδρα/εκτός, σκορ), όλη την προϊστορία, απουσίες, προεπισκόπηση.
Γράφει /var/www/smartbet/fsd/<id>.json και fsd/map.json ({ "D|κωδικός ΟΠΑΠ": id }). Τρέχει συνεχώς (υπηρεσία smartbet-fs)."""
import json, os, re, sys, time, traceback
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import engine as E

WWW = '/var/www/smartbet'; OUT = f'{WWW}/fsd'; os.makedirs(OUT, exist_ok=True)
PER_LOOP = int(os.environ.get('SB_FS_PER_LOOP', '40'))

def ath_now():
    u = datetime.now(timezone.utc)
    def last_sun(y, m):
        d = datetime(y, m + 1, 1, 1, tzinfo=timezone.utc) - timedelta(days=1)
        return d - timedelta(days=(d.weekday() + 1) % 7)
    return u + timedelta(hours=3 if last_sun(u.year, 3) <= u < last_sun(u.year, 10) else 2)

def load(p, d=None):
    try: return json.load(open(p, encoding='utf-8'))
    except Exception: return d

def save(p, v):
    json.dump(v, open(p + '.tmp', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':')); os.replace(p + '.tmp', p)

# ---------- αντιστοίχιση κουπονιού (ελληνικά ονόματα, Agones) ↔ Flashscore (αγγλικά) ----------
def mapping(coupons, live_days, old):
    out = dict(old)
    for d, c in coupons.items():
        rows = live_days.get(d) or []
        if not rows: continue
        for m in c.get('matches') or []:
            key = f"{d}|{m['c']}"
            if key in out: continue
            best, second = None, 0
            for r in rows:
                sh, sa = E.sim_mb(r['h'], m['h']), E.sim_mb(r['a'], m['a'])
                v = min(sh, sa) + (0.15 if r.get('t') == m['t'] else (-0.3 if r.get('t') else 0)); tot = sh + sa
                k = v + 0.5 * tot
                if not best or k > best[0]: second = best[0] if best else second; best = (k, v, tot, r)
                elif k > second: second = k
            if best and (best[1] >= 0.5 or (best[2] >= 1.2 and best[1] >= 0.45)) and best[0] - second >= 0.1:
                out[key] = best[3]['id']
    return out

# ---------- ανάλυση του feed προϊστορίας (df_hh) ----------
def parse_hh(txt):
    secs, sec, blk = {}, None, None
    for rec in txt.split('¬~'):
        f = {}
        for kv in rec.split('¬'):
            if '÷' in kv: k, v = kv.split('÷', 1); f.setdefault(k, v)
        if 'KA' in f: sec = f['KA']; secs[sec] = {}; continue
        if 'KB' in f: blk = f['KB']; secs.setdefault(sec, {})[blk] = []; continue
        if 'KC' in f and sec is not None and blk is not None:
            try: hg, ag = int(f.get('KU', '')), int(f.get('KT', ''))
            except ValueError: continue
            secs[sec][blk].append({'ts': int(f['KC']), 'id': f.get('KP'), 'comp': f.get('KF'), 'cc': f.get('KH'), 'ci': f.get('KI'),
                                   'h': f.get('KJ', '').lstrip('*'), 'a': f.get('KK', '').lstrip('*'), 'hid': f.get('UQ'), 'aid': f.get('UO'),
                                   'hg': hg, 'ag': ag, 'r': f.get('WIS'), 'side': f.get('KS'), 'et': f.get('KM')})
    return secs

JS_ABSENT = r"""() => {
 const out = {};
 for (const lab of ['Will not play', 'Questionable']) {
  const el = [...document.querySelectorAll('div,span')].find(e => e.childElementCount === 0 && e.textContent.trim() === lab);
  if (!el) continue;
  const box = el.parentElement && el.parentElement.parentElement;
  const cols = box ? [...box.children].filter(c => c !== el.parentElement) : [];
  const take = col => [...col.querySelectorAll('a[href*="/player/"]')].map(a => {
     const row = a.closest('div').parentElement; const t = (row ? row.innerText : a.textContent).split('\n').map(s => s.trim()).filter(Boolean);
     return {n: a.textContent.trim(), why: t.filter(s => s !== a.textContent.trim()).join(' ')} });
  const lists = box ? [...(box.querySelector('div') ? box.children : [])] : [];
  // στήλες: γηπεδούχος | φιλοξενούμενος (όταν υπάρχουν δύο)
  const holder = el.parentElement.nextElementSibling || (el.nextElementSibling);
  const sides = holder ? [...holder.children] : [];
  out[lab] = {cols: sides.map(c => ({cls: c.className, p: take(c)})), all: holder ? take(holder) : []};
 }
 const bc = document.querySelector('nav[aria-label="Breadcrumbs"]');
 const art = document.querySelector('article');
 return {absent: out, bc: bc ? bc.innerText.replace(/\n+/g, ' > ') : '', preview: art ? art.innerText.slice(0, 5000) : ''};
}"""

def scrape(pg, mid):
    got = {}
    def on_resp(r):
        u = r.url
        if '/x/feed/df_hh_1_' + mid in u or '/x/feed/df_to_1_' + mid in u:
            try: got['hh' if 'df_hh' in u else 'to'] = r.text()
            except Exception: pass
    pg.on('response', on_resp)
    try:
        pg.goto(f'https://www.flashscore.com/match/{mid}/', wait_until='domcontentloaded', timeout=45000)
        for _ in range(25):
            if 'hh' in got: break
            pg.wait_for_timeout(1000)
        pg.wait_for_timeout(1500)
        info = pg.evaluate(JS_ABSENT)
        title = pg.title()
    finally:
        pg.remove_listener('response', on_resp)
    if 'hh' not in got: raise RuntimeError('χωρίς προϊστορία')
    secs = parse_hh(got['hh'])
    return {'mid': mid, 'at': ath_now().strftime('%Y-%m-%dT%H:%M'), 'title': title[:120], 'bc': info.get('bc', ''),
            'hh': secs, 'absent': info.get('absent', {}), 'preview': info.get('preview', '')}

def due(d, m, mid, now):
    p = f'{OUT}/{mid}.json'
    if not os.path.exists(p): return 0  # πρώτα όσα δεν έχουν τίποτα
    ko = datetime.fromisoformat(f"{d}T{m['t']}:00")
    age = (time.time() - os.path.getmtime(p)) / 3600
    left = (ko - now).total_seconds() / 3600
    if left < -0.2: return None  # ξεκίνησε: δεν ξανανοίγουμε
    if left < 3 and age > 1: return 1  # απουσίες κοντά στην έναρξη
    if age > 12: return 2
    return None

def loop():
    from playwright.sync_api import sync_playwright
    while True:
        try:
            now = ath_now().replace(tzinfo=None)
            B = (load(f'{WWW}/data/bundle.json', {}) or {}).get('docs') or {}
            days = [(now.date() + timedelta(days=i)).isoformat() for i in (0, 1)]
            coupons = {d: B.get(f'coupons/{d}') for d in days if B.get(f'coupons/{d}')}
            live = (load(f'{WWW}/live.json', {}) or {}).get('days') or {}
            M = mapping(coupons, live, load(f'{OUT}/map.json', {}) or {})
            M = {k: v for k, v in M.items() if k[:10] >= days[0]}
            save(f'{OUT}/map.json', M)
            todo = []
            for d, c in coupons.items():
                for m in c.get('matches') or []:
                    mid = M.get(f"{d}|{m['c']}")
                    if not mid: continue
                    pr = due(d, m, mid, now)
                    if pr is None: continue
                    euro = 0 if E.is_euro(m['l']) else 1
                    todo.append((pr, euro, d, m['t'], m['c'], mid))
            todo.sort()
            done, errs = 0, []
            if todo:
                with sync_playwright() as p:
                    b = p.chromium.launch(args=['--disable-dev-shm-usage'])
                    ctx = b.new_context(locale='en-GB', timezone_id='Europe/Athens', viewport={'width': 1280, 'height': 1600})
                    ctx.route(re.compile(r'.*\.(png|jpg|jpeg|gif|webp|woff2?|mp4)(\?.*)?$'), lambda r: r.abort())
                    pg = ctx.new_page()
                    for pr, eu, d, t, c, mid in todo[:PER_LOOP]:
                        try:
                            v = scrape(pg, mid); v['date'] = d; v['code'] = c
                            save(f'{OUT}/{mid}.json', v); done += 1
                        except Exception as e:
                            errs.append(f'{d}|{c}|{mid}: {str(e)[:120]}')
                        time.sleep(3)
                    b.close()
            have = sum(1 for k, v in M.items() if os.path.exists(f'{OUT}/{v}.json'))
            total = sum(len(c.get('matches') or []) for c in coupons.values())
            save(f'{OUT}/status.json', {'at': ath_now().strftime('%Y-%m-%dT%H:%M'), 'coupon': total, 'mapped': len(M), 'with_data': have,
                                         'this_loop': done, 'waiting': max(0, len(todo) - done), 'errors': errs[-10:]})
            time.sleep(60 if len(todo) > PER_LOOP else 600)
        except Exception:
            traceback.print_exc(); time.sleep(300)

if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == 'one':
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch(args=['--disable-dev-shm-usage']); pg = b.new_page()
            v = scrape(pg, sys.argv[2]); save(f'{OUT}/{sys.argv[2]}.json', v)
            print(json.dumps({k: (len(x) if isinstance(x, (dict, list, str)) else x) for k, x in v.items()}), json.dumps(v['absent'])[:800])
    else:
        loop()
