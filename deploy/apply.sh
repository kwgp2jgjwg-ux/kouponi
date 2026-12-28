#!/bin/bash
# SmartBet – ό,τι πρέπει να ισχύει στον σέρβερ. Τρέχει σε κάθε νέα έκδοση του κώδικα (ως root).
# Πρέπει να μπορεί να τρέξει πολλές φορές χωρίς πρόβλημα.
set -euo pipefail
DIR=/opt/smartbet
export DEBIAN_FRONTEND=noninteractive
HOST=136-144-254-191.sslip.io   # δωρεάν όνομα που δείχνει στην IP του σέρβερ· με αυτό παίρνει πιστοποιητικό https

install -o sbapp -g sbapp -m 0644 "$DIR/web/index.html" /var/www/smartbet/live.html
install -d -o sbapp -g sbapp /var/www/smartbet/data
[ -f "$DIR/data/bundle.json" ] && install -o sbapp -g sbapp -m 0644 "$DIR/data/bundle.json" /var/www/smartbet/data/bundle.json
install -o sbapp -g sbapp -m 0644 "$DIR/web/manifest.json" /var/www/smartbet/manifest.json
install -o sbapp -g sbapp -m 0644 "$DIR/web/proto.html" /var/www/smartbet/proto.html
install -o sbapp -g sbapp -m 0644 "$DIR/web/stats_proto.html" /var/www/smartbet/stats_proto.html
install -o sbapp -g sbapp -m 0644 "$DIR/web/stats_proto.html" /var/www/smartbet/stats.html
# αριθμός έκδοσης μέσα στη σελίδα και στο ver.json: η ανοιχτή εφαρμογή καταλαβαίνει ότι είναι παλιά και ξαναφορτώνει
APPV=$(sha256sum "$DIR/web/v3.html" | cut -c1-12)
APPT=$(mktemp); sed "s/__APPV__/$APPV/" "$DIR/web/v3.html" > "$APPT"
install -o sbapp -g sbapp -m 0644 "$APPT" /var/www/smartbet/v3.html
install -o sbapp -g sbapp -m 0644 "$DIR/web/check.html" /var/www/smartbet/check.html
install -o sbapp -g sbapp -m 0644 "$DIR/web/admin.html" /var/www/smartbet/admin.html
install -o sbapp -g sbapp -m 0644 "$DIR/web/iphone.html" /var/www/smartbet/iphone.html
rm -f /var/www/smartbet/colors.html /var/www/smartbet/xaudit.html /var/www/smartbet/preview.html
install -o sbapp -g sbapp -m 0644 "$APPT" /var/www/smartbet/index.html
echo "{\"v\": \"$APPV\"}" > "$APPT"
install -o sbapp -g sbapp -m 0644 "$APPT" /var/www/smartbet/ver.json; rm -f "$APPT"
install -o sbapp -g sbapp -m 0644 "$DIR/web/old_favs.json" /var/www/smartbet/old_favs.json
rm -f /var/www/smartbet/scantest.html
install -o sbapp -g sbapp -m 0644 "$DIR/web/app.html" /var/www/smartbet/old.html
for f in inter-greek-normal.woff2 inter-greek-italic.woff2 inter-latin-normal.woff2 inter-latin-italic.woff2 stadium.jpg; do install -o sbapp -g sbapp -m 0644 "$DIR/web/$f" "/var/www/smartbet/$f"; done   # γραμματοσειρά και φόντο (28/12)
install -o sbapp -g sbapp -m 0644 "$DIR/web/sw.js" /var/www/smartbet/sw.js
install -o sbapp -g sbapp -m 0644 "$DIR/web/icon.svg" /var/www/smartbet/icon.svg
install -o sbapp -g sbapp -m 0644 "$DIR/web/icon180.png" /var/www/smartbet/icon180.png
install -o sbapp -g sbapp -m 0644 "$DIR/web/icon512.png" /var/www/smartbet/icon512.png
install -o sbapp -g sbapp -m 0644 "$DIR/web/icon192.png" /var/www/smartbet/icon192.png

# Η παλιά απλή σελίδα (http, python) σταματά: τη θύρα 80/443 την παίρνει ο Caddy (https αυτόματα, Let's Encrypt)
if systemctl list-unit-files smartbet-status.service >/dev/null 2>&1; then
  systemctl disable --now smartbet-status 2>/dev/null || true
  rm -f /etc/systemd/system/smartbet-status.service
