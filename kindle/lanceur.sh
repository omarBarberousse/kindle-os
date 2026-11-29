#!/bin/sh
# Name: Tableau de bord
# Author: Kindle OS
# Icon: /mnt/us/kindle-os/icone-tableau.png
# kindle-os : lanceur fixe (documents/tableau-de-bord.sh sur le Kindle).
# Le vrai tableau, kindle-os/tdb.sh, se met à jour tout seul depuis GitHub.
# Si une nouvelle version plante dès le démarrage, on revient à la précédente.
DIR=/mnt/us/kindle-os
[ -s "$DIR/tdb.sh" ] || exit 1
cp "$DIR/tdb.sh" /tmp/kos_tdb.sh || exit 1
T0=$(date +%s)
sh /tmp/kos_tdb.sh "$@"
RC=$?
if [ $RC -ne 0 ] && [ $(( $(date +%s) - T0 )) -lt 5 ] && [ -s "$DIR/tdb.sh.prev" ]; then
  echo "tdb.sh en echec ($RC) au demarrage, retour a la version precedente" >> "$DIR/debug.txt"
  cp "$DIR/tdb.sh.prev" "$DIR/tdb.sh"
  cp "$DIR/tdb.sh" /tmp/kos_tdb.sh
  exec sh /tmp/kos_tdb.sh "$@"
fi
exit $RC
