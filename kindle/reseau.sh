#!/bin/sh
# kindle-os : travail réseau du tableau de bord.
# Travail réseau du tableau de bord : Wi-Fi, envois en attente, téléchargements.
# Lancé à part pour que l'écran réponde sans l'attendre.
DIR=/mnt/us/kindle-os
TOKEN_FILE=$DIR/token.txt
REPO=omarBarberousse/kindle-os
RAW=https://raw.githubusercontent.com/$REPO/main
LOG=$DIR/debug.txt
T=$(date +%s)
RATTRAPE=0
FBINK=/mnt/us/libkh/bin/fbink

phase() {
  case "$(date +%H%M)" in
    05??|06??|07??|080?|081?|082?) echo matin;;
    083?|084?|085?|09??|1[0-7]??) echo jour;;
    *) echo soir;;
  esac
}
# image affichée en ce moment (phase courante, ou l'ancien fichier unique avant la mise à jour)
courante() {
  IMG=$DIR/dashboard_$(phase).png
  [ -s "$IMG" ] || IMG=$DIR/dashboard.png
}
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


courante
AVANT=$(md5sum "$IMG" 2>/dev/null | cut -d' ' -f1)

etats() {  # $1 = type  $2 = phase qui porte la liste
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


STATE=$(lipc-get-prop com.lab126.wifid cmState 2>/dev/null)
if [ "$STATE" != "CONNECTED" ]; then
  lipc-set-prop com.lab126.cmd wirelessEnable 1 2>/dev/null
  : > "$DIR/wifi_enabled"
  i=0
  while [ $i -lt 40 ]; do
    [ "$(lipc-get-prop com.lab126.wifid cmState 2>/dev/null)" = "CONNECTED" ] && break
    sleep 1
    i=$((i + 1))
  done
fi

echo "wifi ok $(lipc-get-prop com.lab126.wifid cmState 2>/dev/null)" >> "$LOG"

# Mise à jour des scripts depuis GitHub : tous téléchargés et vérifiés d'abord,
# remplacés seulement si chacun est valide. Effet au lancement suivant.
SCRIPTS="tdb.sh reseau.sh reveil.sh refresh-differe.sh"
mkdir -p "$DIR/maj"
ok=1
for f in $SCRIPTS; do
  if ! curl -fsSL -m 30 -o "$DIR/maj/$f" "$RAW/kindle/$f?t=$T" 2>/dev/null \
     || ! grep -q "kindle-os" "$DIR/maj/$f" || ! sh -n "$DIR/maj/$f" 2>/dev/null; then
    ok=0; echo "maj refusee : $f" >> "$LOG"; break
  fi
done
if [ $ok = 1 ]; then
  for f in $SCRIPTS; do
    if [ "$(md5sum < "$DIR/maj/$f")" != "$(md5sum < "$DIR/$f" 2>/dev/null)" ]; then
      [ -f "$DIR/$f" ] && cp "$DIR/$f" "$DIR/$f.prev"
      cp "$DIR/maj/$f" "$DIR/$f.new" && mv "$DIR/$f.new" "$DIR/$f" && echo "maj : $f" >> "$LOG"
    fi
  done
fi
rm -rf "$DIR/maj"

# Scripts de la bibliothèque (documents/) et icônes : même principe.
# Remplacement par renommage : un script en cours d'exécution n'est pas perturbé.
for paire in lanceur.sh:tableau-de-bord.sh activer-reveil.sh:activer-reveil.sh desactiver-reveil.sh:desactiver-reveil.sh; do
  src=${paire%%:*}; dst=/mnt/us/documents/${paire#*:}
  if curl -fsSL -m 30 -o "$DIR/doc.tmp" "$RAW/kindle/$src?t=$T" 2>/dev/null \
     && grep -q "^# Name:" "$DIR/doc.tmp" && sh -n "$DIR/doc.tmp" 2>/dev/null; then
    if [ "$(md5sum < "$DIR/doc.tmp")" != "$(md5sum < "$dst" 2>/dev/null)" ]; then
      cp "$DIR/doc.tmp" "$dst.new" && mv "$dst.new" "$dst" && echo "maj : $dst" >> "$LOG"
    fi
  fi
done
rm -f "$DIR/doc.tmp"
for ic in icone-tableau.png icone-reveil.png; do
  if curl -fsSL -m 30 -o "$DIR/ic.tmp" "$RAW/kindle/$ic?t=$T" 2>/dev/null && [ "$(wc -c < "$DIR/ic.tmp")" -gt 2000 ]; then
    if [ "$(md5sum < "$DIR/ic.tmp")" != "$(md5sum < "$DIR/$ic" 2>/dev/null)" ]; then
      mv "$DIR/ic.tmp" "$DIR/$ic" && echo "maj : $ic" >> "$LOG"
    fi
  fi
done
rm -f "$DIR/ic.tmp"

# 1) renvoie les changements en attente
if [ -s "$DIR/pending.txt" ]; then
  mv "$DIR/pending.txt" "$DIR/pending.old"
  while read k i dn; do
    [ -n "$k" ] || continue
    send "$k" "$i" "$dn" || echo "$k $i $dn" >> "$DIR/pending.txt"
  done < "$DIR/pending.old"
  rm -f "$DIR/pending.old"
fi

# 1bis) demande la régénération de l'écran s'il date de plus de 4 h
NOWS=$(date +%s)
LASTR=0
[ -f "$DIR/last_refresh" ] && LASTR=$(cat "$DIR/last_refresh" 2>/dev/null)
case "$LASTR" in ''|*[!0-9]*) LASTR=0;; esac
if [ $((NOWS - LASTR)) -gt 14400 ]; then
  echo "$NOWS" > "$DIR/last_refresh"
  : > "$DIR/refresh_asked"
  rc=$(curl -sS -m 25 -X POST -H "Authorization: Bearer $(cat "$TOKEN_FILE")" \
    -H "Accept: application/vnd.github+json" \
    -d '{"event_type":"toggle","client_payload":{"refresh":1}}' \
    "https://api.github.com/repos/$REPO/dispatches" -o /dev/null -w "%{http_code}" 2>/dev/null)
  echo "refresh -> $rc" >> "$LOG"
fi

# 2) télécharge les trois écrans d'accueil (matin, journée, soir) et leur structure
STAMP=$(curl -fsSL -m 20 "$RAW/rows/maj.txt?t=$T" 2>/dev/null | tr -dc 0-9)
[ -n "$STAMP" ] || STAMP=0
OKANY=0
for P in matin jour soir; do
  if curl -fsSL -m 60 -o "$DIR/new.png" "$RAW/dashboard_$P.png?t=$T" 2>/dev/null && [ "$(wc -c < "$DIR/new.png")" -gt 5000 ]; then
    mv "$DIR/new.png" "$DIR/dashboard_$P.png"
    LAY=$DIR/layout_$P.txt
    curl -fsSL -m 30 -o "$DIR/new.lay" "$RAW/layout_$P.txt?t=$T" 2>/dev/null && mv "$DIR/new.lay" "$LAY"
    OKANY=1

    # L'image venue de GitHub peut ignorer un cochage, si l'exécution qui le portait
    # a été annulée par une autre. On compare, on rétablit et on renvoie.
    # Un changement fait ailleurs (iPhone) après notre toucher l'emporte : on ne
    # rétablit que les cochages plus récents que la dernière modification connue.
    if [ -f "$DIR/recent.txt" ]; then
      N=$(date +%s)
      while read ts k i dn; do
        [ -n "$ts" ] || continue
        [ $((N - ts)) -lt 3600 ] || continue
        [ "$ts" -gt "$STAMP" ] || continue
        cur=$(awk -v k="$k" -v i="$i" '$1==k && $2==i {print $5}' "$LAY" 2>/dev/null)
        [ -n "$cur" ] || continue
        [ "$cur" = "$dn" ] && continue
        awk -v k="$k" -v i="$i" -v nd="$dn" '{ if ($1==k && $2==i) $5=nd; print }' "$LAY" > "$LAY.t" && mv "$LAY.t" "$LAY"
        if [ "$dn" = "1" ]; then b=true; else b=false; fi
        send "$k" "$i" "$b"
        RATTRAPE=1
        echo "etat rattrape $k $i $dn" >> "$LOG"
      done < "$DIR/recent.txt"
    fi
  fi
done
# anciens fichiers uniques (avant la première régénération par phase)
if [ $OKANY = 0 ] && curl -fsSL -m 60 -o "$DIR/new.png" "$RAW/dashboard.png?t=$T" 2>/dev/null && [ "$(wc -c < "$DIR/new.png")" -gt 5000 ]; then
  mv "$DIR/new.png" "$DIR/dashboard.png"
  curl -fsSL -m 30 -o "$DIR/new.lay" "$RAW/layout.txt?t=$T" 2>/dev/null && mv "$DIR/new.lay" "$DIR/layout.txt"
  OKANY=1
fi
if [ $OKANY = 1 ]; then
  if curl -fsSL -m 60 -o "$DIR/new.bib" "$RAW/rows/biblio.png?t=$T" 2>/dev/null && [ "$(wc -c < "$DIR/new.bib")" -gt 3000 ]; then
    # bibliothèque redessinée par GitHub : les barres gardées en local ne collent plus
    cmp -s "$DIR/new.bib" "$DIR/biblio.png" || rm -f "$DIR"/bar_*.png
    mv "$DIR/new.bib" "$DIR/biblio.png"
  fi
  curl -fsSL -m 30 -o "$DIR/new.bl" "$RAW/rows/biblio.txt?t=$T" 2>/dev/null && mv "$DIR/new.bl" "$DIR/biblio_layout.txt"
  curl -fsSL -m 60 -o "$DIR/new.vei" "$RAW/rows/veille.png?t=$T" 2>/dev/null && [ "$(wc -c < "$DIR/new.vei")" -gt 3000 ] && mv "$DIR/new.vei" "$DIR/veille.png"
  curl -fsSL -m 60 -o "$DIR/new.obj" "$RAW/rows/objectifs.png?t=$T" 2>/dev/null && [ "$(wc -c < "$DIR/new.obj")" -gt 3000 ] && mv "$DIR/new.obj" "$DIR/objectifs.png"
  # garde les images de chaque ligne en local : les cochages ne dépendent plus du réseau
  for P in matin jour soir; do
    [ -s "$DIR/layout_$P.txt" ] || continue
    while read k i y0 y1 dn; do
      [ -n "$k" ] || continue
      for st in 0 1; do
        curl -fsSL -m 15 -o "$DIR/rows_$k${i}_$st.tmp" "$RAW/rows/$k${i}_$st.png?t=$T" 2>/dev/null && [ -s "$DIR/rows_$k${i}_$st.tmp" ] && mv "$DIR/rows_$k${i}_$st.tmp" "$DIR/rows_$k${i}_$st.png"
      done
    done < "$DIR/layout_$P.txt"
  done
else
  rm -f "$DIR/new.png" "$DIR/new.lay"
fi

# pièces de l'heure et de la batterie : on ne télécharge que ce qui manque
mkdir -p "$DIR/clk"
curl -fsSL -m 20 -o "$DIR/clk/clock.new" "$RAW/rows/clock.txt?t=$T" 2>/dev/null && [ -s "$DIR/clk/clock.new" ] && mv "$DIR/clk/clock.new" "$DIR/clk/clock.txt"
telecharger() {  # $1 = nom (sans .png)
  [ -s "$DIR/clk/$1.png" ] || { curl -fsSL -m 15 -o "$DIR/clk/$1.tmp" "$RAW/rows/clk_$1.png" 2>/dev/null && [ -s "$DIR/clk/$1.tmp" ] && mv "$DIR/clk/$1.tmp" "$DIR/clk/$1.png"; }
}
H=$(date +%H); telecharger "h_$H"
M=$(date +%M); telecharger "m_$M"
for n in 0 5 10 15 20 25 30 35 40 45 50 55 60 65 70 75 80 85 90 95 100; do telecharger "b_$n"; telecharger "bc_$n"; done
for h in 00 01 02 03 04 05 06 07 08 09 10 11 12 13 14 15 16 17 18 19 20 21 22 23; do telecharger "h_$h"; done
for m in 00 01 02 03 04 05 06 07 08 09 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 31 32 33 34 35 36 37 38 39 40 41 42 43 44 45 46 47 48 49 50 51 52 53 54 55 56 57 58 59; do telecharger "m_$m"; done
echo "telechargement fini" >> "$LOG"

# l'image a changé pendant l'affichage : on la repose, sauf si l'écran est utilisé
courante
APRES=$(md5sum "$IMG" 2>/dev/null | cut -d' ' -f1)
if [ "$AVANT" != "$APRES" ] && [ "$RATTRAPE" != "1" ] && [ -f "$DIR/en_cours" ] && [ ! -f "$DIR/interagi" ] && [ "$(cat "$DIR/ecran" 2>/dev/null)" = home ]; then
  "$FBINK" -q -b -g file="$IMG"; horloge; "$FBINK" -q -s
  echo "ecran redessine (image neuve)" >> "$LOG"
fi
exit 0
