#!/usr/bin/env python3
"""Génère dashboard.png (1072x1448) pour le Kindle à partir de data.json + météo Open-Meteo."""
import glob, html, json, math, os, re, sys, urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from datetime import datetime, timedelta, time as dtime
from collections import Counter
from zoneinfo import ZoneInfo
from PIL import Image, ImageDraw, ImageFont

W, H = 1072, 1448
S = W / 600.0
PAPER, INK, GREY = 236, 17, 90
CYCLE_START = datetime(2026, 9, 21).date()
JOURS = ["LUNDI", "MARDI", "MERCREDI", "JEUDI", "VENDREDI", "SAMEDI", "DIMANCHE"]
JOURS_C = ["Lun.", "Mar.", "Mer.", "Jeu.", "Ven.", "Sam.", "Dim."]
MOIS = ["JANVIER", "FÉVRIER", "MARS", "AVRIL", "MAI", "JUIN", "JUILLET", "AOÛT", "SEPTEMBRE", "OCTOBRE", "NOVEMBRE", "DÉCEMBRE"]


def find(patterns, fallback):
    for p in patterns:
        hits = sorted(glob.glob(p, recursive=True))
        if hits:
            return hits[0]
    return fallback


DJ = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
SERIF = find(["Gelasio*.ttf", "/usr/share/fonts/**/Gelasio*.ttf"], "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf")
SANS = find(["/usr/share/fonts/**/Inter-SemiBold.otf", "/usr/share/fonts/**/Inter*SemiBold*.otf"], DJ)
SANS_M = find(["/usr/share/fonts/**/Inter-Medium.otf", "/usr/share/fonts/**/Inter*Medium*.otf"], DJ)


def serif(size, bold=False):
    f = ImageFont.truetype(SERIF, int(size * S))
    try:
        f.set_variation_by_axes([700 if bold else 500])
    except Exception:
        pass
    return f


def sans(size, medium=False):
    return ImageFont.truetype(SANS_M if medium else SANS, int(size * S))


def px(v):
    return int(v * S)


CACHE = "rows/wx.json"


def heure_releve(v):
    t = datetime.fromisoformat(v)
    return t if t.tzinfo else t.replace(tzinfo=ZoneInfo("Europe/Paris"))


def weather():
    if len(sys.argv) > 1 and os.path.exists(sys.argv[1]):
        return json.load(open(sys.argv[1]))
    url = ("https://api.open-meteo.com/v1/forecast?latitude=43.6047&longitude=1.4442"
           "&current=temperature_2m,weather_code&daily=weather_code,temperature_2m_max,"
           "temperature_2m_min,precipitation_probability_max"
           "&hourly=temperature_2m,weather_code,precipitation_probability"
           "&timezone=Europe%2FParis&forecast_days=3")
    import time
    for attempt in range(6):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "kindle-os/1.0"})
            wx = json.load(urllib.request.urlopen(req, timeout=20))
            try:  # garde le relevé pour les fois où le service refuse
                os.makedirs("rows", exist_ok=True)
                wx["_t"] = datetime.now(ZoneInfo("Europe/Paris")).isoformat()
                json.dump(wx, open(CACHE, "w"))
            except Exception as e:
                print("cache météo non écrit :", e)
            return wx
        except Exception as e:
            print("météo indisponible (essai %d):" % (attempt + 1), e)
            time.sleep(8)
    # repli sur le dernier relevé connu plutôt qu'un écran vide
    try:
        vieux = json.load(open(CACHE))
        t = heure_releve(vieux["_t"])
        age = (datetime.now(ZoneInfo("Europe/Paris")) - t).total_seconds()
        if age < 43200:
            print("météo : repli sur le relevé de", t)
            return vieux
        print("relevé en cache trop ancien (%d h)" % (age / 3600))
    except Exception as e:
        print("pas de relevé en cache :", e)
    return None


def kind_of(code):
    if code in (0, 1):
        return "clear", "dégagé"
    if code == 2:
        return "partly", "éclaircies"
    if code in (3, 45, 48):
        return "cloudy", "nuageux"
    if code in (71, 73, 75, 77, 85, 86):
        return "rain", "neige"
    return "rain", "pluie"


# ---------- demi-journées ----------
TZ = ZoneInfo("Europe/Paris")
MATIN, APRES = (6, 13), (13, 22)
RANK = {"clear": 0, "partly": 1, "cloudy": 2, "rain": 3}


def demi_journees(now):
    """Demi-journées à venir, dans l'ordre, celle en cours d'abord."""
    out = []
    for dj in range(4):
        jour = now.date() + timedelta(days=dj)
        for nom, (h0, h1) in (("MATIN", MATIN), ("APRES", APRES)):
            out.append((nom, jour,
                        datetime.combine(jour, dtime(h0), tzinfo=TZ),
                        datetime.combine(jour, dtime(h1), tzinfo=TZ)))
    # on écarte celles presque finies (moins d'une heure restante)
    return [w for w in out if w[3] - timedelta(hours=1) > now]


