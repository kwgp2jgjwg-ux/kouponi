#!/bin/bash
# SmartBet πράκτορας: κατεβάζει τον κώδικα και, αν άλλαξε (ή αν η προηγούμενη εφαρμογή απέτυχε),
# τρέχει το deploy/apply.sh. Γράφει την κατάσταση στο /var/www/smartbet/status.json
# (φαίνεται στο http://<IP>/status.json – χωρίς κωδικούς ή προσωπικά στοιχεία).
set -uo pipefail
DIR=/opt/smartbet
STATE=/var/lib/smartbet-agent; mkdir -p "$STATE"
LOG="$STATE/last.log"
cd "$DIR" || exit 1
git fetch -q origin main 2>>"$LOG" || git fetch -q origin 2>>"$LOG"
NEW=$(git rev-parse origin/main 2>/dev/null || git rev-parse FETCH_HEAD)
OLD=$(cat "$STATE/applied" 2>/dev/null || echo none)
RES=$(cat "$STATE/result" 2>/dev/null || echo none)
if [ "$NEW" != "$OLD" ] || [ "$RES" != "ok" ]; then
  git reset -q --hard "$NEW"
  install -m 0755 "$DIR/deploy/agent.sh" /usr/local/sbin/smartbet-agent
  if timeout 1500 bash "$DIR/deploy/apply.sh" >"$LOG" 2>&1; then echo ok >"$STATE/result"; else echo fail >"$STATE/result"; fi
  echo "$NEW" >"$STATE/applied"
fi
python3 - "$NEW" "$(cat "$STATE/result")" "$LOG" <<'PY'
import json, sys, os, shutil, time, subprocess
commit, result, log = sys.argv[1:4]
tail = open(log, errors='replace').read()[-1500:] if os.path.exists(log) else ''
du = shutil.disk_usage('/')
up = float(open('/proc/uptime').read().split()[0])
svc = {}
for s in ('smartbet-agent.timer', 'caddy', 'smartbet-live', 'smartbet-fs', 'smartbet-recv', 'smartbet-notify', 'smartbet-f24'):
    r = subprocess.run(['systemctl', 'is-active', s], capture_output=True, text=True)
    svc[s] = r.stdout.strip()
out = {'at': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'commit': commit[:10], 'apply': result, 'uptime_h': round(up / 3600, 1),
       'disk_free_gb': round(du.free / 1e9, 1), 'mem': open('/proc/meminfo').read().split('\n')[2].split()[1] + ' kB avail',
       'services': svc, 'log_tail': tail}
try:   # κωδικοί πρόσβασης: μόνο ονόματα και κατάσταση, ποτέ οι κωδικοί
    import re as _re
    U = json.load(open('/var/lib/smartbet/users.json', encoding='utf-8')).get('codes', {})
    acc = {'codes': [{'letters': (_re.match(r'[A-Z]*', k).group(0)), 'on': bool(r.get('on')), 'admin': bool(r.get('admin')), 'seen': r.get('seen'), 'logins': r.get('logins', 0)} for k, r in U.items()]}
except Exception as e: acc = {'codes': None, 'err': str(e)[:80]}
try: acc['fails'] = json.load(open('/var/lib/smartbet/login_fails.json', encoding='utf-8'))
except Exception: acc['fails'] = []
out['access'] = acc
try:   # κατανάλωση AI ανά ημέρα και ανά λειτουργία (μόνο αριθμοί)
    from collections import defaultdict
    U2 = defaultdict(lambda: defaultdict(lambda: [0, 0, 0, 0]))
    for ln in open('/var/lib/smartbet/ai_usage.log', errors='replace'):
        try: r = json.loads(ln)
        except Exception: continue
        x = U2[r.get('at', '')[:10]][r.get('tool', '?')]
        x[0] += 1; x[1] += r.get('in') or 0; x[2] += r.get('out') or 0; x[3] += r.get('search') or 0
    out['ai_usage'] = {d: {t: dict(zip(('calls', 'in', 'out', 'search'), v)) for t, v in sorted(T.items())} for d, T in sorted(U2.items())[-10:]}
except Exception as e: out['ai_usage'] = {'err': str(e)[:80]}
try: out['ai_cost'] = json.load(open('/var/lib/smartbet/ai_cost.json'))
except Exception: out['ai_cost'] = None
p = '/var/www/smartbet/status.json'
os.makedirs('/var/www/smartbet', exist_ok=True)
json.dump(out, open(p + '.tmp', 'w'), ensure_ascii=False, indent=1); os.replace(p + '.tmp', p)
PY
