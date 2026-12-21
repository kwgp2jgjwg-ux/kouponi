#!/bin/bash
# SmartBet – πρώτη εγκατάσταση του σέρβερ (τρέχει μία φορά από το cloud-config, ως root).
# Στήνει: χρήστη εφαρμογής, firewall, αυτόματες ενημερώσεις ασφαλείας και τον «πράκτορα»
# που κάθε 5 λεπτά κατεβάζει τον κώδικα από το GitHub και τον εφαρμόζει.
set -uo pipefail
export DEBIAN_FRONTEND=noninteractive
APT="apt-get -o DPkg::Lock::Timeout=900 -y"
con(){ echo "SMARTBET: $*" | tee -a /dev/console /dev/tty1 >/dev/null 2>&1 || true; }
retry(){ for i in 1 2 3 4 5; do "$@" && return 0; echo "ξαναδοκιμή ($i): $*"; sleep 30; done; return 1; }
REPO=https://github.com/kwgp2jgjwg-ux/kouponi
DIR=/opt/smartbet

con "1/4 ξεκίνησε η εγκατάσταση"
retry $APT update
retry $APT install git ufw fail2ban unattended-upgrades python3 python3-venv curl ca-certificates caddy || con "ΣΦΑΛΜΑ: η εγκατάσταση πακέτων απέτυχε"
con "2/4 πακέτα εντάξει"
dpkg-reconfigure -f noninteractive unattended-upgrades || true

id sbapp >/dev/null 2>&1 || useradd --system --create-home --home-dir /var/lib/smartbet --shell /usr/sbin/nologin sbapp
mkdir -p /var/www/smartbet && chown sbapp:sbapp /var/www/smartbet

[ -d "$DIR/.git" ] || git clone --depth 20 "$REPO" "$DIR"
git config --global --add safe.directory "$DIR"

# Firewall: μόνο SSH (για ώρα ανάγκης) και ιστοσελίδα (80/443)
ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp
ufw allow 80/tcp
ufw allow 443/tcp
ufw --force enable
con "3/4 firewall εντάξει"

# Ο πράκτορας: κάθε 5 λεπτά
install -m 0755 "$DIR/deploy/agent.sh" /usr/local/sbin/smartbet-agent
cat > /etc/systemd/system/smartbet-agent.service <<'UNIT'
[Unit]
Description=SmartBet – ενημέρωση κώδικα από GitHub
After=network-online.target
Wants=network-online.target
[Service]
Type=oneshot
ExecStart=/usr/local/sbin/smartbet-agent
UNIT
cat > /etc/systemd/system/smartbet-agent.timer <<'UNIT'
[Unit]
Description=SmartBet – πράκτορας κάθε 5 λεπτά
[Timer]
OnBootSec=1min
OnUnitActiveSec=5min
Persistent=true
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable --now smartbet-agent.timer
/usr/local/sbin/smartbet-agent || true
con "4/4 ΤΕΛΟΣ – αποτέλεσμα: $(cat /var/lib/smartbet-agent/result 2>/dev/null || echo άγνωστο)"
echo "SmartBet bootstrap: OK"