def pire(codes):
    """Code représentatif : le plus sévère tenant au moins deux heures."""
    cnt = Counter(codes)
    par_genre = {}
    for c, n in cnt.items():
        par_genre[kind_of(c)[0]] = par_genre.get(kind_of(c)[0], 0) + n
    tenus = [g for g in sorted(par_genre, key=lambda g: -RANK[g]) if par_genre[g] >= 2]
    g = tenus[0] if tenus else max(par_genre, key=par_genre.get)
    return max([c for c in cnt if kind_of(c)[0] == g], key=lambda c: cnt[c])


def tranche(wx, debut, fin):
    hh = wx.get("hourly") if wx else None
    if not hh:
        return None
    t, p, c = [], [], []
    for i, ts in enumerate(hh["time"]):
        dt = datetime.fromisoformat(ts).replace(tzinfo=TZ)
        if debut <= dt < fin:
            t.append(hh["temperature_2m"][i])
            pp = hh["precipitation_probability"][i]
            p.append(0 if pp is None else pp)
            c.append(hh["weather_code"][i])
    if not t:
        return None
    pl = max(p) if p else 0
    code = pire(c)
    # pas d'icône de pluie sous 30 % de probabilité : on retient le ciel dominant
    if kind_of(code)[0] == "rain" and pl < 30:
        autres = [x for x in c if kind_of(x)[0] != "rain"]
        code = pire(autres) if autres else 3
    return {"tmax": max(t), "tmin": min(t), "pluie": pl, "code": code}


now = datetime.now(ZoneInfo("Europe/Paris"))
data = json.load(open("data.json", encoding="utf-8"))
wx = weather()
# Données pour la page iPhone (rows/site.json)
SITE = {}

img = Image.new("L", (W, H), PAPER)
d = ImageDraw.Draw(img)
P = int(32 * S)
TAB_Y = H - px(62)


def tabbar(dr, active):
    labels = ["ACCUEIL", "OBJECTIFS", "BIBLIOTHÈQUE", "VEILLE", "QUITTER"]
    cw = W / 5.0
    dr.line([(0, TAB_Y), (W, TAB_Y)], fill=INK, width=4)
    for i, lab in enumerate(labels):
        x0 = int(i * cw)
        if i == active:
            dr.rectangle([x0, TAB_Y + 2, int((i + 1) * cw), H], fill=INK)
        elif i > 0:
            dr.line([(x0, TAB_Y), (x0, H)], fill=INK, width=2)
        dr.text((x0 + cw / 2, TAB_Y + (H - TAB_Y) / 2), lab, font=sans(13), fill=PAPER if i == active else INK, anchor="mm")


def text(xy, s, font, fill=INK, anchor="la"):
    d.text(xy, s, font=font, fill=fill, anchor=anchor)


def hline(y, x0=P, x1=W - P, w=2, fill=INK):
    d.line([(x0, y), (x1, y)], fill=fill, width=w)


def sun(cx, cy, r, w=4, rays=True):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=INK, width=w)
    if rays:
        for k in range(8):
            a = k * math.pi / 4
            d.line([(cx + math.cos(a) * r * 1.55, cy + math.sin(a) * r * 1.55),
                    (cx + math.cos(a) * r * 2.1, cy + math.sin(a) * r * 2.1)], fill=INK, width=w)


def cloud(cx, cy, u, w=4):
    parts = [(cx - u * 0.9, cy + u * 0.1, u * 0.7), (cx - u * 0.1, cy - u * 0.4, u * 0.95), (cx + u * 0.85, cy + u * 0.1, u * 0.65)]
    for (x, y, r) in parts:
        d.ellipse([x - r, y - r, x + r, y + r], outline=INK, width=w)
    for (x, y, r) in parts:
        d.ellipse([x - r + w, y - r + w, x + r - w, y + r - w], fill=PAPER)
    base = cy + u * 0.8
    d.rectangle([cx - u * 1.55, cy + u * 0.1, cx + u * 1.5, base], fill=PAPER)
    d.line([(cx - u * 1.5, base), (cx + u * 1.45, base)], fill=INK, width=w)
    d.arc([cx - u * 1.9, cy - u * 0.6, cx - u * 0.9, base], 90, 270, fill=INK, width=w)
    d.arc([cx + u * 0.9, cy - u * 0.6, cx + u * 1.9, base], 270, 90, fill=INK, width=w)


def icon(kind, cx, cy, size):
    u = size / 2.6
    w = max(3, int(size / 16))
    if kind == "clear":
        sun(cx, cy, u, w=w)
    elif kind == "cloudy":
        cloud(cx, cy, u, w=w)
    elif kind == "rain":
        cloud(cx, cy - u * 0.5, u, w=w)
        for dx in (-0.9, 0, 0.9):
            d.line([(cx + dx * u, cy + u * 1.0), (cx + dx * u - u * 0.35, cy + u * 1.7)], fill=INK, width=w)
    else:
        sun(cx - u * 0.7, cy - u * 0.8, u * 0.6, w=max(3, int(size / 18)), rays=False)
        for k in range(8):
            a = k * math.pi / 4 + 0.4
            if -0.2 < math.sin(a) < 0.3 and math.cos(a) > 0.3:
                continue
            d.line([(cx - u * 0.7 + math.cos(a) * u * 0.95, cy - u * 0.8 + math.sin(a) * u * 0.95),
                    (cx - u * 0.7 + math.cos(a) * u * 1.3, cy - u * 0.8 + math.sin(a) * u * 1.3)], fill=INK, width=max(3, int(size / 18)))
        cloud(cx + u * 0.25, cy + u * 0.35, u * 0.85, w=w)


