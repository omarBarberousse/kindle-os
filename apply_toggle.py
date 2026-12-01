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


def as_items(items):
    out = []
    for it in items:
        out.append(it if isinstance(it, dict) else {"t": str(it)})
    return out


data.setdefault("routines", {})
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


for kind, key, field in LISTES:
    raw = str(payload.get(field, "") or "").strip()
    items = as_items(lire(key))
    states = [x.strip() for x in raw.split(",")] if raw else []
    # le Kindle n'envoie que les lignes affichées : on applique celles-là
    if states and len(states) <= len(items):
        for it, st in zip(items, states):
            it["done"] = st == "1"
        ecrire(key, items)
        changed = True
        print("états", kind, states)

if not changed:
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

if changed:
    from datetime import datetime
    from zoneinfo import ZoneInfo
    data["jour"] = datetime.now(ZoneInfo("Europe/Paris")).strftime("%Y-%m-%d")
    data["maj"] = int(time.time())
    json.dump(data, open("data.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
else:
    print("rien à faire")
