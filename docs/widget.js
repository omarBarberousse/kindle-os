// Widget Kindle OS pour Scriptable — météo + tâches du jour (style croquis)
const RAW = "https://raw.githubusercontent.com/omarBarberousse/kindle-os/main/";
const get = async (p) => new Request(RAW + p + "?t=" + Date.now()).loadJSON();

let data, site;
try { [data, site] = await Promise.all([get("data.json"), get("rows/site.json")]); }
catch (e) { data = null; }

const papier = Color.dynamic(new Color("#ecebe7"), new Color("#121212"));
const encre = Color.dynamic(new Color("#141414"), new Color("#ecebe7"));
const doux = Color.dynamic(new Color("#5f5f5b"), new Color("#9b9b96"));
const main = (n, s) => new Font("Noteworthy-Light", s);
const gras = (s) => new Font("Noteworthy-Bold", s);

const w = new ListWidget();
w.backgroundColor = papier;
w.setPadding(12, 14, 12, 14);
w.refreshAfterDate = new Date(Date.now() + 20 * 60 * 1000);
w.url = "https://omarbarberousse.github.io/kindle-os/";

if (!data) {
  const t = w.addText("Données indisponibles");
  t.textColor = doux; t.font = main(0, 15);
} else {
  const ligne = w.addStack();
  ligne.layoutHorizontally();

  // Météo
  const g = ligne.addStack();
  g.layoutVertically();
  g.size = new Size(92, 0);
  const m = site && site.meteo;
  if (m) {
    const t = g.addText(m.temp + "°");
    t.font = gras(34); t.textColor = encre;
    const c = g.addText(m.ciel || "");
    c.font = main(0, 13); c.textColor = doux;
    g.addSpacer(6);
    for (const x of (m.cases || []).slice(0, 3)) {
      const l = g.addText(x.tmax + "°/" + x.tmin + "°  " + (x.pluie ? x.pluie + "%" : "☁︎"));
      l.font = main(0, 11); l.textColor = doux;
      l.lineLimit = 1;
    }
  }

  ligne.addSpacer(10);

  // Tâches
  const d = ligne.addStack();
  d.layoutVertically();
  const titre = d.addText("AUJOURD'HUI");
  titre.font = gras(11); titre.textColor = doux;
  d.addSpacer(4);
  const todos = data.todos || [];
  if (!todos.length) {
    const v = d.addText("Rien à faire");
    v.font = main(0, 15); v.textColor = doux;
  }
  for (const x of todos.slice(0, 5)) {
    const r = d.addText((x.done ? "☑︎ " : "☐ ") + x.t);
    r.font = main(0, 15);
    r.textColor = x.done ? doux : encre;
    r.lineLimit = 1;
    d.addSpacer(2);
  }
}

if (config.runsInWidget) Script.setWidget(w);
else await w.presentMedium();
Script.complete();