def checkbox(drw, x, y, size, done):
    drw.rectangle([x, y, x + size, y + size], outline=INK, width=4, fill=INK if done else PAPER)
    if done:
        drw.line([(x + size * 0.22, y + size * 0.52), (x + size * 0.43, y + size * 0.74), (x + size * 0.8, y + size * 0.26)], fill=PAPER, width=6)


def draw_row(drw, y, row, label, done):
    """Dessine le contenu d'une ligne (sans les filets) dont le haut est à y."""
    cb = px(30)
    checkbox(drw, P, y + (row - cb) / 2, cb, done)
    f = serif(22)
    tx = P + cb + px(16)
    drw.text((tx, y + row / 2), label, font=f, anchor="lm", fill=GREY if done else INK)
    if done:
        tw = drw.textlength(label, font=f)
        drw.line([(tx, y + row / 2), (tx + tw, y + row / 2)], fill=GREY, width=3)


LAYOUT = []
os.makedirs("rows", exist_ok=True)
for old_f in glob.glob("rows/*.png"):
    os.remove(old_f)


def strips(kind, i, label, row):
    for st in (0, 1):
        im = Image.new("L", (W, row - 3), PAPER)
        draw_row(ImageDraw.Draw(im), -2, row, label, bool(st))
        im.save(f"rows/{kind}{i}_{st}.png", optimize=True)


def norm(items):
    out = []
    for it in items:
        if isinstance(it, dict):
            out.append((str(it.get("t", "")), bool(it.get("done"))))
        else:
            out.append((str(it), False))
    return out



def section(kind, title, items, y, empty, rowh=58):
    hline(y, w=4)
    y += px(10)
    text((P, y), title, sans(13), fill=GREY)
    y += px(30)
    hline(y, w=2)
    if not items:
        row = px(rowh)
        text((P, y + row / 2), empty, serif(22), anchor="lm", fill=GREY)
        y += row
    for i, (label, done) in enumerate(items):
        row = px(rowh)
        draw_row(d, y, row, label, done)
        LAYOUT.append((kind, i, y, y + row, int(done)))
        strips(kind, i, label, row)
        y += row
        hline(y, w=2)
    if not items:
        hline(y, w=2)
    return y + px(30)




# ---------- lecture ----------
# Avancement par défaut ; une clé "page" / "pages" dans data.json le remplace.
LECTURE_DEFAUT = {"Profit First": {"page": 124, "pages": 219}}
rd = dict(data.get("reading") or {})
if rd.get("title") and not rd.get("pages"):
    rd.update(LECTURE_DEFAUT.get(rd["title"], {}))
pct = None
if rd.get("title"):
    if rd.get("pages"):
        pct = round(100 * min(int(rd.get("page", 0)), int(rd["pages"])) / int(rd["pages"]))
    elif rd.get("progress") is not None:
        pct = int(rd["progress"])
    SITE["lecture"] = {"title": rd["title"], "page": rd.get("page"), "pages": rd.get("pages"), "pct": pct}
rh = (px(80) if pct is not None else px(60)) if rd.get("title") else 0


def draw_lecture(y, rh):
    """Carte « lecture » dont le haut est à y, de hauteur rh."""
    d.rectangle([P, y, W - P, y + rh], outline=INK, width=4)
    ly = y + px(26) if pct is not None else y + rh / 2
    text((P + px(14), ly), "LECTURE", sans(13), anchor="lm")
    text((P + px(116), ly), rd["title"], serif(20, True), anchor="lm")
    if pct is not None:
        text((W - P - px(14), ly), f"{pct} %", sans(15), anchor="rm")
        bx0, bx1 = P + px(116), W - P - px(150)
        by = y + px(52)
        d.rectangle([bx0, by, bx1, by + px(12)], outline=INK, width=2)
        if pct > 0:
            d.rectangle([bx0 + 2, by + 2, bx0 + 2 + int((bx1 - bx0 - 4) * pct / 100), by + px(12) - 2], fill=INK)
        if rd.get("pages"):
            text((W - P - px(14), by + px(6)), f"p. {rd.get('page', 0)} / {rd['pages']}",
                 sans(11, True), fill=GREY, anchor="rm")


# ---------- phases de la journée ----------
PHASES = {"matin": "MATIN", "jour": "JOURNÉE", "soir": "SOIR"}
ROUTINES_DEFAUT = {
    "matin": ["Eau et café", "Étirements", "Lire la veille", "Revoir les priorités"],
    "soir": ["Bilan de la journée", "Planning de demain", "Préparer les affaires", "Écrans éteints"],
}


def phase_de(dt):
    t = dt.hour * 60 + dt.minute
    return "matin" if 300 <= t < 510 else "jour" if 510 <= t < 1080 else "soir"


def routine(nom):
    brut = (data.get("routines") or {}).get(nom)
    if brut is None:
        brut = ROUTINES_DEFAUT[nom]
    return norm(brut)[:6]


