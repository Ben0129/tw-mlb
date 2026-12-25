"""網站產生器：shared_data/output 的 JSON → site/ 靜態網頁（可直接放上 GitHub Pages）。

用法：
    python build_site.py          # 產生到 site/
    python build_site.py --open   # 產生後用瀏覽器打開首頁

頁面：
    index.html            首頁（搜尋、台將動態、30 隊、焦點球員）
    taiwan.html           台將專區（依層級分組）
    teams/{縮寫}.html      球隊頁（戰績、40 人名單）
    players/{id}.html     球員頁（基本資料、生涯、逐年成績、獎項、時間軸、相關影片）
    search.json           站內搜尋資料
網站名稱、頻道連結在 site_config.json 修改。
"""
from __future__ import annotations

import argparse
import csv
import json
import shutil
import webbrowser
from datetime import datetime
from html import escape
from pathlib import Path
from typing import Any

import charts
import lookup as L
import studio_export
import team_map

SITE_DIR = L.SHARED_DIR / "site"
ASSETS_SRC = L.SHARED_DIR / "site_assets"
CONFIG = json.loads((L.SHARED_DIR / "site_config.json").read_text(encoding="utf-8"))
CANDIDATES_CSV = L.NAMES_DIR / "taiwanese_candidates.csv"

LEVEL_ORDER = ["大聯盟", "3A", "2A", "高階1A", "1A", "新人聯盟"]
HAND = {"L": "左", "R": "右", "S": "左右"}

HIT_COLS = [("season", "年度"), ("teamZh", "球隊"), ("g", "出賽"), ("avg", "打擊率"), ("hits", "安打"),
            ("homeRuns", "全壘打"), ("rbi", "打點"), ("runs", "得分"), ("stolenBases", "盜壘"),
            ("obp", "上壘率"), ("slg", "長打率"), ("ops", "OPS")]
PIT_COLS = [("season", "年度"), ("teamZh", "球隊"), ("g", "出賽"), ("gs", "先發"), ("wins", "勝"), ("losses", "敗"),
            ("saves", "救援"), ("era", "防禦率"), ("ip", "局數"), ("strikeOuts", "三振"), ("whip", "WHIP")]


def e(value: Any) -> str:
    return escape("" if value is None else str(value))


# ---------- 讀資料 ----------

def load_players() -> dict[int, dict[str, Any]]:
    folder = L.OUTPUT_DIR / "players"
    return {int(p.stem): json.loads(p.read_text(encoding="utf-8")) for p in folder.glob("*.json")} if folder.exists() else {}


def load_teams() -> dict[int, dict[str, Any]]:
    """有 fetch_teams 的結果就用；沒有就只用 teams_zh.csv 的基本資料。"""
    folder = L.OUTPUT_DIR / "teams"
    teams: dict[int, dict[str, Any]] = {}
    for tid, row in L.teams().items():
        path = folder / f"{tid}.json"
        if path.exists():
            teams[tid] = json.loads(path.read_text(encoding="utf-8"))
        else:
            teams[tid] = {"id": tid, "abbr": row["縮寫"], "en": row["英文全名"], "zh": row["中文名"],
                          "subLeague": row["聯盟"], "division": row["分區"], "color": row["主色"],
                          "record": {}, "roster": [], "season": None}
    return teams


def load_candidates() -> dict[int, dict[str, str]]:
    if not CANDIDATES_CSV.exists():
        return {}
    with CANDIDATES_CSV.open(encoding="utf-8-sig", newline="") as handle:
        return {int(r["mlb_id"]): r for r in csv.DictReader(handle) if r.get("mlb_id", "").isdigit()}


# ---------- 共用版型 ----------

