#!/bin/sh
# kindle-os : récupère les écrans régénérés par GitHub quelques dizaines de secondes après la demande.
DIR=/mnt/us/kindle-os
RAW=https://raw.githubusercontent.com/omarBarberousse/kindle-os/main
case "$(date +%H%M)" in 05??|06??|07??|080?|081?|082?) PH=matin;; 083?|084?|085?|09??|1[0-7]??) PH=jour;; *) PH=soir;; esac
OLD=$(md5sum "$DIR/dashboard_$PH.png" 2>/dev/null | cut -d' ' -f1)
i=0
while [ $i -lt 12 ]; do
  sleep 12
  T=$(date +%s)
  if curl -fsSL -m 25 -o "$DIR/new2.png" "$RAW/dashboard_$PH.png?t=$T" 2>/dev/null \
     && [ "$(wc -c < "$DIR/new2.png")" -gt 5000 ]; then
    NEW=$(md5sum "$DIR/new2.png" | cut -d' ' -f1)
    if [ "$NEW" != "$OLD" ]; then
      mv "$DIR/new2.png" "$DIR/dashboard_$PH.png"
      curl -fsSL -m 25 -o "$DIR/new2.lay" "$RAW/layout_$PH.txt?t=$T" 2>/dev/null && mv "$DIR/new2.lay" "$DIR/layout_$PH.txt"
      for P in matin jour soir; do
        [ "$P" = "$PH" ] && continue
        curl -fsSL -m 25 -o "$DIR/new2.png" "$RAW/dashboard_$P.png?t=$T" 2>/dev/null && [ "$(wc -c < "$DIR/new2.png")" -gt 5000 ] && mv "$DIR/new2.png" "$DIR/dashboard_$P.png"
        curl -fsSL -m 25 -o "$DIR/new2.lay" "$RAW/layout_$P.txt?t=$T" 2>/dev/null && mv "$DIR/new2.lay" "$DIR/layout_$P.txt"
      done
      echo "ecrans rafraichis en differe" >> "$DIR/debug.txt"
      break
    fi
  fi
  rm -f "$DIR/new2.png"
  i=$((i+1))
done
rm -f "$DIR/new2.png"
[ "$1" = "wifioff" ] && lipc-set-prop com.lab126.cmd wirelessEnable 0 2>/dev/null
exit 0
