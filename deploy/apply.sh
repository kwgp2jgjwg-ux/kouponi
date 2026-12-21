#!/bin/bash
# SmartBet – ό,τι πρέπει να ισχύει στον σέρβερ. Τρέχει σε κάθε νέα έκδοση του κώδικα (ως root).
# Πρέπει να μπορεί να τρέξει πολλές φορές χωρίς πρόβλημα.
set -euo pipefail
DIR=/opt/smartbet
export DEBIAN_FRONTEND=noninteractive

# Φάση 0: σελίδα κατάστασης στη θύρα 80 (μόνο το /var/www/smartbet: status.json και index.html)
install -o sbapp -g sbapp -m 0644 "$DIR/deploy/index.html" /var/www/smartbet/index.html
cat > /etc/systemd/system/smartbet-status.service <<'UNIT'
[Unit]
Description=SmartBet – σελίδα κατάστασης (θύρα 80)
After=network-online.target
[Service]
User=sbapp
AmbientCapabilities=CAP_NET_BIND_SERVICE
NoNewPrivileges=true
ExecStart=/usr/bin/python3 -m http.server 80 --directory /var/www/smartbet
Restart=always
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable smartbet-status
systemctl restart smartbet-status
echo "apply: φάση 0 OK"
