#!/bin/sh
# Name: Tableau au réveil : ACTIVER
# Author: Kindle OS
# Icon: /mnt/us/kindle-os/icone-reveil.png
LOG=/mnt/us/kindle-os/reveil.txt
FBINK=/mnt/us/libkh/bin/fbink
# garde le journal mémoire du test précédent
[ -f /tmp/kos_reveil.log ] && cp /tmp/kos_reveil.log /mnt/us/kindle-os/reveil-prec.txt
[ -f /tmp/kos_listener.pid ] && kill "$(cat /tmp/kos_listener.pid)" 2>/dev/null
pkill -f kos_reveil.sh 2>/dev/null
pkill -f "lipc-wait-event -m com.lab126.powerd" 2>/dev/null
sleep 1
echo "activer $(date)" > "$LOG"
: > /tmp/kos_reveil.log
cp /mnt/us/kindle-os/reveil.sh /tmp/kos_reveil.sh
cp /mnt/us/documents/tableau-de-bord.sh /tmp/kos_dash.sh
sync
nohup setsid sh /tmp/kos_reveil.sh >/dev/null 2>&1 &
sleep 1
"$FBINK" -q -c
"$FBINK" -q -y 8 -m "Reveil active."
"$FBINK" -q -y 10 -m "Verrouille, attends 20 s, deverrouille."
sleep 4
lipc-set-prop com.lab126.appmgrd start app://com.lab126.booklet.home
