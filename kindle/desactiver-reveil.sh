#!/bin/sh
# Name: Tableau au réveil : DÉSACTIVER
# Author: Kindle OS
[ -f /tmp/kos_listener.pid ] && kill "$(cat /tmp/kos_listener.pid)" 2>/dev/null
pkill -f "lipc-wait-event -m com.lab126.powerd" 2>/dev/null
echo "desactive $(date)" >> /mnt/us/kindle-os/reveil.txt
/mnt/us/libkh/bin/fbink -q -c
/mnt/us/libkh/bin/fbink -q -y 10 -m "Reveil desactive."
sleep 3
lipc-set-prop com.lab126.appmgrd start app://com.lab126.booklet.home
