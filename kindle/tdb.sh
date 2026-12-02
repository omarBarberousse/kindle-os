#!/bin/sh
# kindle-os : tableau de bord (lancé par documents/tableau-de-bord.sh).
# Ce fichier se met à jour tout seul depuis GitHub (dossier kindle/ du dépôt).

# Affiche l'écran du jour. Touche une tâche pour la cocher/décocher
# (synchronisé avec GitHub). Touche le bas de l'écran pour quitter.

FBINK=/mnt/us/libkh/bin/fbink
DIR=/mnt/us/kindle-os
IMG=$DIR/dashboard.png
LAY=$DIR/layout.txt
TOKEN_FILE=$DIR/token.txt
REPO=omarBarberousse/kindle-os
RAW=https://raw.githubusercontent.com/$REPO/main
LOG=$DIR/debug.txt

mkdir -p "$DIR"
[ -x "$FBINK" ] || exit 1
: > "$LOG"
echo "start $(date)" >> "$LOG"
if [ "$1" = "reveil" ]; then
  sleep 2
  echo "reveil: app avant=$(lipc-get-prop com.lab126.appmgrd activeApp 2>/dev/null)" >> "$LOG"
  # libère l'écran d'accueil pour qu'il ne reçoive pas les touchers
  lipc-set-prop com.lab126.appmgrd stop app://com.lab126.booklet.home 2>/dev/null
  sleep 1
  echo "reveil: app apres=$(lipc-get-prop com.lab126.appmgrd activeApp 2>/dev/null)" >> "$LOG"
  sync
fi

NOW=$(date +%s)
T=$NOW

# Phase de la journée : matin 5 h-12 h (routine + veille), journée 12 h-18 h (listes),
# soir 18 h-5 h (lecture + routine). Chaque phase a son image et sa structure.
phase() {
  case "$(date +%H%M)" in
    05??|06??|07??|080?|081?|082?) echo matin;;
    083?|084?|085?|09??|1[0-7]??) echo jour;;
    *) echo soir;;
  esac
}
set_phase() {
  PH=$(phase)
  IMG=$DIR/dashboard_$PH.png
  LAY=$DIR/layout_$PH.txt
  # première fois après la mise à jour : pas encore de fichiers par phase
  if [ -s "$IMG" ] && [ -s "$LAY" ]; then
    echo "$PH" > "$DIR/phase_aff"
  else
    IMG=$DIR/dashboard.png; LAY=$DIR/layout.txt
    : > "$DIR/phase_aff"
  fi
}
set_phase

# états des cases d'une liste, lus dans la structure de la phase qui la porte
etats() {  # $1 = type (todo prio rm rs)  $2 = phase qui la porte
  F=$DIR/layout_$2.txt
  [ -s "$F" ] || F=$DIR/layout.txt
  awk -v k="$1" '$1==k{printf "%s%s", s, $5; s=","}' "$F" 2>/dev/null
}