def page(title: str, body: str, root: str, active: str = "") -> str:
    def nav(href: str, label: str, key: str) -> str:
        cls = ' class="on"' if key == active else ""
        return f'<a href="{root}{href}"{cls}>{label}</a>'

    full_title = f"{title}｜{CONFIG['siteName']}" if title else CONFIG["siteName"]
    return f"""<!DOCTYPE html>
<html lang="zh-Hant-TW">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(full_title)}</title>
<meta name="description" content="{e(CONFIG['tagline'])}">
<link rel="stylesheet" href="{root}assets/style.css">
</head>
<body data-root="{root}">
<header class="top">
  <div class="wrap top-inner">
    <a class="brand" href="{root}index.html"><span class="brand-mark">⚾</span>{e(CONFIG['siteName'])}</a>
    <nav>{nav('index.html', '首頁', 'home')}{nav('taiwan.html', '台將專區', 'taiwan')}{nav('players.html', '球員', 'players')}{nav('teams.html', '球隊', 'teams')}{nav('leaders.html', '排行榜', 'leaders') if (L.OUTPUT_DIR / 'leaders.json').exists() else ''}</nav>
    <div class="search">
      <input id="q" type="search" placeholder="搜尋球員或球隊（中英文皆可）" autocomplete="off">
      <ul id="results" hidden></ul>
    </div>
  </div>
</header>
<main class="wrap">
{body}
</main>
<footer class="foot">
  <div class="wrap">
    <p>資料來源：MLB Stats API　｜　最後更新：{datetime.now():%Y-%m-%d %H:%M}</p>
    <p>本站為非官方粉絲網站，與 Major League Baseball 及各球團無關。<a href="{e(CONFIG['channelUrl'])}" target="_blank" rel="noopener">{e(CONFIG['channelName'])}</a></p>
  </div>
</footer>
<script src="{root}assets/search.js"></script>
</body>
</html>
"""


def team_badge(team: dict[str, Any] | None, root: str, small: bool = False) -> str:
    if not team:
        return ""
    cls = "badge sm" if small else "badge"
    return f'<a class="{cls}" style="--tc:{e(team.get("color", "#444"))}" href="{root}teams/{e(team["abbr"])}.html">{e(team["abbr"])}</a>'


def player_link(pid: int, name: str, root: str, players: dict[int, Any]) -> str:
    return f'<a href="{root}players/{pid}.html">{e(name)}</a>' if pid in players else e(name)


def table(rows: list[dict[str, Any]], cols: list[tuple[str, str]], career: dict[str, Any] | None = None) -> str:
    if not rows:
        return '<p class="muted">尚無紀錄</p>'
    head = "".join(f"<th>{label}</th>" for _, label in cols)
    body = "".join("<tr>" + "".join(f"<td>{e(r.get(k, ''))}</td>" for k, _ in cols) + "</tr>" for r in rows)
    foot = ""
    if career:
        cells = "".join(f"<td>{e(career.get(k, ''))}</td>" for k, _ in cols[2:])
        foot = f'<tfoot><tr><td colspan="2">生涯</td>{cells}</tr></tfoot>'
    return f'<div class="tbl"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody>{foot}</table></div>'


def tiles(items: list[tuple[str, Any]]) -> str:
    cells = "".join(f'<div class="tile"><b>{e(v if v not in (None, "") else "—")}</b><span>{e(k)}</span></div>' for k, v in items)
    return f'<div class="tiles">{cells}</div>'


# ---------- 球員頁 ----------