fi
command -v caddy >/dev/null || apt-get -o DPkg::Lock::Timeout=900 install -y caddy
cat > /etc/caddy/Caddyfile <<CADDY
$HOST {
	root * /var/www/smartbet
	encode gzip
	reverse_proxy /in/* 127.0.0.1:8091
	file_server
	header Cache-Control "no-cache"
}
CADDY
systemctl enable caddy
systemctl reload caddy 2>/dev/null || systemctl restart caddy
rm -rf /var/www/smartbet/probe
echo "apply: φάση 0 OK (https://$HOST/status.json)"
# πράκτορας κάθε 1 λεπτό (γρηγορότερες ενημερώσεις κώδικα)
if grep -q 'OnUnitActiveSec=5min' /etc/systemd/system/smartbet-agent.timer 2>/dev/null; then
  sed -i 's/OnUnitActiveSec=5min/OnUnitActiveSec=1min/' /etc/systemd/system/smartbet-agent.timer
  systemctl daemon-reload; systemctl restart smartbet-agent.timer
fi

# Φάση 1: ζωντανά σκορ (Flashscore) κάθε 60''
cat > /etc/systemd/system/smartbet-live.service <<'UNIT'
[Unit]
Description=SmartBet – ζωντανά σκορ Flashscore
After=network-online.target
Wants=network-online.target
[Service]
User=sbapp
ExecStart=/usr/bin/python3 /opt/smartbet/server/live.py
Restart=always
RestartSec=20
NoNewPrivileges=true
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable smartbet-live
systemctl restart smartbet-live
echo "apply: φάση 1 (ζωντανά σκορ) OK"

# Ζωντανά σκορ από το Futbol24 (η πιο γρήγορη πηγή), κάθε 5''
cat > /etc/systemd/system/smartbet-f24.service <<'UNIT'
[Unit]
Description=SmartBet – ζωντανά σκορ Futbol24
After=network-online.target
Wants=network-online.target
[Service]
User=sbapp
ExecStart=/usr/bin/python3 /opt/smartbet/server/f24.py
Restart=always
RestartSec=10
NoNewPrivileges=true
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable smartbet-f24
systemctl restart smartbet-f24
echo "apply: Futbol24 $(timeout 60 /usr/bin/python3 $DIR/server/f24.py once 2>&1 | tail -3 | tr "\n" " " | cut -c1-400)"

# Βήμα 1 (δοκιμή): Chrome χωρίς οθόνη για το flashscore.com
if [ ! -x /opt/sbvenv/bin/python ]; then
  apt-get -o DPkg::Lock::Timeout=900 install -y python3-venv libatomic1
  python3 -m venv /opt/sbvenv
fi
apt-get -o DPkg::Lock::Timeout=900 install -y libatomic1 >/dev/null
/opt/sbvenv/bin/pip install -q playwright
export PLAYWRIGHT_BROWSERS_PATH=/opt/pw
/opt/sbvenv/bin/python -m playwright install --with-deps chromium >/dev/null
chmod -R a+rX /opt/pw
install -d -o sbapp -g sbapp /var/www/smartbet/probe
rm -rf /var/www/smartbet/probe
install -d -o sbapp -g sbapp /var/www/smartbet/fsd
sudo -u sbapp env PLAYWRIGHT_BROWSERS_PATH=/opt/pw HOME=/tmp timeout 120 /opt/sbvenv/bin/python "$DIR/server/fscollect.py" one nuQVhdGN 2>&1 | tail -2 | cut -c1-900 || echo "fscollect one απέτυχε"
echo "apply: πρόγραμμα ομάδων: $(sudo -u sbapp env PLAYWRIGHT_BROWSERS_PATH=/opt/pw HOME=/tmp timeout 120 /opt/sbvenv/bin/python "$DIR/server/fixtures.py" probe 2>&1 | tail -2 | cut -c1-700 | tr '\n' ' ')"
cat > /etc/systemd/system/smartbet-fs.service <<'UNIT'
[Unit]
Description=SmartBet – στοιχεία αγώνων από flashscore.com
After=network-online.target
Wants=network-online.target
[Service]
User=sbapp
Environment=PLAYWRIGHT_BROWSERS_PATH=/opt/pw
Environment=HOME=/tmp
ExecStart=/opt/sbvenv/bin/python /opt/smartbet/server/fscollect.py
Restart=always
RestartSec=60
MemoryMax=1100M
Nice=10
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload; systemctl enable smartbet-fs; systemctl restart smartbet-fs
free -m | head -2
echo "apply: δοκιμή flashscore.com OK"

# Δέκτης κουπονιού Agones (στέλνει ο Chrome του χρήστη)
cat > /etc/systemd/system/smartbet-recv.service <<'UNIT'
[Unit]
Description=SmartBet – δέκτης κουπονιού Agones
After=network-online.target
[Service]
User=sbapp
ExecStart=/usr/bin/python3 /opt/smartbet/server/receiver.py
Restart=always
RestartSec=5
NoNewPrivileges=true
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload; systemctl enable smartbet-recv; systemctl restart smartbet-recv
systemctl reload caddy || systemctl restart caddy
echo "apply: δέκτης Agones OK"

# Ειδοποιήσεις push: κλειδιά VAPID (το ιδιωτικό μένει εκτός site) + υπηρεσία που στέλνει
install -d -o sbapp -g sbapp -m 0700 /var/lib/smartbet
/opt/sbvenv/bin/python -c "import pywebpush" 2>/dev/null || /opt/sbvenv/bin/pip install -q pywebpush
if [ ! -f /var/lib/smartbet/vapid_private.pem ]; then
  /opt/sbvenv/bin/python - <<'PY'
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives import serialization
k = ec.generate_private_key(ec.SECP256R1())
open('/var/lib/smartbet/vapid_private.pem', 'wb').write(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()))
PY
  chown sbapp:sbapp /var/lib/smartbet/vapid_private.pem; chmod 600 /var/lib/smartbet/vapid_private.pem
fi
/opt/sbvenv/bin/python - <<'PY'
import base64, json
from cryptography.hazmat.primitives import serialization
k = serialization.load_pem_private_key(open('/var/lib/smartbet/vapid_private.pem', 'rb').read(), None)
pub = k.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
json.dump({'key': base64.urlsafe_b64encode(pub).decode().rstrip('=')}, open('/var/www/smartbet/data/vapid.json', 'w'))
PY
chown sbapp:sbapp /var/www/smartbet/data/vapid.json
cat > /etc/systemd/system/smartbet-notify.service <<'UNIT'
[Unit]
Description=SmartBet – ειδοποιήσεις push
After=network-online.target
[Service]
User=sbapp
ExecStart=/opt/sbvenv/bin/python /opt/smartbet/server/notifier.py
Restart=always
RestartSec=20
NoNewPrivileges=true
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload; systemctl enable smartbet-notify; systemctl restart smartbet-notify
echo "apply: ειδοποιήσεις OK"
