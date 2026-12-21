#!/bin/bash
# Μία φορά ανά έκδοση: κατεβάζει δείγματα σελίδων (δημόσιες σελίδες) για να γραφτεί ο κώδικας ανάγνωσης.
OUT=/var/www/smartbet/probe; mkdir -p "$OUT"
UA="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
D=$(TZ=Europe/Athens date +%F)
get(){ curl -sL -m 30 -A "$UA" -H "Accept-Language: el-GR,el;q=0.9" -o "$OUT/$1.txt" -w "$1 %{http_code} %{size_download}\n" "$2"; }
{
get agones_day "https://www.agones.gr/?date=$D"
get agones_m_day "https://www.agones.gr/m/?date=$D"
get flash_mobi "https://www.flashscore.mobi/"
get flash_mobi_y "https://www.flashscore.mobi/?d=-1"
} > "$OUT/index.txt" 2>&1
chmod -R a+r "$OUT"