def player_page(p: dict[str, Any], teams: dict[int, Any], players: dict[int, Any]) -> str:
    root = "../"
    team = teams.get(p.get("teamId"))
    color = team["color"] if team else "#1b2a41"
    facts = [
        ("守位", p.get("positionZh")),
        ("背號", p.get("number") and f"#{p['number']}"),
        ("投打", f"{HAND.get(p.get('throws'), '')}投{HAND.get(p.get('bats'), '')}打" if p.get("throws") else ""),
        ("出生", " ".join(x for x in [p.get("birthDate", ""), p.get("birthCountryZh", "")] if x)),
        ("年齡", p.get("age") and f"{p['age']} 歲"),
        ("身高體重", f"{p['heightCm']} 公分 / {p['weightKg']} 公斤" if p.get("heightCm") and p.get("weightKg") else ""),
        ("大聯盟初登場", p.get("debut")),
    ]
    fact_html = "".join(f"<div><dt>{k}</dt><dd>{e(v)}</dd></div>" for k, v in facts if v)
    sub = f'<span class="en">{e(p["en"])}</span>' if p["zh"] != p["en"] else ""
    tw = '<span class="tw">台將</span>' if p.get("isTaiwanese") else ""
    team_line = f'{team_badge(team, root)} {e(team["zh"])}' if team else '<span class="muted">目前無所屬球隊</span>'
    if team and p.get("affiliate"):
        team_line += f'<span class="aff">小聯盟：{e(p["affiliate"]["name"])}</span>'

    sections = []
    chart_color = charts.mark_color(team["color"] if team else None)

    def chart_block(role: str) -> str:
        figs = charts.radar_chart(p[role][-1], role, chart_color) + charts.trend_charts(p[role], role, chart_color)
        return f'<h3>數據圖表</h3><div class="charts">{figs}</div>'

    ch, cp = p.get("careerHitting") or {}, p.get("careerPitching") or {}
    show_hit = bool(p.get("hitting")) and (not p.get("isPitcher") or p.get("isTwoWay"))
    show_pit = bool(p.get("pitching")) and (p.get("isPitcher") or p.get("isTwoWay"))
    if show_hit:
        last = p["hitting"][-1]
        sections.append(f"""<section><h2>打擊成績</h2>
<h3>{last['season']} 球季</h3>{tiles([('打擊率', last.get('avg')), ('全壘打', last.get('homeRuns')), ('打點', last.get('rbi')), ('盜壘', last.get('stolenBases')), ('OPS', last.get('ops'))])}
<h3>生涯</h3>{tiles([('打擊率', ch.get('avg')), ('安打', ch.get('hits')), ('全壘打', ch.get('homeRuns')), ('打點', ch.get('rbi')), ('OPS', ch.get('ops'))])}
{chart_block('hitting')}
<h3>逐年成績（例行賽）</h3>{table(p['hitting'], HIT_COLS, ch)}
{('<h3>季後賽</h3>' + table(p['postHitting'], HIT_COLS, p.get('postCareerHitting'))) if p.get('postHitting') else ''}
</section>""")
    if show_pit:
        last = p["pitching"][-1]
        sections.append(f"""<section><h2>投球成績</h2>
<h3>{last['season']} 球季</h3>{tiles([('防禦率', last.get('era')), ('勝-敗', f"{last.get('wins')}-{last.get('losses')}"), ('三振', last.get('strikeOuts')), ('局數', last.get('ip')), ('WHIP', last.get('whip'))])}
<h3>生涯</h3>{tiles([('防禦率', cp.get('era')), ('勝-敗', f"{cp.get('wins')}-{cp.get('losses')}" if cp else ''), ('三振', cp.get('strikeOuts')), ('救援', cp.get('saves')), ('WHIP', cp.get('whip'))])}
{chart_block('pitching')}
<h3>逐年成績（例行賽）</h3>{table(p['pitching'], PIT_COLS, cp)}
{('<h3>季後賽</h3>' + table(p['postPitching'], PIT_COLS, p.get('postCareerPitching'))) if p.get('postPitching') else ''}
</section>""")
    if not sections:
        sections.append('<section><h2>成績</h2><p class="muted">尚無大聯盟出賽紀錄。小聯盟成績之後會加入。</p></section>')

    side = []
    if p.get("videos"):
        vids = "".join(f'<div class="video"><iframe src="https://www.youtube-nocookie.com/embed/{e(v)}" loading="lazy" allowfullscreen title="相關影片"></iframe></div>' for v in p["videos"])
        side.append(f"<section><h2>相關影片</h2>{vids}</section>")
    if p.get("awards"):
        merged: dict[str, set[int]] = {}
        for a in p["awards"]:  # 美聯、國聯同名獎項（明星賽、銀棒…）合併
            merged.setdefault(a["zh"], set()).update(a["seasons"])
        aw = "".join(f'<li><b>{e(zh)}</b>{"<em>×" + str(len(ss)) + "</em>" if len(ss) > 1 else ""}<span>{e("、".join(map(str, sorted(ss))))}</span></li>'
                     for zh, ss in sorted(merged.items(), key=lambda kv: -len(kv[1])))
        side.append(f'<section><h2>主要獎項</h2><ul class="awards">{aw}</ul></section>')
    if p.get("timeline"):
        tl = "".join(f'<li><time>{t["year"]}</time><span>{e(t["text"])}</span></li>' for t in p["timeline"])
        side.append(f'<section><h2>生涯時間軸</h2><ol class="timeline">{tl}</ol></section>')

    # 有大聯盟成績才放按鈕；studioUrl 留空就不顯示
    studio = CONFIG.get("studioUrl")
    make_video = (f'<a class="make-video" href="{e(studio)}?player={p["id"]}" target="_blank" rel="noopener">用這位球員做影片</a>'
                  if studio and (p.get("hitting") or p.get("pitching")) else "")
    body = f"""
<section class="hero" style="--tc:{e(color)}">
  <div class="hero-text">
    <p class="crumb">{team_line}</p>
    <h1>{e(p['zh'])} {tw}</h1>
    {sub}
    {make_video}
  </div>
  <dl class="facts">{fact_html}</dl>
</section>
<div class="cols">
  <div class="main-col">{''.join(sections)}</div>
  <aside class="side-col">{''.join(side)}</aside>
</div>
<p class="muted small">資料更新：{e(p.get('fetchedAt'))}</p>
"""
    return page(p["zh"], body, root)


