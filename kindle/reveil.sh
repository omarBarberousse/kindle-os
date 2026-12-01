#!/bin/sh
# Écouteur : dessine le tableau sur l'écran verrouillé, et l'ouvre au réveil.
DIR=/mnt/us/kindle-os
LOG=/mnt/us/kindle-os/reveil.txt
MEM=/tmp/kos_reveil.log
FBINK=/mnt/us/libkh/bin/fbink
IMG=/mnt/us/kindle-os/dashboard.png
LAYF=/mnt/us/kindle-os/layout.txt

# image et structure de la phase en cours (matin / journée / soir)
choisir() {
  case "$(date +%H%M)" in
    05??|06??|07??|080?|081?|082?) P=matin;;
    083?|084?|085?|09??|1[0-7]??) P=jour;;
    *) P=soir;;
  esac
  if [ -s "$DIR/dashboard_$P.png" ] && [ -s "$DIR/layout_$P.txt" ]; then
    IMG=$DIR/dashboard_$P.png; LAYF=$DIR/layout_$P.txt
    echo "$P" > "$DIR/phase_aff"
  else
    IMG=$DIR/dashboard.png; LAYF=$DIR/layout.txt
    : > "$DIR/phase_aff"
  fi
}
echo $$ > /tmp/kos_listener.pid

# journal double : mémoire (toujours) + Kindle (si monté)
jr() {
  echo "$(date +%T) $*" >> "$MEM"
  echo "$(date +%T) $*" >> "$LOG" 2>/dev/null
  sync 2>/dev/null
}

usb_actif() { [ "$(lipc-get-prop com.lab126.volumd userstorageIsAvailable 2>/dev/null)" = "0" ]; }


# Heure et batterie (voir tdb.sh).
horloge() {
  CK=$DIR/clk
  [ -s "$CK/clock.txt" ] || return 0
  XH=$(awk '$1=="h"{print $2}' "$CK/clock.txt"); YH=$(awk '$1=="h"{print $3}' "$CK/clock.txt")
  XM=$(awk '$1=="m"{print $2}' "$CK/clock.txt"); XB=$(awk '$1=="b"{print $2}' "$CK/clock.txt")
  [ -s "$CK/h_$(date +%H).png" ] && "$FBINK" -q -b -g file="$CK/h_$(date +%H).png",x=$XH,y=$YH
  [ -s "$CK/m_$(date +%M).png" ] && "$FBINK" -q -b -g file="$CK/m_$(date +%M).png",x=$XM,y=$YH
  B=$(lipc-get-prop com.lab126.powerd battLevel 2>/dev/null)
  case "$B" in ''|*[!0-9]*) return 0;; esac
  CH=$(lipc-get-prop com.lab126.powerd isCharging 2>/dev/null)
  S=$(( (B + 2) / 5 * 5 )); [ $S -gt 100 ] && S=100
  if [ "$CH" = 1 ]; then BF="$CK/bc_$S.png"; else BF="$CK/b_$S.png"; fi
  [ -s "$BF" ] && "$FBINK" -q -b -g file="$BF",x=$XB,y=$YH
}

veille() {
  usb_actif && { jr "  veille ignoree (usb)"; return; }
  choisir
  [ -f "$IMG" ] || { jr "  veille ignoree (pas d'image)"; return; }
  # dessin détaché : si fbink se bloque pendant l'endormissement,
  # l'écouteur reste libre de voir le réveil
  (
    sleep 1
    "$FBINK" -q -b -g file="$IMG"; recents; horloge; "$FBINK" -q -f -s
    sleep 3
    "$FBINK" -q -b -g file="$IMG"; recents; horloge; "$FBINK" -q -s
    jr "  veille: fini"
  ) &
  D=$!
  ( sleep 25; kill -9 $D 2>/dev/null; pkill -9 fbink 2>/dev/null ) &
  jr "  veille: dessin lance"
}

# Réapplique les cases cochées à l'instant : l'image venue de GitHub
# a jusqu'à deux minutes de retard sur ce que l'on vient de toucher.
recents() {
  [ -f "$DIR/recent.txt" ] || return 0
  N=$(date +%s)
  while read ts k i dn; do
    [ -n "$ts" ] || continue
    [ $((N - ts)) -lt 3600 ] || continue
    SF="$DIR/rows_$k${i}_$dn.png"
    [ -s "$SF" ] || continue
    Y0=$(awk -v k="$k" -v i="$i" '$1==k && $2==i {print $3}' "$LAYF" 2>/dev/null)
    [ -n "$Y0" ] && "$FBINK" -q -b -g file="$SF",x=0,y=$((Y0 + 2))
  done < "$DIR/recent.txt"
}

reveil() {
  usb_actif && { jr "  reveil ignore (usb)"; return; }
  choisir
  pkill -9 fbink 2>/dev/null
  # le tableau tourne encore : inutile de le relancer, il suffit de le redessiner
  if [ -f "$DIR/en_cours" ] && kill -0 "$(cat "$DIR/en_cours" 2>/dev/null)" 2>/dev/null; then
    case "$(cat "$DIR/ecran" 2>/dev/null)" in
      obj) F=$DIR/objectifs.png;;
      lib) F=$DIR/biblio.png;;
      veille) F=$DIR/veille.png;;
      *) F=$IMG;;
    esac
    if [ -f "$F" ]; then
      sleep 2
      "$FBINK" -q -b -g file="$F"
      [ "$F" = "$IMG" ] && { recents; horloge; }
      "$FBINK" -q -f -s
      jr "  tableau deja ouvert, redessine ($F)"
      return
    fi
  fi
  APP=$(lipc-get-prop com.lab126.appmgrd activeApp 2>/dev/null)
  jr "  activeApp=$APP"
  case "$APP" in
    *reader*|*koreader*|*kpvbooklet*) jr "  reveil ignore (lecture)"; return;;
  esac
  jr "  lance tableau"
  ( sh /tmp/kos_dash.sh reveil >/dev/null 2>&1 & echo $! > /tmp/kos_dash.pid )
}

# Une nouvelle version de l'écouteur est arrivée de GitHub : on passe la main
# à un relais détaché, qui arrête celui-ci et lance la nouvelle.
nouvelle_version() {
  [ "$(md5sum < "$DIR/reveil.sh" 2>/dev/null)" = "$(md5sum < /tmp/kos_reveil.sh)" ] && return 0
  sh -n "$DIR/reveil.sh" 2>/dev/null || return 0
  jr "  nouvelle version de l'ecouteur, relance"
  cp "$DIR/reveil.sh" /tmp/kos_reveil.sh
  VIEUX=$$
  nohup setsid sh -c "sleep 2; kill $VIEUX 2>/dev/null; pkill -f 'lipc-wait-event -m com.lab126.powerd'; sleep 1; exec sh /tmp/kos_reveil.sh" >/dev/null 2>&1 &
}

# boucle extérieure : si lipc-wait-event s'arrête (veille profonde), on le relance
while true; do
  jr "== ecouteur en attente"
  LAST=0
  lipc-wait-event -m com.lab126.powerd goingToScreenSaver,outOfScreenSaver 2>/dev/null | while read l; do
    NOW=$(date +%s)
    jr "$l"
    case "$l" in
      goingToScreenSaver*) veille;;
      outOfScreenSaver*)
        [ $((NOW - LAST)) -lt 8 ] && { jr "  reveil ignore (trop tot)"; continue; }
        LAST=$NOW
        reveil
        nouvelle_version;;
    esac
  done
  jr "== lipc-wait-event arrete, relance dans 3 s"
  sleep 3
done
