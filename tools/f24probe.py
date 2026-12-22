#!/usr/bin/env python3
"""Ανίχνευση: ποια κλήσεις κάνει το futbol24 για τα ζωντανά σκορ (μόνο για σχεδιασμό, γράφει δείγματα)."""
import json, sys, time
from playwright.sync_api import sync_playwright
OUT = sys.argv[1]
calls = []
with sync_playwright() as p:
    b = p.chromium.launch(args=['--disable-dev-shm-usage'])
    ctx = b.new_context(locale='en-GB', timezone_id='Europe/Athens')
    pg = ctx.new_page()
    def on_resp(r):
        u = r.url
        if 'futbol24' in u and ('/api' in u or 'json' in (r.headers.get('content-type') or '')):
            try: body = r.text()
            except Exception: body = ''
            calls.append({'url': u, 'status': r.status, 'type': r.headers.get('content-type'), 'len': len(body), 'sample': body[:3000]})
    pg.on('response', on_resp)
    ws = []
    pg.on('websocket', lambda w: ws.append(w.url))
    pg.goto('https://www.futbol24.com/', wait_until='domcontentloaded', timeout=60000)
    time.sleep(45)
    b.close()
json.dump({'calls': calls, 'ws': ws}, open(OUT, 'w'), ensure_ascii=False, indent=1)
print('f24probe', len(calls), 'κλήσεις', len(ws), 'websocket')