# ---------- 球隊頁 ----------

def team_page(t: dict[str, Any], players: dict[int, Any]) -> str:
    root = "../"
    rec = t.get("record") or {}
    record = ""
    if rec:
        record = tiles([("戰績", f"{rec.get('wins')}-{rec.get('losses')}"), ("勝率", rec.get("pct")),
                        ("分區排名", rec.get("divisionRank") and f"第 {rec['divisionRank']} 名"),
                        ("得失分差", rec.get("runDiff")), ("勝差", rec.get("gamesBack"))])
    roster_html = '<p class="muted">名單尚未抓取（執行 fetch_teams.py 後會出現）。</p>'
    if t.get("roster"):
        rows = "".join(
            f'<tr><td>{e(r["number"])}</td><td>{player_link(r["id"], r["zh"], root, players)}'
            f'{" <span class=tw>台將</span>" if r.get("isTaiwanese") else ""}</td>'
            f'<td class="en">{e(r["en"]) if r["zh"] != r["en"] else ""}</td><td>{e(r["positionZh"])}</td></tr>'
            for r in t["roster"])
        roster_html = f'<div class="tbl"><table class="roster"><thead><tr><th>背號</th><th>球員</th><th></th><th>守位</th></tr></thead><tbody>{rows}</tbody></table></div>'
    featured = [p for p in players.values() if p.get("teamId") == t["id"]]
    feat = ""
    if featured:
        feat = f'<section><h2>焦點球員</h2><div class="cards">{"".join(player_card(p, root) for p in featured)}</div></section>'
    season = f"{t['season']} 球季" if t.get("season") else ""
    body = f"""
<section class="hero" style="--tc:{e(t['color'])}">
  <div class="hero-text">
    <p class="crumb">{e(t['subLeague'])}{e(t['division'])}</p>
    <h1>{e(t['zh'])}</h1>
    <span class="en">{e(t['en'])}</span>
  </div>
  <div class="hero-badge">{e(t['abbr'])}</div>
</section>
{f'<section><h2>{season}戰績</h2>{record}</section>' if record else ''}
{feat}
<section><h2>球員名單</h2>{roster_html}</section>
"""
    return page(t["zh"], body, root)


# ---------- 列表與首頁 ----------

