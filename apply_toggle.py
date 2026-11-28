import json, os
kind = os.environ.get("KIND", "")
idx = int(os.environ.get("IDX", "-1"))
done = os.environ.get("DONE", "") in ("1", "true", "True")
key = {"prio": "priorities", "todo": "todos"}.get(kind)
data = json.load(open("data.json", encoding="utf-8"))
items = data.get(key, []) if key else []
if key and 0 <= idx < len(items):
    it = items[idx]
    if not isinstance(it, dict):
        it = {"t": str(it)}
    it["done"] = done
    items[idx] = it
    data[key] = items
    json.dump(data, open("data.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print("OK", kind, idx, done)
else:
    print("ignoré", kind, idx)