# envoie un changement à GitHub ; 0 = ok
send() {  # kind idx done
  [ -f "$TOKEN_FILE" ] || return 1
  TOKEN=$(cat "$TOKEN_FILE")
  TS=$(etats todo jour); PS=$(etats prio jour); RM=$(etats rm matin); RS=$(etats rs soir)
  code=$(curl -s -m 30 -o /dev/null -w '%{http_code}' -X POST \
    -H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.github+json" \
    -d "{\"event_type\":\"toggle\",\"client_payload\":{\"kind\":\"$1\",\"i\":$2,\"done\":$3,\"todo_states\":\"$TS\",\"prio_states\":\"$PS\",\"rm_states\":\"$RM\",\"rs_states\":\"$RS\"}}" \
    "https://api.github.com/repos/$REPO/dispatches" 2>/dev/null)
  echo "send $1 $2 $3 -> $code" >> "$LOG"
  [ "$code" = "204" ]
}

# Nouveau jour : les tâches du jour repartent décochées ; nouvelle semaine : les priorités aussi.
# Noté comme des touchers récents : l'écran suit tout de suite, et la tâche réseau
# renvoie l'état à GitHub dès qu'il diffère (même mécanisme que le rattrapage).
remise() {  # $1 = types (ex. "todo rm rs")  $2 = fichier témoin  $3 = jour ou semaine courante
  if [ "$(cat "$DIR/$2" 2>/dev/null)" != "$3" ]; then
    if [ -f "$DIR/$2" ]; then
      for L in "$DIR"/layout_*.txt "$DIR/layout.txt"; do
        [ -s "$L" ] || continue
        for k in $1; do
          for i in $(awk -v k="$k" '$1==k && $5==1 {print $2}' "$L"); do
            echo "$NOW $k $i 0" >> "$DIR/recent.txt"
          done
          awk -v k="$k" '{ if ($1==k) $5=0; print }' "$L" > "$L.tmp" && mv "$L.tmp" "$L"
        done
      done
      echo "remise a zero $1" >> "$LOG"
    fi
    # nouveau jour : GitHub retire les tâches cochées hier ; on lui demande l'écran neuf
    [ "$2" = jour ] && [ -f "$DIR/$2" ] && rm -f "$DIR/last_refresh"
    echo "$3" > "$DIR/$2"
  fi
}
remise "rm rs" jour "$(date +%Y-%m-%d)"
remise "prio" semaine "$(date +%Y-%V)"

rm -f "$DIR/wifi_enabled" "$DIR/refresh_asked" "$DIR/interagi"
echo $$ > "$DIR/en_cours"
cp "$DIR/reseau.sh" /tmp/kos_reseau.sh 2>/dev/null
if [ -f "$IMG" ] && [ -s "$LAY" ]; then
  # détaché : la sortie du tableau n'attend pas la fin des téléchargements
  # double détachement : la tâche n'est plus un enfant, la sortie ne l'attend pas
  ( nohup setsid sh /tmp/kos_reseau.sh >/dev/null 2>&1 & )
  echo "reseau detache" >> "$LOG"
else
  sh /tmp/kos_reseau.sh
fi
[ -f "$IMG" ] || exit 1

echo "wifi=$(lipc-get-prop com.lab126.wifid cmState 2>/dev/null) layout=$(wc -l < "$LAY" 2>/dev/null)" >> "$LOG"

( sleep 600; kill $(pidof dd) 2>/dev/null ) &
TIMER=$!
restore() { :; }

BIB=$DIR/biblio.png
VEI=$DIR/veille.png
OBJ=$DIR/objectifs.png
BL=$DIR/biblio_layout.txt
SCREEN=home
echo home > "$DIR/ecran"

# Rafraîchit l'écran composé hors écran (-b). Sans éclair la plupart du temps ;
# un éclair tous les FLASH_TOUS changements d'écran nettoie les traces de l'encre.
FLASH_TOUS=6
NB_DOUX=0
rafraichir() {  # $1 = "flash" pour forcer l'éclair
  NB_DOUX=$((NB_DOUX + 1))
  if [ "$1" = flash ] || [ $NB_DOUX -ge $FLASH_TOUS ]; then
    NB_DOUX=0
    "$FBINK" -q -f -s
  else
    "$FBINK" -q -s
  fi
}


# Heure et batterie : petites images toutes prêtes (téléchargées par reseau.sh), posées
# dans l'espace laissé libre en haut à droite. Sans fichier, on n'affiche rien.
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

show_home() {  # $1 = "flash" pour forcer l'éclair (réveil)
  set_phase
  # tout se compose hors écran (-b), puis un seul rafraîchissement :
  # on ne voit jamais l'image de GitHub sans les cases cochées à l'instant
  "$FBINK" -q -b -g file="$IMG"
  if [ -f "$DIR/recent.txt" ]; then
    : > "$DIR/recent.new"
    while read ts k i dn; do
      [ -n "$ts" ] || continue
      [ $((NOW - ts)) -lt 3600 ] || continue
      echo "$ts $k $i $dn" >> "$DIR/recent.new"
      SF="$DIR/rows_$k${i}_$dn.png"
      [ -s "$SF" ] || continue
      Y0=$(awk -v k=$k -v i=$i '$1==k && $2==i {print $3}' "$LAY")
      [ -n "$Y0" ] && "$FBINK" -q -b -g file="$SF",x=0,y=$((Y0 + 2))
      awk -v k=$k -v i=$i -v nd=$dn '{ if ($1==k && $2==i) $5=nd; print }' "$LAY" > "$LAY.tmp" && mv "$LAY.tmp" "$LAY"
    done < "$DIR/recent.txt"
    mv "$DIR/recent.new" "$DIR/recent.txt"
  fi
  horloge
  rafraichir "$1"
  SCREEN=home
  echo home > "$DIR/ecran"
}

show_obj() {
  [ -f "$OBJ" ] || { echo "objectifs absents" >> "$LOG"; return 1; }
  "$FBINK" -q -b -g file="$OBJ"
  rafraichir
  SCREEN=obj
  echo obj > "$DIR/ecran"
}

show_veille() {
  [ -f "$VEI" ] || { echo "veille absente" >> "$LOG"; return 1; }
  "$FBINK" -q -b -g file="$VEI"
  rafraichir
  SCREEN=veille
  echo veille > "$DIR/ecran"
}

show_lib() {
  [ -f "$BIB" ] || return 1
  P=$(sqlite3 /var/local/cc.db "select p_percentFinished from Entries where p_location like '%Babylone%' limit 1" 2>/dev/null)
  ST=$(awk -v p="${P:-0}" 'BEGIN{ if (p+0 < 0) p = 0; s = int(p/5 + 0.5); if (s > 20) s = 20; print s }')
  echo "lib pct=$P step=$ST" >> "$LOG"
  BX=$(awk '$1=="bar"{print $2}' "$BL" 2>/dev/null); BY=$(awk '$1=="bar"{print $3}' "$BL" 2>/dev/null)
  BAR=$DIR/bar_$ST.png
  # la barre gardée en local est posée avant l'unique rafraîchissement : pas de second dessin
  "$FBINK" -q -b -g file="$BIB"
  [ -n "$BX" ] && [ -s "$BAR" ] && "$FBINK" -q -b -g file="$BAR",x=$BX,y=$BY
  rafraichir
  # première fois à ce pourcentage : on la télécharge, puis on la pose seule
  if [ -n "$BX" ] && [ ! -s "$BAR" ] && curl -fsSL -m 20 -o "$BAR.tmp" "$RAW/rows/bar_$ST.png?t=$(date +%s)" 2>/dev/null; then
    mv "$BAR.tmp" "$BAR"
    "$FBINK" -q -g file="$BAR",x=$BX,y=$BY
  fi
  SCREEN=lib
  echo lib > "$DIR/ecran"
}

open_book() {
  BOOK=$(sqlite3 /var/local/cc.db "select p_location from Entries where p_location like '%Babylone%' limit 1" 2>/dev/null)
  echo "open $BOOK" >> "$LOG"
  [ -n "$BOOK" ] || return 1
  lipc-set-prop com.lab126.appmgrd start "app://com.lab126.booklet.reader$BOOK" >> "$LOG" 2>&1
  sleep 5
  n=0
  while [ $n -lt 720 ]; do
    A=$(lipc-get-prop com.lab126.appmgrd activeApp 2>/dev/null)
    case "$A" in *reader*) ;; *) [ $n -gt 1 ] && break ;; esac
    sleep 5
    n=$((n + 1))
  done
}