def player_card(p: dict[str, Any], root: str) -> str:
    team = L.find_team(p.get("teamId"))
    color = team["主色"] if team else "#555"
    if p.get("isPitcher") and p.get("pitching"):
        s = p["pitching"][-1]
        stat = f"{s['season']}｜防禦率 {s.get('era')}・{s.get('strikeOuts')} K"
    elif p.get("hitting"):
        s = p["hitting"][-1]
        stat = f"{s['season']}｜{s.get('avg')}・{s.get('homeRuns')} 轟・OPS {s.get('ops')}"
    else:
        stat = "尚無大聯盟成績"
    tw = '<span class="tw">台將</span>' if p.get("isTaiwanese") else ""
    return (f'<a class="card" href="{root}players/{p["id"]}.html" style="--tc:{e(color)}">'
            f'<span class="card-team">{e(p.get("teamZh"))}・{e(p.get("positionZh"))}</span>'
            f'<b>{e(p["zh"])} {tw}</b><span class="en">{e(p["en"]) if p["zh"] != p["en"] else ""}</span>'
            f'<span class="card-stat">{e(stat)}</span></a>')


def division_grid(teams: dict[int, Any], root: str) -> str:
    groups: dict[str, list[dict[str, Any]]] = {}
    for t in teams.values():
        groups.setdefault(f"{t['subLeague']}{t['division']}", []).append(t)
    order = ["美聯東區", "美聯中區", "美聯西區", "國聯東區", "國聯中區", "國聯西區"]
    out = []
    for key in order:
        ts = sorted(groups.get(key, []), key=lambda t: (t.get("record", {}).get("divisionRank") or "9", t["abbr"]))
        items = "".join(
            f'<li><a href="{root}teams/{e(t["abbr"])}.html">'
            f'<i style="background:{e(t["color"])}"></i>{e(t["zh"])}'
            f'{"<em>" + str(t["record"]["wins"]) + "-" + str(t["record"]["losses"]) + "</em>" if t.get("record") else ""}</a></li>'
            for t in ts)
        out.append(f'<div class="div"><h3>{key}</h3><ul>{items}</ul></div>')
    return f'<div class="divs">{"".join(out)}</div>'


def taiwan_list(players: dict[int, Any], candidates: dict[int, Any], root: str) -> tuple[str, int]:
    tw_ids = [pid for pid in L.players_zh() if L.is_taiwanese(pid)]
    groups: dict[str, list[str]] = {}
    for pid in tw_ids:
        row, cand, p = L.players_zh()[pid], candidates.get(pid, {}), players.get(pid)
        level = cand.get("層級") or ("大聯盟" if p and (p.get("hitting") or p.get("pitching")) else "其他")
        name = row["中文名"] or row["英文名"]
        org = cand.get("母隊") or (p or {}).get("teamZh", "")
        pos = cand.get("守位") or (p or {}).get("positionZh", "")
        link = f'<span class="name">{player_link(pid, name, root, players)}</span>'
        en = f'<span class="en">{e(row["英文名"])}</span>' if row["中文名"] else ""
        groups.setdefault(level, []).append(f"<li>{link}{en}<span class='meta'>{e(org)}・{e(pos)}</span></li>")
    html = []
    for level in [*LEVEL_ORDER, "其他"]:
        if groups.get(level):
            html.append(f'<div class="level"><h3>{level}<em>{len(groups[level])} 人</em></h3><ul class="twlist">{"".join(groups[level])}</ul></div>')
    return "".join(html), len(tw_ids)


# ---------- 球員總覽（依守備身份分類） ----------

ROLE_ORDER = [("hit", "打者"), ("sp", "先發投手"), ("rp", "後援投手"), ("two", "二刀流"), ("none", "尚無大聯盟紀錄")]