_ARTS = None


def arts_cache():
    global _ARTS
    if _ARTS is None:
        _ARTS = articles_mma()
    return _ARTS



# ---------- heure et batterie : pièces dessinées ici, assemblées par le Kindle à l'affichage ----------
CLK_Y = px(26)
_f = sans(14)
_m = ImageDraw.Draw(Image.new("L", (10, 10)))
CLK_WH = int(_m.textlength("00", font=_f)) + 4
CLK_WM = int(_m.textlength(":00", font=_f)) + 4
CLK_WB = px(34) + int(_m.textlength("100 %", font=_f)) + 4
CLK_HT = px(26)
CLK_GAP = px(14)
CLK_XB = W - P - CLK_WB
CLK_XM = CLK_XB - CLK_GAP - CLK_WM
CLK_XH = CLK_XM - CLK_WH
CLK_X0 = CLK_XH


def make_clock():
    for hh in range(24):
        im = Image.new("L", (CLK_WH, CLK_HT), PAPER)
        ImageDraw.Draw(im).text((0, 0), f"{hh:02d}", font=_f, fill=INK, anchor="la")
        im.save(f"rows/clk_h_{hh:02d}.png", optimize=True)
    for mm in range(60):
        im = Image.new("L", (CLK_WM, CLK_HT), PAPER)
        ImageDraw.Draw(im).text((0, 0), f":{mm:02d}", font=_f, fill=INK, anchor="la")
        im.save(f"rows/clk_m_{mm:02d}.png", optimize=True)
    for n in range(0, 101, 5):
        for charge in (0, 1):
            im = Image.new("L", (CLK_WB, CLK_HT), PAPER)
            b = ImageDraw.Draw(im)
            bw, bh, cy = px(26), px(14), CLK_HT // 2 - 1
            b.rectangle([0, cy - bh // 2, bw, cy + bh // 2], outline=INK, width=2)
            b.rectangle([bw + 1, cy - px(4), bw + px(4), cy + px(4)], fill=INK)
            fw = int((bw - 6) * n / 100)
            if fw > 0:
                b.rectangle([3, cy - bh // 2 + 3, 3 + fw, cy + bh // 2 - 3], fill=INK)
            if charge:
                bx, by = bw // 2, cy
                eclair = [(bx + px(3), by - px(9)), (bx - px(4), by + px(1)), (bx, by + px(1)),
                          (bx - px(3), by + px(9)), (bx + px(5), by - px(2)), (bx + px(1), by - px(2))]
                b.polygon(eclair, fill=PAPER, outline=PAPER, width=3)
                b.polygon(eclair, fill=INK)
            b.text((px(34), 0), f"{n} %", font=_f, fill=INK, anchor="la")
            im.save(f"rows/clk_b{'c' if charge else ''}_{n}.png", optimize=True)
    with open("rows/clock.txt", "w") as fh:
        fh.write(f"h {CLK_XH} {CLK_Y}\nm {CLK_XM} {CLK_Y}\nb {CLK_XB} {CLK_Y}\n")


def make_home(phase):
    """Écran d'accueil de la phase : matin (routine + veille), journée (listes), soir (lecture + routine)."""
    global img, d, LAYOUT
    img = Image.new("L", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    LAYOUT = []
    global wk

    # ---------- en-tête ----------
    wk = (now.date() - CYCLE_START).days // 7 + 1
    y = px(26)
    text((P, y), f"{JOURS[now.weekday()]} {now.day} {MOIS[now.month - 1]}  ·  {PHASES[phase]}", sans(14))
    if 1 <= wk <= 12:
        text((CLK_X0 - px(26), y), f"SEMAINE {wk} / 12", sans(14), anchor="ra")
    y += px(34)

    # ---------- météo ----------
    box_h = px(118)
    d.rectangle([P, y, W - P, y + box_h], outline=INK, width=4)
    if wx:
        colw = (W - 2 * P) / 4.0
        first_w = colw * 1.5
        rest_w = (W - 2 * P - first_w) / 3.0
        cur = wx["current"]
        k, lab = kind_of(cur["weather_code"])
        icon(k, P + px(44), y + box_h / 2 + px(4), px(52))
        text((P + px(92), y + px(14)), f"{round(cur['temperature_2m'])}°", serif(36, True))
        text((P + px(92), y + px(70)), "Toulouse", sans(13, True), fill=GREY)
        releve = wx.get("_t")
        vieux_releve = False
        if releve:
            try:
                vieux_releve = (now - heure_releve(releve)).total_seconds() > 5400
            except Exception:
                vieux_releve = False
        if vieux_releve:
            lab = "relevé de %s" % heure_releve(releve).strftime("%Hh%M")
        text((P + px(92), y + px(88)), lab, sans(13, True), fill=GREY)
        # trois cases : demi-journée en cours, suivante, puis demain en entier
        cases = []
        djs = demi_journees(now)
        for nom, jour, debut, fin_dj in djs[:2]:
            agg = tranche(wx, debut, fin_dj)
            if jour == now.date():
                lab = "CE MATIN" if nom == "MATIN" else "CET APRÈS-MIDI"
            elif jour == now.date() + timedelta(days=1):
                lab = "DEMAIN MATIN" if nom == "MATIN" else "DEMAIN A.-M."
            else:
                lab = JOURS_C[jour.weekday()].upper() + (" MATIN" if nom == "MATIN" else " A.-M.")
            cases.append((lab, agg))
        # demain : même méthode horaire que les deux autres cases
        demain = now.date() + timedelta(days=1)
        agg_d = tranche(wx, datetime.combine(demain, dtime(6), tzinfo=TZ),
                        datetime.combine(demain, dtime(22), tzinfo=TZ))
        if agg_d is None:
            dl = wx["daily"]
            jd = next((i for i, t in enumerate(dl["time"]) if datetime.fromisoformat(t).date() == demain), None)
            if jd is not None:
                pl_d = dl["precipitation_probability_max"][jd] or 0
                cd = dl["weather_code"][jd]
                if kind_of(cd)[0] == "rain" and pl_d < 30:
                    cd = 3
                agg_d = {"tmax": dl["temperature_2m_max"][jd], "tmin": dl["temperature_2m_min"][jd],
                         "pluie": pl_d, "code": cd}
        if agg_d:
            cases.append(("DEMAIN", agg_d))
        while len(cases) < 3:
            cases.append(("", None))
        SITE["meteo"] = {"temp": round(cur["temperature_2m"]), "ciel": kind_of(cur["weather_code"])[1],
                         "cases": [{"lab": l, "tmax": round(a["tmax"]), "tmin": round(a["tmin"]),
                                    "pluie": a["pluie"], "ciel": kind_of(a["code"])[0]} for l, a in cases[:3] if a]}
        for i, (lab, agg) in enumerate(cases[:3]):
            x0 = P + first_w + i * rest_w
            d.line([(x0, y), (x0, y + box_h)], fill=INK, width=2)
            cx = x0 + rest_w / 2
            text((cx, y + px(10)), lab, sans(11, True), fill=GREY, anchor="ma")
            if agg:
                icon(kind_of(agg["code"])[0], cx, y + px(56), px(32))
                text((cx, y + px(80)), f"{round(agg['tmax'])}° / {round(agg['tmin'])}°", sans(15), anchor="ma")
                text((cx, y + px(99)), f"pluie {agg['pluie']} %", sans(11, True), fill=GREY, anchor="ma")
            else:
                text((cx, y + box_h / 2), "—", sans(15), fill=GREY, anchor="mm")
    else:
        text((W // 2, y + box_h / 2), "Météo indisponible", sans(15, True), fill=GREY, anchor="mm")
    y += box_h + px(30)

    BAS = TAB_Y - px(30)  # sous cette ligne : « Mis à jour … » puis la barre d'onglets

    if phase == "jour":
        prios = norm(data.get("priorities", []))[:5]
        todos = norm(data.get("todos", []))[:8]

        def besoin(rp, rt):
            return 2 * px(70) + max(1, len(prios)) * px(rp) + max(1, len(todos)) * px(rt)

        rows = None
        for rp, rt in ((58, 54), (54, 50), (50, 46), (46, 44), (44, 42), (42, 40), (40, 38), (37, 35), (35, 33), (33, 31)):
            if y + besoin(rp, rt) <= BAS:
                rows = (rp, rt)
                break
        if rows is None:
            rows = (33, 31)
            while todos and y + besoin(33, 31) > BAS:
                todos.pop()
            print("tâches tronquées à", len(todos))
        rp, rt = rows
        y = section("prio", "PRIORITÉS DE LA SEMAINE", prios, y, "Aucune priorité cette semaine", rowh=rp)
        y = section("todo", "À FAIRE AUJOURD'HUI", todos, y, "Rien de prévu", rowh=rt)

    elif phase == "matin":
        items = routine("matin")
        arts = arts_cache()
        recents = [a for a in arts if (now - heure_releve(a["t"])).total_seconds() < 86400] or arts[:6]
        recents = [a for a in recents if a.get("titre")][:3]
        row = 58
        for r in (58, 54, 50, 46, 42):
            row = r
            reserve = px(70) + len(recents) * px(54) + px(60) if recents else 0
            if y + px(70) + max(1, len(items)) * px(r) + reserve <= BAS:
                break
        y = section("rm", "ROUTINE DU MATIN", items, y, "Rien de prévu", rowh=row)
        if recents:
            hline(y, w=4)
            y += px(10)
            text((P, y), "VEILLE MMA", sans(13), fill=GREY)
            text((W - P, y), "LA SUEUR", sans(13), fill=GREY, anchor="ra")
            y += px(30)
            hline(y, w=2)
            y += px(8)
            for a in recents:
                lignes = couper(d, a["titre"], serif(18), W - 2 * P - px(70), 2)
                bloc = len(lignes) * px(26) + px(12)
                if y + bloc > BAS:
                    break
                t = heure_releve(a["t"])
                text((P, y + px(4)), f"{t:%Hh%M}", sans(12, True), fill=GREY)
                for n, lg in enumerate(lignes):
                    text((P + px(70), y + n * px(26)), lg, serif(18))
                y += bloc
                hline(y - px(4), w=1, fill=GREY)

    else:  # soir
        items = routine("soir")
        if rd.get("title"):
            y += 0
            draw_lecture(y, rh)
            y += rh + px(30)
        row = 58
        for r in (58, 54, 50, 46, 42):
            row = r
            if y + px(70) + max(1, len(items)) * px(r) <= BAS:
                break
        y = section("rs", "ROUTINE DU SOIR", items, y, "Rien de prévu", rowh=row)

    text((W // 2, TAB_Y - px(12)), f"Mis à jour {JOURS_C[now.weekday()].lower()} {now.day}/{now.month:02d} à {now:%H:%M}", sans(12, True), fill=GREY, anchor="ms")
    tabbar(d, 0)
    img.save(f"dashboard_{phase}.png", optimize=True)
    with open(f"layout_{phase}.txt", "w") as fh:
        for k, i, y0, y1, dn in LAYOUT:
            fh.write(f"{k} {i} {y0} {y1} {dn}\n")


def make_biblio():
    lib = (data.get("library") or [{"title": "L'homme le plus riche de Babylone", "author": "G. S. Clason"}])[0]
    im = Image.new("L", (W, H), PAPER)
    dr = ImageDraw.Draw(im)
    dr.text((P, px(26)), "BIBLIOTHÈQUE", font=sans(14), fill=INK, anchor="la")
    y0 = px(70)
    h = px(200)
    dr.rectangle([P, y0, W - P, y0 + h], outline=INK, width=4)
    # couverture à gauche si elle existe (assets/<cover> ou assets/babylone.png)
    cov = lib.get("cover") or "assets/babylone.png"
    tx = P + px(14)
    if os.path.exists(cov):
        ch = h - px(24)
        c = Image.open(cov).convert("L")
        c = c.resize((int(ch * c.width / c.height), ch), Image.LANCZOS)
        im.paste(c, (P + px(12), y0 + px(12)))
        tx = P + px(12) + c.width + px(16)
    # titre sur deux lignes au plus
    ft = serif(21, True)
    largeur = W - P - px(14) - tx
    mots, lignes, cur = lib["title"].split(), [], ""
    for m in mots:
        essai = (cur + " " + m).strip()
        if dr.textlength(essai, font=ft) <= largeur or not cur:
            cur = essai
        else:
            lignes.append(cur)
            cur = m
    lignes.append(cur)
    ty = y0 + px(16)
    for li in lignes[:2]:
        dr.text((tx, ty), li, font=ft, fill=INK, anchor="la")
        ty += px(30)
    dr.text((tx, ty + px(8)), lib.get("author", ""), font=sans(14, True), fill=GREY, anchor="la")
    dr.text((tx, ty + px(32)), "Touche pour ouvrir ›", font=sans(13, True), fill=GREY, anchor="la")
    tabbar(dr, 2)
    im.save("rows/biblio.png", optimize=True)
    bx, by = tx, y0 + h - px(46)
    bw, bh = W - P - px(14) - tx, px(30)
    track = bw - px(84)
    for st in range(21):
        b = Image.new("L", (bw, bh), PAPER)
        bd = ImageDraw.Draw(b)
        bd.rectangle([0, 0, track, bh - 1], outline=INK, width=3)
        fw = int((track - 6) * st / 20)
        if fw > 0:
            bd.rectangle([3, 3, 3 + fw, bh - 4], fill=INK)
        bd.text((bw, bh / 2), f"{st * 5} %", font=sans(14), fill=INK, anchor="rm")
        b.save(f"rows/bar_{st}.png", optimize=True)
    with open("rows/biblio.txt", "w") as fh:
        fh.write(f"card {y0} {y0 + h}\nbar {bx} {by}\n")

make_biblio()



# ---------- veille MMA (flux de La Sueur) ----------
FLUX = "https://www.lasueur.com/feed/"
CACHE_MMA = "rows/mma.json"


def en_bref(lien):
    """Les trois points de l'encadré « En bref » en tête d'article."""
    try:
        req = urllib.request.Request(lien, headers={"User-Agent": "kindle-os/1.0"})
        page = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "replace")
    except Exception as e:
        print("article illisible :", lien, e)
        return []
    m = re.search(r"en\s*bref.{0,800}?<ul[^>]*>(.*?)</ul>", page, re.S | re.I)
    if not m:
        return []
    pts = []
    for li in re.findall(r"<li[^>]*>(.*?)</li>", m.group(1), re.S)[:3]:
        txt = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", li))).strip()
        if txt:
            pts.append(txt)
    return pts


def articles_mma():
    try:
        vieux = {a["lien"]: a for a in json.load(open(CACHE_MMA)) if a.get("lien")}
    except Exception:
        vieux = {}
    try:
        req = urllib.request.Request(FLUX, headers={"User-Agent": "kindle-os/1.0"})
        brut = urllib.request.urlopen(req, timeout=25).read()
        try:
            racine = ET.fromstring(brut)
            lignes = [(it.findtext("title") or "", it.findtext("pubDate") or "", it.findtext("link") or "")
                      for it in racine.findall("./channel/item")]
        except Exception:  # repli si le XML porte des entités HTML
            txt = brut.decode("utf-8", "replace")
            lignes = list(zip(re.findall(r"<title>(?:<!\[CDATA\[)?(.*?)(?:\]\]>)?</title>", txt, re.S)[1:],
                              re.findall(r"<pubDate>(.*?)</pubDate>", txt, re.S),
                              re.findall(r"<link>(.*?)</link>", txt, re.S)[1:]))
        out = []
        for titre, date, lien in lignes[:14]:
            titre = html.unescape(titre).strip()
            lien = lien.strip()
            try:
                t = parsedate_to_datetime(date.strip()).astimezone(TZ)
            except Exception:
                continue
            if not titre or not lien:
                continue
            a = vieux.get(lien)
            pts = a.get("pts") if a else None
            if pts is None and (now - t).total_seconds() < 172800:
                pts = en_bref(lien)
            out.append({"titre": titre, "t": t.isoformat(), "lien": lien, "pts": pts or []})
        if out:
            os.makedirs("rows", exist_ok=True)
            json.dump(out, open(CACHE_MMA, "w"), ensure_ascii=False)
            return out
    except Exception as e:
        print("flux MMA indisponible :", e)
    return list(vieux.values())


def couper(dr, s, font, maxw, maxlignes=2):
    lignes, cur, reste = [], "", False
    mots = s.split()
    for n, m in enumerate(mots):
        essai = (cur + " " + m).strip()
        if dr.textlength(essai, font=font) <= maxw or not cur:
            cur = essai
        else:
            lignes.append(cur)
            cur = m
            if len(lignes) == maxlignes:
                cur, reste = lignes[-1], True
                lignes = lignes[:-1]
                break
    if cur and len(lignes) < maxlignes:
        lignes.append(cur)
    if reste:
        while lignes and dr.textlength(lignes[-1] + " …", font=font) > maxw:
            lignes[-1] = lignes[-1].rsplit(" ", 1)[0]
        lignes[-1] += " …"
    return lignes


def make_veille():
    arts = arts_cache()
    im = Image.new("L", (W, H), PAPER)
    dr = ImageDraw.Draw(im)
    dr.text((P, px(26)), "VEILLE MMA", font=sans(14), fill=INK, anchor="la")
    dr.text((W - P, px(26)), "LA SUEUR", font=sans(14), fill=GREY, anchor="ra")
    y = px(58)
    dr.line([(P, y), (W - P, y)], fill=INK, width=4)
    y += px(18)
    recents = [a for a in arts if (now - heure_releve(a["t"])).total_seconds() < 86400]
    if not recents:
        recents = arts[:8]
    SITE["veille"] = [{"titre": a["titre"], "t": a["t"], "lien": a.get("lien", ""), "pts": a.get("pts") or []} for a in recents[:12]]
    if not recents:
        dr.text((W // 2, H // 2), "Flux indisponible", font=sans(15, True), fill=GREY, anchor="mm")
    montres, reste = 0, []
    for a in recents[:12]:
        t = heure_releve(a["t"])
        jour = "" if t.date() == now.date() else JOURS_C[t.weekday()].upper() + " "
        pts = (a.get("pts") or [])[:3]
        lignes = couper(dr, a["titre"], serif(19), W - 2 * P - px(104), 2)
        besoin = len(lignes) * px(28) + len(pts) * px(25) + px(30)
        if montres >= 4 or y + besoin > TAB_Y - px(60) or not pts:
            reste.append((jour, t, a["titre"]))
            continue
        dr.text((P, y + px(3)), f"{jour}{t:%Hh%M}", font=sans(12, True), fill=GREY, anchor="la")
        for li in lignes:
            dr.text((P + px(104), y), li, font=serif(19), fill=INK, anchor="la")
            y += px(28)
        y += px(4)
        for pt in pts:
            for n, li in enumerate(couper(dr, pt, sans(12, True), W - 2 * P - px(128), 2)):
                dr.text((P + px(116), y), ("• " if n == 0 else "   ") + li, font=sans(12, True), fill=GREY, anchor="la")
                y += px(25)
        montres += 1
        y += px(12)
        dr.line([(P + px(104), y), (W - P, y)], fill=GREY, width=1)
        y += px(16)
    if reste and y < TAB_Y - px(80):
        dr.text((P, y), "AUSSI", font=sans(12), fill=GREY, anchor="la")
        y += px(26)
        for jour, t, titre in reste:
            lignes = couper(dr, titre, serif(17), W - 2 * P - px(104), 1)
            if y + px(26) > TAB_Y - px(34):
                break
            dr.text((P, y + px(2)), f"{jour}{t:%Hh%M}", font=sans(11, True), fill=GREY, anchor="la")
            dr.text((P + px(104), y), lignes[0] if lignes else titre, font=serif(17), fill=INK, anchor="la")
            y += px(26)
            montres += 1
    dr.text((W // 2, TAB_Y - px(14)),
            f"{montres} articles · mis à jour à {now:%H:%M}", font=sans(12, True), fill=GREY, anchor="ms")
    tabbar(dr, 3)
    im.save("rows/veille.png", optimize=True)


make_veille()


# ---------- objectifs du cycle ----------
CYCLE_DEFAUT = {
    "debut": "2026-12-14",
    "fin": "2027-03-14",
    "objectifs": [
        {"t": "Libérer mes soirées et mes heures de conduite",
         "cible": "Je prends toujours l'appel client, mais je n'imprime plus les LTA, "
                  "je ne conduis plus la nuit et je n'attends plus le départ"},
        {"t": "Sport minimal",
         "cible": "2 séances par semaine, à heures fixes"},
        {"t": "Vinted en routine légère",
         "cible": "2 sessions de 30 min par semaine ; stock et trésorerie ne baissent "
                  "plus d'un mois à l'autre"},
    ],
    "echeances": [
        {"q": "Avant le 14 déc.", "t": "Sous-traitant Paris identifié, tarif négocié"},
        {"q": "Avant le 14 déc.", "t": "Créneau 16h30–19h de Jordan : trancher"},
        {"q": "Fin de chaque mois", "t": "Bilan Vinted dans le tableur"},
        {"q": "Semaine du 18 janv.", "t": "Point de mi-parcours"},
        {"q": "Semaine du 8 mars", "t": "Bilan du trimestre, cycle suivant"},
    ],
    "rituels": "Chaque dimanche : revue de 10 min · Chaque semaine : 2 séances de sport "
               "· Chaque mois : 1 activité en famille",
}


def make_objectifs():
    c = data.get("cycle") or CYCLE_DEFAUT
    deb = datetime.fromisoformat(c["debut"]).date()
    fin = datetime.fromisoformat(c["fin"]).date()
    im = Image.new("L", (W, H), PAPER)
    dr = ImageDraw.Draw(im)
    dr.text((P, px(26)), "OBJECTIFS", font=sans(14), fill=INK, anchor="la")
    dr.text((W - P, px(26)), f"{deb.day}/{deb.month:02d} → {fin.day}/{fin.month:02d}",
            font=sans(14), fill=GREY, anchor="ra")
    y = px(58)
    dr.line([(P, y), (W - P, y)], fill=INK, width=4)
    y += px(22)

    # avancement du cycle
    total = max((fin - deb).days, 1)
    fait = (now.date() - deb).days
    if fait < 0:
        etat = f"Démarre dans {-fait} jour{'s' if -fait > 1 else ''}"
        part = 0.0
    else:
        sem = min(fait // 7 + 1, 13)
        etat = f"Semaine {sem} sur 13"
        part = min(max(fait / total, 0.0), 1.0)
    SITE["cycle"] = dict(c, etat=etat, part=round(part, 3))
    bw = W - 2 * P - px(230)
    dr.rectangle([P, y, P + bw, y + px(26)], outline=INK, width=3)
    if part > 0:
        dr.rectangle([P + 3, y + 3, P + 3 + int((bw - 6) * part), y + px(26) - 3], fill=INK)
    dr.text((P + bw + px(16), y + px(13)), etat, font=sans(14, True), fill=INK, anchor="lm")
    y += px(54)

    for n, o in enumerate(c["objectifs"], 1):
        dr.text((P, y + px(2)), str(n), font=serif(30, True), fill=GREY, anchor="la")
        for li in couper(dr, o["t"], serif(23, True), W - 2 * P - px(60), 2):
            dr.text((P + px(60), y), li, font=serif(23, True), fill=INK, anchor="la")
            y += px(34)
        y += px(6)
        for li in couper(dr, o.get("cible", ""), sans(13, True), W - 2 * P - px(60), 3):
            dr.text((P + px(60), y), li, font=sans(13, True), fill=GREY, anchor="la")
            y += px(24)
        y += px(20)
        dr.line([(P, y), (W - P, y)], fill=GREY, width=1)
        y += px(22)

    dr.text((P, y), "À NE PAS RATER", font=sans(12), fill=GREY, anchor="la")
    y += px(30)
    for e in c["echeances"]:
        if y + px(28) > TAB_Y - px(64):
            break
        dr.text((P, y), e["q"], font=sans(12, True), fill=GREY, anchor="la")
        li = couper(dr, e["t"], serif(17), W - 2 * P - px(210), 1)
        dr.text((P + px(210), y - px(1)), li[0] if li else e["t"], font=serif(17), fill=INK, anchor="la")
        y += px(28)

    for n, li in enumerate(couper(dr, c.get("rituels", ""), sans(12, True), W - 2 * P, 2)):
        dr.text((W // 2, TAB_Y - px(40) + n * px(22)), li, font=sans(12, True), fill=GREY, anchor="ma")
    tabbar(dr, 1)
    im.save("rows/objectifs.png", optimize=True)


make_objectifs()

import shutil
make_clock()
for _ph in PHASES:
    make_home(_ph)
_cur = phase_de(now)
shutil.copyfile(f"dashboard_{_cur}.png", "dashboard.png")
shutil.copyfile(f"layout_{_cur}.txt", "layout.txt")
SITE["phase"] = _cur

SITE["maj"] = now.isoformat()
SITE["semaine"] = wk
json.dump(SITE, open("rows/site.json", "w", encoding="utf-8"), ensure_ascii=False)
# horodatage du dernier changement de data.json : le Kindle ne rétablit
# que ses cochages plus récents que celui-ci
with open("rows/maj.txt", "w") as fh:
    fh.write(str(int(data.get("maj", 0) or 0)))