# au réveil, un éclair efface l'économiseur d'écran ; sinon ouverture sans éclair
if [ "$1" = "reveil" ]; then show_home flash; else show_home; fi

# lecture d'un événement tactile : met à jour X, Y, TOUCH ; retourne 1 si fin de lecture
X=0; Y=0
readev() {
  l=$(dd bs=16 count=1 <&3 2>/dev/null | od -An -v -tx1 -w16)
  [ -n "$l" ] || return 1
  set -- $l
  type=$((0x${10}${9})); code=$((0x${12}${11})); val=$((0x${16}${15}${14}${13}))
  EVT=""
  if [ $type -eq 3 ] && [ $code -eq 53 ]; then X=$val
  elif [ $type -eq 3 ] && [ $code -eq 54 ]; then Y=$val
  elif [ $type -eq 3 ] && [ $code -eq 57 ] && [ $val -eq 4294967295 ]; then EVT=release
  fi
  return 0
}

# lecteur tactile unique, ouvert en continu : aucun toucher n'est perdu entre deux lectures
FIFO=/tmp/kos_ev
rm -f "$FIFO"; mkfifo "$FIFO"
cat /dev/input/event1 > "$FIFO" 2>/dev/null &
CATPID=$!
exec 3< "$FIFO"
echo "loop" >> "$LOG"
N=0
while readev; do
  N=$((N + 1))
  [ $N -le 40 ] && echo "ev type=$type code=$code val=$val" >> "$LOG"
  [ "$EVT" = "release" ] || continue
  echo "tap $X $Y" >> "$LOG"
  : > "$DIR/interagi"
  if [ "$Y" -ge 1335 ]; then
    if [ "$X" -lt 214 ]; then [ "$SCREEN" = home ] || show_home
    elif [ "$X" -lt 429 ]; then [ "$SCREEN" = obj ] || show_obj
    elif [ "$X" -lt 643 ]; then [ "$SCREEN" = lib ] || show_lib
    elif [ "$X" -lt 858 ]; then [ "$SCREEN" = veille ] || show_veille
    else break; fi
    continue
  fi
  [ "$X" -le 1060 ] || continue
  if [ "$SCREEN" = lib ]; then
    C0=$(awk '$1=="card"{print $2}' "$BL" 2>/dev/null); C1=$(awk '$1=="card"{print $3}' "$BL" 2>/dev/null)
    if [ -n "$C0" ] && [ "$Y" -ge "$C0" ] && [ "$Y" -le "$C1" ]; then open_book; break; fi
    continue
  fi
  [ "$SCREEN" = home ] || continue
  # la structure à utiliser est celle de l'écran réellement affiché (le réveil peut l'avoir changé)
  PA=$(cat "$DIR/phase_aff" 2>/dev/null)
  [ -n "$PA" ] && [ -s "$DIR/layout_$PA.txt" ] && LAY=$DIR/layout_$PA.txt
  LINE=$(awk -v y=$Y '$3<=y && y<$4 {print; exit}' "$LAY")
  [ -n "$LINE" ] || continue
  set -- $LINE
  k=$1; i=$2; y0=$3; dn=$5
  nd=$((1 - dn))
  SF="$DIR/rows_$k${i}_$nd.png"
  [ -s "$SF" ] || curl -fsSL -m 20 -o "$SF" "$RAW/rows/$k${i}_$nd.png?t=$(date +%s)" 2>/dev/null
  if [ -s "$SF" ]; then "$FBINK" -q -g file="$SF",x=0,y=$((y0 + 2)); else echo "strip ko $k $i" >> "$LOG"; fi
  # mémorise le nouvel état dans la structure locale
  awk -v k=$k -v i=$i -v nd=$nd '{ if ($1==k && $2==i) $5=nd; print }' "$LAY" > "$LAY.tmp" && mv "$LAY.tmp" "$LAY"
  echo "$(date +%s) $k $i $nd" >> "$DIR/recent.txt"
  if [ "$nd" = "1" ]; then b=true; else b=false; fi
  ( send "$k" "$i" "$b" || echo "$k $i $b" >> "$DIR/pending.txt" ) &
done

echo "fin boucle" >> "$LOG"
rm -f "$DIR/en_cours"
kill $TIMER $CATPID 2>/dev/null
exec 3<&-
rm -f "$FIFO"
wait
restore
lipc-set-prop com.lab126.appmgrd start app://com.lab126.booklet.home 2>/dev/null

# l'image régénérée arrive après coup : on la récupère en tâche de fond
if [ -f "$DIR/refresh_asked" ]; then
  cp "$DIR/refresh-differe.sh" /tmp/kos_refresh.sh 2>/dev/null
  if [ -f "$DIR/wifi_enabled" ]; then ARG=wifioff; else ARG=keep; fi
  nohup setsid sh /tmp/kos_refresh.sh "$ARG" >/dev/null 2>&1 &
else
  [ -f "$DIR/wifi_enabled" ] && lipc-set-prop com.lab126.cmd wirelessEnable 0 2>/dev/null
fi