def _f(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def player_role(p: dict[str, Any]) -> str:
    """打者／先發投手／後援投手／二刀流；沒有大聯盟成績的另外一組。先發、後援依最近一季先發場次是否過半判斷。"""
    if p.get("isTwoWay") and (p.get("hitting") or p.get("pitching")):
        return "two"
    if p.get("isPitcher"):
        if not p.get("pitching"):
            return "none"
        last = p["pitching"][-1]
        g, gs = _f(last.get("g")) or 0, _f(last.get("gs")) or 0
        return "sp" if g and gs / g >= 0.5 else "rp"
    return "hit" if p.get("hitting") else "none"


def _cell(value: Any, sort: Any = None) -> str:
    """數字欄：data-v 給排序用（空值排最後）。"""
    v = _f(value) if sort is None else sort
    return f'<td data-v="{"" if v is None else v}">{e(value if value not in (None, "") else "—")}</td>'


def _name_cell(p: dict[str, Any], root: str) -> str:
    tw = ' <span class="tw">台將</span>' if p.get("isTaiwanese") else ""
    en = f'<small>{e(p["en"])}</small>' if p["zh"] != p["en"] else ""
    return f'<td class="pname" data-v="{e(p["en"])}"><a href="{root}players/{p["id"]}.html">{e(p["zh"])}</a>{tw}{en}</td>'


def players_page(players: dict[int, Any], teams: dict[int, Any], candidates: dict[int, Any]) -> str:
    groups: dict[str, list[dict[str, Any]]] = {}
    for p in players.values():
        groups.setdefault(player_role(p), []).append(p)

    def team_cell(p: dict[str, Any]) -> str:
        t = teams.get(p.get("teamId"))
        return f'<td data-v="{e(t["abbr"] if t else "")}">{team_badge(t, "", small=True)} {e(p.get("teamZh"))}</td>'

    def hit_row(p):
        s = p["hitting"][-1]
        return (f'<tr>{_name_cell(p, "")}{team_cell(p)}<td>{e(p.get("positionZh"))}</td>{_cell(s["season"])}{_cell(s.get("g"))}'
                f'{_cell(s.get("avg"))}{_cell(s.get("homeRuns"))}{_cell(s.get("rbi"))}{_cell(s.get("stolenBases"))}{_cell(s.get("ops"))}</tr>')

    def pit_row(p):
        s = p["pitching"][-1]
        return (f'<tr>{_name_cell(p, "")}{team_cell(p)}{_cell(s["season"])}{_cell(s.get("g"))}{_cell(s.get("gs"))}'
                f'<td data-v="{_f(s.get("wins")) or 0}">{e(s.get("wins"))}-{e(s.get("losses"))}</td>{_cell(s.get("saves"))}'
                f'{_cell(s.get("era"))}{_cell(s.get("ip"), charts.ip_to_float(s.get("ip")))}{_cell(s.get("strikeOuts"))}{_cell(s.get("whip"))}</tr>')

    def two_row(p):
        h = p["hitting"][-1] if p.get("hitting") else {}
        s = p["pitching"][-1] if p.get("pitching") else {}
        return (f'<tr>{_name_cell(p, "")}{team_cell(p)}{_cell(h.get("season") or s.get("season"))}{_cell(h.get("avg"))}'
                f'{_cell(h.get("homeRuns"))}{_cell(h.get("ops"))}{_cell(s.get("era"))}{_cell(s.get("strikeOuts"))}'
                f'{_cell(s.get("ip"), charts.ip_to_float(s.get("ip")))}</tr>')

    def none_row(p):
        cand = candidates.get(p["id"], {})
        org = p.get("teamZh") or cand.get("母隊", "")  # 以每天抓的最新資料為準
        aff = (p.get("affiliate") or {}).get("name") or cand.get("球隊", "")
        return f'<tr>{_name_cell(p, "")}<td>{e(org)}</td><td>{e(aff)}</td><td>{e(p.get("positionZh"))}</td></tr>'

    HIT_H = ["球員", "球隊", "守位", "年度", "出賽", "打擊率", "全壘打", "打點", "盜壘", "OPS"]
    PIT_H = ["球員", "球隊", "年度", "出賽", "先發", "勝-敗", "救援", "防禦率", "局數", "三振", "WHIP"]
    spec = {  # 角色 → (欄位標題, 產生列, 預設排序欄, 由小到大？)
        "hit": (HIT_H, hit_row, "OPS", False), "sp": (PIT_H, pit_row, "防禦率", True),
        "rp": (PIT_H, pit_row, "防禦率", True),
        "two": (["球員", "球隊", "年度", "打擊率", "全壘打", "OPS", "防禦率", "三振", "局數"], two_row, "OPS", False),
        "none": (["球員", "母隊", "所屬小聯盟球隊", "守位"], none_row, "", False),
    }
    tabs = ['<button type="button" data-tab="all" class="on">全部</button>']
    sections = []
    for key, label in ROLE_ORDER:
        rows = groups.get(key, [])
        if not rows:
            continue
        heads, make_row, default, asc = spec[key]
        tabs.append(f'<button type="button" data-tab="{key}">{label}<em>{len(rows)}</em></button>')
        ths = "".join(f'<th{" data-default=" + ("asc" if asc else "desc") if h == default else ""}>{h}</th>' for h in heads)
        note = "<p class='muted small'>小聯盟成績之後會加入。</p>" if key == "none" else ""
        sections.append(f'<section class="role" data-role="{key}"><h2>{label}<em class="cnt">{len(rows)} 人</em></h2>{note}'
                        f'<div class="tbl"><table class="sortable plist"><thead><tr>{ths}</tr></thead>'
                        f'<tbody>{"".join(make_row(p) for p in sorted(rows, key=lambda p: p["en"]))}</tbody></table></div></section>')
    return f"""
<section class="intro"><h1>球員</h1><p>本站收錄 {len(players)} 位球員，依守備身份分類，顯示最近一季成績。點欄位標題可以排序；先發、後援依最近一季先發場次是否過半判斷。</p></section>
<div class="tabs" role="group" aria-label="球員分類">{''.join(tabs)}</div>
{''.join(sections)}
<script src="assets/tables.js" defer></script>"""


# ---------- 個人成績排行榜 ----------

def leaders_page(players: dict[int, Any], teams: dict[int, Any]) -> str | None:
    path = L.OUTPUT_DIR / "leaders.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    from fetch_leaders import CATEGORIES  # 項目名稱與順序只在一處維護

    def board(key: str, label: str, rows: list[dict[str, Any]]) -> str:
        items = []
        for r in rows:
            name = player_link(r["id"], r["zh"], "", players)
            tw = ' <span class="tw">台將</span>' if r.get("isTaiwanese") else ""
            en = f'<small>{e(r["en"])}</small>' if r.get("hasZhName") else ""
            items.append(f'<li{" class=lead1" if r["rank"] == 1 else ""}><b class="rk">{e(r["rank"])}</b>'
                         f'<span class="who">{name}{tw}{en}</span>{team_badge(teams.get(r.get("teamId")), "", small=True)}'
                         f'<span class="v">{e(r["value"])}</span></li>')
        return f'<div class="board"><h3>{e(label)}</h3><ol>{"".join(items) or "<li class=muted>尚無資料</li>"}</ol></div>'

    tabs, scopes = [], []
    for i, (key, scope) in enumerate(data["scopes"].items()):
        tabs.append(f'<button type="button" data-tab="{key}"{" class=on" if i == 0 else ""}>{e(scope["name"])}</button>')
        blocks = "".join(
            f'<h2>{"打擊" if group == "hitting" else "投球"}</h2><div class="boards">'
            + "".join(board(cat, label, scope.get(group, {}).get(cat, [])) for cat, label in cats.items()) + "</div>"
            for group, cats in CATEGORIES.items())
        scopes.append(f'<section class="role" data-role="{key}"><p class="scope-name">{e(scope["name"])}</p>{blocks}</section>')
    return f"""
<section class="intro"><h1>個人成績排行榜</h1><p>{data['season']} 球季例行賽前 10 名（並列會一起列出）。打擊率、OPS、防禦率、WHIP 只列規定打席或規定局數以上的球員。資料來源 MLB Stats API，更新於 {e(data['updatedAt'])}。</p></section>
<div class="tabs single" role="group" aria-label="排行範圍">{''.join(tabs)}</div>
{''.join(scopes)}
<script src="assets/tables.js" defer></script>"""


def build(open_browser: bool = False) -> Path:
    players, teams, candidates = load_players(), load_teams(), load_candidates()
    if not players:  # 避免用空資料蓋掉線上網站
        raise SystemExit("✗ output/players/ 沒有任何球員資料，先執行 fetch_players.py；不產生網站")
    if SITE_DIR.exists():
        shutil.rmtree(SITE_DIR)
    (SITE_DIR / "players").mkdir(parents=True)
    (SITE_DIR / "teams").mkdir()
    shutil.copytree(ASSETS_SRC, SITE_DIR / "assets")

    for p in players.values():
        (SITE_DIR / "players" / f"{p['id']}.html").write_text(player_page(p, teams, players), encoding="utf-8")
    for t in teams.values():
        (SITE_DIR / "teams" / f"{t['abbr']}.html").write_text(team_page(t, players), encoding="utf-8")

    tw_html, tw_count = taiwan_list(players, candidates, "")
    (SITE_DIR / "taiwan.html").write_text(page("台將專區", f"""
<section class="intro"><h1>台將專區</h1><p>目前在美國職棒體系的台灣球員，共 {tw_count} 人，依層級排列。</p></section>
<div class="levels">{tw_html}</div>""", "", "taiwan"), encoding="utf-8")

    (SITE_DIR / "players.html").write_text(page("球員", players_page(players, teams, candidates), "", "players"), encoding="utf-8")
    leaders = leaders_page(players, teams)  # 有 fetch_leaders 的資料才會產生
    if leaders:
        (SITE_DIR / "leaders.html").write_text(page("排行榜", leaders, "", "leaders"), encoding="utf-8")

    wins = charts.wins_chart(teams, "")  # 有 fetch_teams 的戰績才會畫
    wins_html = f"<section><h2>勝場排行</h2>{wins}</section>" if wins else ""
    (SITE_DIR / "teams.html").write_text(page("球隊", f"""
<section class="intro"><h1>30 隊</h1><p>點選球隊看戰績與球員名單。</p></section>{team_map.team_map(teams, '')}{division_grid(teams, '')}
{wins_html}""", "", "teams"), encoding="utf-8")

    tw_players = [p for p in players.values() if p.get("isTaiwanese")]
    featured = sorted((p for p in players.values() if p.get("hasZhName") and not p.get("isTaiwanese")),
                      key=lambda p: (p.get("teamZh", ""), p["en"]))
    home = f"""
<section class="intro home">
  <h1>{e(CONFIG['siteName'])}</h1>
  <p>{e(CONFIG['tagline'])}</p>
</section>
<section><h2>台將專區 <a class="more" href="taiwan.html">看全部 {tw_count} 位 →</a></h2>
{('<div class="cards">' + ''.join(player_card(p, '') for p in tw_players) + '</div>') if tw_players else '<p class="muted">台將資料整理中，先到 <a href="taiwan.html">台將專區</a> 看名單。</p>'}
</section>
<section><h2>30 隊 <a class="more" href="teams.html">球隊總覽 →</a></h2>{division_grid(teams, '')}</section>
<section><h2>焦點球員</h2><div class="cards">{''.join(player_card(p, '') for p in featured)}</div></section>
"""
    (SITE_DIR / "index.html").write_text(page("", home, "", "home"), encoding="utf-8")

    search = [{"t": "p", "id": p["id"], "zh": p["zh"], "en": p["en"], "nick": p.get("nicknames", []),
               "sub": f"{p.get('teamZh', '')}・{p.get('positionZh', '')}"} for p in players.values()]
    search += [{"t": "t", "id": t["abbr"], "zh": t["zh"], "en": t["en"], "nick": [t["abbr"]],
                "sub": f"{t['subLeague']}{t['division']}"} for t in teams.values()]
    (SITE_DIR / "search.json").write_text(json.dumps(search, ensure_ascii=False), encoding="utf-8")
    (SITE_DIR / ".nojekyll").write_text("", encoding="utf-8")
    studio = studio_export.export(players, SITE_DIR)  # 給 MLB 影片製作站讀的資料庫
    if studio:
        print(studio)

    print(f"網站已產生：{len(players)} 位球員頁、{len(teams)} 個球隊頁 → {SITE_DIR}")
    if open_browser:
        webbrowser.open((SITE_DIR / "index.html").as_uri())
    return SITE_DIR


def main() -> None:
    parser = argparse.ArgumentParser(description="產生靜態網站到 site/")
    parser.add_argument("--open", action="store_true", help="產生後用瀏覽器打開")
    build(parser.parse_args().open)


if __name__ == "__main__":
    main()
