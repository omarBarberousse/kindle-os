import json, os, time

# L'état complet des cases est envoyé à chaque toucher : si plusieurs envois arrivent
# en même temps et que GitHub en abandonne un, le dernier contient quand même tout.
payload = {}
try:
    payload = json.load(open(os.environ["GITHUB_EVENT_PATH"], encoding="utf-8")).get("client_payload") or {}
except Exception:
    pass

data = json.load(open("data.json", encoding="utf-8"))
changed = False

from datetime import datetime
from zoneinfo import ZoneInfo
AUJOURDHUI = datetime.now(ZoneInfo("Europe/Paris")).strftime("%Y-%m-%d")


def as_items(items):
    out = []
    for it in items:
        out.append(it if isinstance(it, dict) else {"t": str(it)})
    return out


data.setdefault("routines", {})

# Nouveau jour : les tâches cochées hier disparaissent, les routines repartent décochées.
if data.get("jour") and data["jour"] != AUJOURDHUI:
    restantes = [x for x in as_items(data.get("todos", [])) if not x.get("done")]
    print("nouveau jour :", len(data.get("todos", [])) - len(restantes), "tâche(s) cochée(s) retirée(s)")
    data["todos"] = restantes
    for nom in ("matin", "soir"):
        data["routines"][nom] = [dict(x, done=False) for x in as_items(data["routines"].get(nom, []))]
    data["jour"] = AUJOURDHUI
    data["maj"] = int(time.time())
    changed_jour = True
else:
    changed_jour = False
    if not data.get("jour"):
        data["jour"] = AUJOURDHUI
        changed_jour = True

LISTES = (("todo", "todos", "todo_states"), ("prio", "priorities", "prio_states"),
          ("rm", "routines.matin", "rm_states"), ("rs", "routines.soir", "rs_states"))


def lire(key):
    if key.startswith("routines."):
        return data["routines"].get(key.split(".", 1)[1], [])
    return data.get(key, [])


def ecrire(key, items):
    if key.startswith("routines."):
        data["routines"][key.split(".", 1)[1]] = items
    else:
        data[key] = items


AVEC_ETATS = any(str(payload.get(f, "") or "").strip() for _, _, f in LISTES)

for kind, key, field in LISTES:
    raw = str(payload.get(field, "") or "").strip()
    items = as_items(lire(key))
    states = [x.strip() for x in raw.split(",")] if raw else []
    # le Kindle n'envoie que les lignes affichées : on applique celles-là.
    # Si la longueur ne colle plus (une tâche a disparu depuis son dernier affichage), on ignore.
    if states and len(states) == len(items):
        for it, st in zip(items, states):
            it["done"] = st == "1"
        ecrire(key, items)
        changed = True
        print("états", kind, states)

if not changed and not AVEC_ETATS:
    kind = os.environ.get("KIND", "")
    idx = int(os.environ.get("IDX", "-1"))
    done = os.environ.get("DONE", "") in ("1", "true", "True")
    key = {"prio": "priorities", "todo": "todos", "rm": "routines.matin", "rs": "routines.soir"}.get(kind)
    items = as_items(lire(key)) if key else []
    if key and 0 <= idx < len(items):
        items[idx]["done"] = done
        ecrire(key, items)
        changed = True
        print("OK", kind, idx, done)

if changed or changed_jour:
    if changed:
        data["jour"] = AUJOURDHUI
        data["maj"] = int(time.time())
    json.dump(data, open("data.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
else:
    print("rien à faire")
