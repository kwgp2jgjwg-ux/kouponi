#!/usr/bin/env python3
"""Δοκιμή: μπορεί ο server να διαβάσει το flashscore.com σαν κανονικός browser; Γράφει /var/www/smartbet/probe/."""
import json, os, sys, time
from playwright.sync_api import sync_playwright
OUT = '/var/www/smartbet/probe'; os.makedirs(OUT, exist_ok=True)
MID = sys.argv[1] if len(sys.argv) > 1 else 'nuQVhdGN'
PAGES = {'summary': '', 'h2h_overall': 'h2h/overall', 'h2h_home': 'h2h/home', 'h2h_away': 'h2h/away',
         'table_home': 'standings/table/home', 'form': 'standings/form'}
rep = {'at': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'mid': MID, 'pages': {}}
with sync_playwright() as p:
    b = p.chromium.launch(args=['--disable-dev-shm-usage'])
    ctx = b.new_context(locale='en-GB', timezone_id='Europe/Athens', viewport={'width': 1280, 'height': 1600})
    pg = ctx.new_page()
    feeds = []
    pg.on('response', lambda r: ('feed' in r.url or 'flashscore' in r.url and r.status >= 400) and len(feeds) < 60 and feeds.append([r.status, r.url[:140]]))
    base = None
    for name, frag in PAGES.items():
        t0 = time.time()
        try:
            if base is None:
                pg.goto(f'https://www.flashscore.com/match/{MID}/', wait_until='domcontentloaded', timeout=45000)
                pg.wait_for_timeout(4000)
                base = pg.url.split('#')[0]
                rep['base'] = base
                for sel in ('#onetrust-reject-all-handler', 'text="I don\'t want to see gambling ads"'):
                    try: pg.click(sel, timeout=3000)
                    except Exception: pass
            if frag:
                pg.goto(base + '#/' + frag, wait_until='domcontentloaded', timeout=45000)
            pg.wait_for_timeout(5000)
            for _ in range(3):  # «Show more» στην προϊστορία
                try: pg.click('button:has-text("Show more matches")', timeout=1500); pg.wait_for_timeout(1200)
                except Exception: break
            txt = pg.inner_text('body')
            open(f'{OUT}/fs_{name}.txt', 'w').write(txt[:80000])
            rep['pages'][name] = {'title': pg.title()[:120], 'chars': len(txt), 'sec': round(time.time() - t0, 1),
                                  'blocked': ('Just a moment' in txt) or ('Access denied' in txt)}
        except Exception as e:
            rep['pages'][name] = {'error': str(e)[:300]}
    rep['feeds'] = feeds
    b.close()
json.dump(rep, open(f'{OUT}/fs_report.json', 'w'), indent=1, ensure_ascii=False)
print(json.dumps(rep)[:500])
