#!/usr/bin/env python3
"""Δοκιμή: ο server ανοίγει το flashscore.com σαν κανονικός browser και κρατά τα δεδομένα που φορτώνει η ίδια η σελίδα
(προϊστορία, φόρμα, βαθμολογίες, απουσίες). Γράφει /var/www/smartbet/probe/."""
import json, os, sys, time, re
from playwright.sync_api import sync_playwright
OUT = '/var/www/smartbet/probe'; os.makedirs(OUT, exist_ok=True)
MID = sys.argv[1] if len(sys.argv) > 1 else 'nuQVhdGN'
rep = {'at': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'mid': MID, 'feeds': [], 'steps': {}}
bodies = {}
def on_resp(r):
    u = r.url
    if '/x/feed/' in u:
        name = u.split('/x/feed/')[1][:60]
        try: b = r.text()
        except Exception: b = ''
        rep['feeds'].append([r.status, name, len(b)])
        if b and len(bodies) < 40: bodies[re.sub(r'[^A-Za-z0-9_]', '_', name)] = b
with sync_playwright() as p:
    b = p.chromium.launch(args=['--disable-dev-shm-usage'])
    ctx = b.new_context(locale='en-GB', timezone_id='Europe/Athens', viewport={'width': 1280, 'height': 1600})
    pg = ctx.new_page(); pg.on('response', on_resp)
    pg.goto(f'https://www.flashscore.com/match/{MID}/', wait_until='domcontentloaded', timeout=45000)
    pg.wait_for_timeout(5000)
    for sel in ('#onetrust-reject-all-handler', 'text="I don\'t want to see gambling ads"'):
        try: pg.click(sel, timeout=3000)
        except Exception: pass
    for name, sel in (('h2h', 'a[href*="/h2h/"]'), ('h2h_home', 'a[href*="h2h/home"]'), ('h2h_away', 'a[href*="h2h/away"]'),
                      ('standings', 'a[href*="/standings/"]'), ('table_home', 'a[href*="table/home"]'), ('table_away', 'a[href*="table/away"]'),
                      ('form', 'a[href*="standings/form"]')):
        try:
            pg.click(sel, timeout=5000); pg.wait_for_timeout(3500)
            if name.startswith('h2h'):
                for _ in range(3):
                    try: pg.click('button:has-text("Show more")', timeout=1500); pg.wait_for_timeout(1000)
                    except Exception: break
            txt = pg.inner_text('body'); open(f'{OUT}/fs_{name}.txt', 'w').write(txt[:60000])
            rep['steps'][name] = {'ok': True, 'url': pg.url[-60:], 'chars': len(txt)}
        except Exception as e:
            rep['steps'][name] = {'ok': False, 'err': str(e)[:160]}
    b.close()
for k, v in bodies.items(): open(f'{OUT}/feed_{k}.txt', 'w').write(v[:200000])
json.dump(rep, open(f'{OUT}/fs_report.json', 'w'), indent=1, ensure_ascii=False)
print(json.dumps(rep)[:400])
