"""Weekly paper counts per task / application, and the line charts on result/index.html.

The counts come from the result CSVs, so the charts are rebuilt on every run.
A week runs from Friday to Thursday (the window of one Saturday run), by 発表日.
A paper in several CSVs (overlapping runs) is counted once; a week is drawn only
when the runs together cover all seven of its days.
"""
import csv
import json
import re
from datetime import date, timedelta

WINDOW = re.compile(r"arxiv_csCV_(\d{4}-\d\d-\d\d)_to_(\d{4}-\d\d-\d\d)")


def week_start(day):
    return day - timedelta(days=(day.weekday() - 4) % 7)  # the Friday on or before


def weekly_counts(result_dir, names):
    """(week start dates, {name: [papers marked ● per week]}, [all papers per week])."""
    papers, covered = {}, set()
    # Folder names are run dates, so a later run's row replaces an earlier one.
    for path in sorted(result_dir.glob("*/*.csv")):
        window = WINDOW.fullmatch(path.stem)
        if not window:
            continue
        day, last = date.fromisoformat(window[1]), date.fromisoformat(window[2])
        while day <= last:
            covered.add(day)
            day += timedelta(days=1)
        with path.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                papers[row["arXiv ID"]] = row
    weeks = sorted(
        start for start in {week_start(day) for day in covered}
        if all(start + timedelta(days=i) in covered for i in range(7))
    )
    index = {week: i for i, week in enumerate(weeks)}
    series = {name: [0] * len(weeks) for name in names}
    totals = [0] * len(weeks)
    for row in papers.values():
        i = index.get(week_start(date.fromisoformat(row["発表日"])))
        if i is None:
            continue
        totals[i] += 1
        for name in names:
            series[name][i] += row.get(name) == "●"
    return weeks, series, totals


def charts_html(result_dir, groups):
    """The chart section; `groups` is [(title, [column names]), ...]. "" below two weeks."""
    names = [name for _, columns in groups for name in columns]
    weeks, series, totals = weekly_counts(result_dir, names)
    if len(weeks) < 2:
        return ""
    data = {
        "weeks": [week.isoformat() for week in weeks],
        "totals": totals,
        "groups": [
            {"title": title, "series": [{"name": name, "values": series[name]} for name in columns]}
            for title, columns in groups
        ],
    }
    text = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return TEMPLATE.replace("__DATA__", text)


