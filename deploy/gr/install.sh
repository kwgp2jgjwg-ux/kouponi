#!/bin/bash
# SmartBet – ελληνικός βοηθητικός server (Pointer). Κάνει ΜΟΝΟ ένα πράγμα: επιτρέπει στον κύριο server του SmartBet
# (και σε κανέναν άλλον) να διαβάζει το Agones και τον ΟΠΑΠ από ελληνική IP. Δεν κρατά κωδικούς ή στοιχεία.
set -e
MAIN=136.144.254.191
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq tinyproxy ufw >/dev/null
cat > /etc/tinyproxy/tinyproxy.conf <<CONF
User tinyproxy
Group tinyproxy
Port 8888
Timeout 60
LogLevel Warning
MaxClients 20
Allow $MAIN
ConnectPort 443
Filter "/etc/tinyproxy/filter"
FilterURLs Off
FilterType ere
FilterDefaultDeny Yes
DisableViaHeader Yes
CONF
cat > /etc/tinyproxy/filter <<'F'
(^|\.)agones\.gr$
(^|\.)allwyn\.gr$
(^|\.)pamestoixima\.gr$
(^|\.)opap\.gr$
(^|\.)cloudflare\.com$
F
systemctl enable tinyproxy >/dev/null 2>&1
systemctl restart tinyproxy
# τείχος: SSH για όλους, η θύρα 8888 μόνο για τον κύριο server
ufw --force reset >/dev/null
ufw default deny incoming >/dev/null
ufw default allow outgoing >/dev/null
ufw allow 22/tcp >/dev/null
ufw allow from $MAIN to any port 8888 proto tcp >/dev/null
ufw --force enable >/dev/null
# αυτόματες ενημερώσεις ασφαλείας
apt-get install -y -qq unattended-upgrades >/dev/null && dpkg-reconfigure -f noninteractive unattended-upgrades >/dev/null 2>&1 || true
echo
echo "== Δοκιμή από τον ελληνικό server =="
for U in "https://agones.gr/" "https://dsob.allwyn.gr/sb/sport/soccer/coupon?onlyLive=false&marketIds=1&locale=el"; do
  C=$(curl -s -o /dev/null -m 20 -A "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36" -w "%{http_code}" "$U")
  echo "$U -> $C"
done
echo "== ΕΤΟΙΜΟ: SmartBet GR =="
