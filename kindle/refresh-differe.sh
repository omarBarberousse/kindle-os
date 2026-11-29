#!/bin/sh
# Récupère l'écran régénéré par GitHub quelques dizaines de secondes après la demande.
DIR=/mnt/us/kindle-os
RAW=https://raw.githubusercontent.com/omarBarberousse/kindle-os/main
OLD=$(md5sum "$DIR/dashboard.png" 2>/dev/null | cut -d' ' -f1)
i=0
while [ $i -lt 12 ]; do
  sleep 12
  if curl -fsSL -m 25 -o "$DIR/new2.png" "$RAW/dashboard.png?t=$(date +%s)" 2>/dev/null \
     && [ "$(wc -c < "$DIR/new2.png")" -gt 5000 ]; then
    NEW=$(md5sum "$DIR/new2.png" | cut -d' ' -f1)
    if [ "$NEW" != "$OLD" ]; then
      mv "$DIR/new2.png" "$DIR/dashboard.png"
      curl -fsSL -m 25 -o "$DIR/new2.lay" "$RAW/layout.txt?t=$(date +%s)" 2>/dev/null && mv "$DIR/new2.lay" "$DIR/layout.txt"
      echo "ecran rafraichi en differe" >> "$DIR/debug.txt"
      break
    fi
  fi
  rm -f "$DIR/new2.png"
  i=$((i+1))
done
rm -f "$DIR/new2.png"
[ "$1" = "wifioff" ] && lipc-set-prop com.lab126.cmd wirelessEnable 0 2>/dev/null
exit 0
