#!/bin/bash
# SmartBet – εγκατάσταση με μία εντολή (με ορατή πρόοδο):
#   curl -fsSL https://raw.githubusercontent.com/kwgp2jgjwg-ux/kouponi/main/deploy/install.sh | sudo bash
set -uo pipefail
echo "=== SmartBet: 1/3 downloading code ==="
apt-get -o DPkg::Lock::Timeout=900 install -y git >/dev/null 2>&1 || true
[ -d /opt/smartbet/.git ] || git clone --depth 20 https://github.com/kwgp2jgjwg-ux/kouponi /opt/smartbet || { echo "ERROR: git clone failed"; exit 1; }
git -C /opt/smartbet pull -q || true
echo "=== SmartBet: 2/3 installing (5-10 minutes, please wait) ==="
bash /opt/smartbet/deploy/bootstrap.sh 2>&1 | tee /var/log/smartbet-bootstrap.log | grep -E "SMARTBET|ERROR|ξαναδοκιμή|OK" || true
echo "=== SmartBet: 3/3 check ==="
sleep 5
systemctl is-active smartbet-agent.timer caddy 2>&1 | paste -sd' '
if curl -sk -m 20 https://136-144-254-191.sslip.io/status.json | grep -q '"apply"'; then
  echo "ALL OK  ->  https://136-144-254-191.sslip.io/status.json"
else
  echo "NOT OK yet - last lines of the log:"; tail -n 15 /var/log/smartbet-bootstrap.log
fi