TEMPLATE = """<section id="trend">
<style>
#trend { --s1: #257de0; --s2: #f47230; --s3: #00b894; --s4: #f2a600; --s5: #ee7fac;
  --s6: #008a17; --s7: #6a4ce2; --s8: #ec4647; margin-bottom: 28px; }
@media (prefers-color-scheme: dark) {
  #trend { --s1: #338ced; --s2: #e76624; --s3: #00a888; --s4: #d28e05; --s5: #e24d8b;
    --s6: #0aac23; --s7: #9887ef; --s8: #eb6263; }
}
#trend h2 { display: flex; gap: 12px; align-items: baseline; }
#trend h2 span { flex: 1; }
#trend button { font: inherit; font-size: 12px; padding: 0 8px; border: 1px solid var(--line);
  border-radius: 4px; background: var(--bg); color: var(--fg); cursor: pointer; }
#trend .legend { display: flex; flex-wrap: wrap; gap: 2px 14px; margin: 6px 0 4px; font-size: 12px; }
#trend .legend button { display: inline-flex; gap: 6px; align-items: center; border: 0; padding: 1px 0; }
#trend .legend button.off { opacity: .35; }
#trend svg { display: block; width: 100%; height: auto; overflow: visible; }
#trend svg text { fill: var(--muted); font-size: 11px; }
#trend .grid { stroke: var(--line); stroke-width: 1; opacity: .6; }
#trend .panels { display: grid; grid-template-columns: repeat(auto-fill, minmax(210px, 1fr)); gap: 12px; }
#trend .panel b { font-size: 12px; font-weight: 600; }
#trend .tip { position: fixed; z-index: 2; pointer-events: none; background: var(--bg);
  border: 1px solid var(--line); border-radius: 6px; padding: 6px 10px; font-size: 12px;
  box-shadow: 0 4px 12px rgba(0,0,0,.18); white-space: nowrap; }
#trend .tip div { display: flex; gap: 8px; align-items: center; }
#trend .tip i { font-style: normal; margin-left: auto; padding-left: 12px; font-variant-numeric: tabular-nums; }
#trend table { border-collapse: collapse; font-size: 12px; font-variant-numeric: tabular-nums; }
#trend th, #trend td { border: 1px solid var(--line); padding: 2px 8px; text-align: right; white-space: nowrap; }
#trend th:first-child { text-align: left; }
#trend .scroll { overflow-x: auto; }
</style>
<div id="charts"></div>
<div class="tip" hidden></div>
<script type="application/json" id="trend-data">__DATA__</script>
<script>
(() => {
  const {weeks, totals, groups} = JSON.parse(document.getElementById("trend-data").textContent);
  const NS = "http://www.w3.org/2000/svg";
  const tip = document.querySelector("#trend .tip");
  const md = iso => Number(iso.slice(5, 7)) + "/" + Number(iso.slice(8));
  const range = iso => {
    const end = new Date(iso + "T00:00:00Z");
    end.setUTCDate(end.getUTCDate() + 6);
    return md(iso) + "〜" + md(end.toISOString().slice(0, 10));
  };
  const make = (tag, attrs, parent) => {
    const node = document.createElementNS(NS, tag);
    for (const key in attrs) node.setAttribute(key, attrs[key]);
    return parent.appendChild(node);
  };
  const el = (tag, text, parent) => {
    const node = document.createElement(tag);
    if (text !== "") node.textContent = text;
    return parent.appendChild(node);
  };
  // 8 colors; the 9th and 10th series repeat the first two, dashed.
  const style = i => ({color: `var(--s${i % 8 + 1})`, dash: i >= 8 ? "6 4" : ""});
  const niceStep = max => {
    const base = 10 ** Math.floor(Math.log10(Math.max(max, 1) / 4));
    return [1, 2, 5, 10].map(f => f * base).find(s => s * 4 >= max) || 1;
  };
  const swatch = (s, parent) => {
    const svg = make("svg", {width: 18, height: 8, style: "width:18px;flex:none"}, parent);
    make("line", {x1: 0, y1: 4, x2: 18, y2: 4, "stroke-width": 3, style: `stroke:${s.color}`,
                  "stroke-dasharray": s.dash && "5 3"}, svg);
  };

  // One line chart. `lines` is [{name, values, color, dash}].
  function plot(parent, lines, width, height, label) {
    const left = 36, right = 10, top = 8, bottom = 20;
    const step = niceStep(Math.max(...lines.flatMap(l => l.values), 1));
    const max = step * 4;
    const x = i => left + (width - left - right) * i / (weeks.length - 1);
    const y = v => top + (height - top - bottom) * (1 - v / max);
    const svg = make("svg", {viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": label}, parent);
    for (let k = 0; k <= 4; k++) {
      make("line", {class: "grid", x1: left, x2: width - right, y1: y(k * step), y2: y(k * step)}, svg);
      make("text", {x: left - 6, y: y(k * step) + 4, "text-anchor": "end"}, svg).textContent = k * step;
    }
    const every = Math.ceil(weeks.length / Math.max(Math.floor((width - left) / 48), 1));
    weeks.forEach((w, i) => {
      if ((weeks.length - 1 - i) % every) return;
      make("text", {x: x(i), y: height - 5, "text-anchor": "middle"}, svg).textContent = md(w);
    });
    const cross = make("line", {class: "grid", y1: top, y2: height - bottom, visibility: "hidden"}, svg);
    lines.forEach(l => {
      make("polyline", {points: l.values.map((v, i) => x(i) + "," + y(v)).join(" "), fill: "none",
        style: `stroke:${l.color}`, "stroke-width": 2, "stroke-linejoin": "round",
        "stroke-linecap": "round", "stroke-dasharray": l.dash}, svg);
      const last = l.values.length - 1;
      make("circle", {cx: x(last), cy: y(l.values[last]), r: 4, "stroke-width": 2,
        style: `fill:${l.color};stroke:var(--bg)`}, svg);
    });
    const hide = () => { tip.hidden = true; cross.setAttribute("visibility", "hidden"); };
    svg.addEventListener("pointerleave", hide);
    svg.addEventListener("pointermove", event => {
      const box = svg.getBoundingClientRect();
      const at = (event.clientX - box.left) * width / box.width;
      const i = Math.max(0, Math.min(weeks.length - 1,
        Math.round((at - left) / (width - left - right) * (weeks.length - 1))));
      cross.setAttribute("x1", x(i));
      cross.setAttribute("x2", x(i));
      cross.setAttribute("visibility", "visible");
      tip.replaceChildren();
      el("b", `${range(weeks[i])}（全 ${totals[i]} 件）`, tip);
      [...lines].sort((a, b) => b.values[i] - a.values[i]).forEach(l => {
        const line = el("div", "", tip);
        swatch(l, line);
        el("span", l.name, line);
        el("i", l.values[i], line);
      });
      tip.hidden = false;
      const w = tip.offsetWidth, h = tip.offsetHeight;
      tip.style.left = (event.clientX + 14 + w > innerWidth ? Math.max(event.clientX - 14 - w, 4) : event.clientX + 14) + "px";
      tip.style.top = Math.max(4, Math.min(event.clientY + 14, innerHeight - h - 4)) + "px";
    });
  }

  groups.forEach(group => {
    const box = el("div", "", document.getElementById("charts"));
    const head = el("h2", "", box);
    el("span", `${group.title}ごとの週あたり論文数`, head);
    const button = el("button", "", head);
    const body = el("div", "", box);
    const lines = group.series.map((s, i) => ({...s, ...style(i)}));
    const off = new Set();
    let split = false;
    function draw() {
      tip.hidden = true;
      button.textContent = split ? "重ねて表示" : "個別に表示";
      body.replaceChildren();
      if (split) {
        const panels = el("div", "", body);
        panels.className = "panels";
        lines.forEach(l => {
          const panel = el("div", "", panels);
          panel.className = "panel";
          el("b", `${l.name}（直近 ${l.values[l.values.length - 1]} 件）`, panel);
          plot(panel, [{...l, color: "var(--s1)", dash: ""}], 230, 130, l.name);
        });
        return;
      }
      const legend = el("div", "", body);
      legend.className = "legend";
      lines.forEach(l => {
        const item = el("button", "", legend);
        item.type = "button";
        item.title = "クリックで表示・非表示";
        item.className = off.has(l.name) ? "off" : "";
        item.setAttribute("aria-pressed", !off.has(l.name));
        swatch(l, item);
        el("span", l.name, item);
        item.addEventListener("click", () => {
          off.has(l.name) ? off.delete(l.name) : off.add(l.name);
          draw();
        });
      });
      const shown = lines.filter(l => !off.has(l.name));
      plot(body, shown, 720, 300, `${group.title}ごとの週あたり論文数の折れ線グラフ`);
    }
    button.addEventListener("click", () => { split = !split; draw(); });
    draw();
    const details = el("details", "", box);
    el("summary", "数値の表", details);
    const scroll = el("div", "", details);
    scroll.className = "scroll";
    const table = el("table", "", scroll);
    const header = table.insertRow();
    ["週（金〜木）", ...group.series.map(s => s.name), "全論文"].forEach(t => el("th", t, header));
    weeks.forEach((w, i) => {
      const row = table.insertRow();
      el("th", range(w), row);
      [...group.series.map(s => s.values[i]), totals[i]].forEach(v => el("td", v, row));
    });
  });
})();
</script>
</section>"""
