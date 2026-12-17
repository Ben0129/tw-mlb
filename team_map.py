"""球隊總覽的美國地圖：州界 + 30 隊主場標記（美聯藍色圓形、國聯橘色菱形）。

- 州界：map_data/us_states.json（us-atlas states-albers-10m 轉成的 SVG path，975x610 平面座標）
- 球隊位置：names/teams_zh.csv 的「緯度、經度」，用與 us-atlas 相同的 Albers 投影換算
- 互動（site_assets/team_map.js）：點州或區域按鈕放大、點球隊跳出戰績小卡
沒有 JavaScript 時，點球隊標記會直接進球隊頁。
"""
from __future__ import annotations

import json
import math
from html import escape
from typing import Any

import lookup as L

MAP_JSON = L.SHARED_DIR / "map_data" / "us_states.json"
LEAGUE_CLASS = {"美聯": "al", "國聯": "nl"}
REGIONS = [  # 區域按鈕：(代號, 名稱, 範圍內的球隊)
    ("ne", "東北部", ["NYY", "NYM", "BOS", "PHI", "BAL", "WSH", "PIT", "TOR"]),
    ("lakes", "五大湖", ["CHC", "CWS", "MIL", "DET", "CLE", "CIN", "MIN"]),
    ("ca", "加州", ["LAD", "LAA", "SD", "SF", "ATH"]),
]
STATE_ZH = {
    "Alabama": "阿拉巴馬州", "Alaska": "阿拉斯加州", "Arizona": "亞利桑那州", "Arkansas": "阿肯色州", "California": "加州",
    "Colorado": "科羅拉多州", "Connecticut": "康乃狄克州", "Delaware": "德拉瓦州", "District of Columbia": "華盛頓特區",
    "Florida": "佛羅里達州", "Georgia": "喬治亞州", "Hawaii": "夏威夷州", "Idaho": "愛達荷州", "Illinois": "伊利諾州",
    "Indiana": "印第安納州", "Iowa": "愛荷華州", "Kansas": "堪薩斯州", "Kentucky": "肯塔基州", "Louisiana": "路易斯安那州",
    "Maine": "緬因州", "Maryland": "馬里蘭州", "Massachusetts": "麻薩諸塞州", "Michigan": "密西根州", "Minnesota": "明尼蘇達州",
    "Mississippi": "密西西比州", "Missouri": "密蘇里州", "Montana": "蒙大拿州", "Nebraska": "內布拉斯加州", "Nevada": "內華達州",
    "New Hampshire": "新罕布夏州", "New Jersey": "紐澤西州", "New Mexico": "新墨西哥州", "New York": "紐約州",
    "North Carolina": "北卡羅來納州", "North Dakota": "北達科他州", "Ohio": "俄亥俄州", "Oklahoma": "奧克拉荷馬州",
    "Oregon": "奧勒岡州", "Pennsylvania": "賓夕法尼亞州", "Rhode Island": "羅德島州", "South Carolina": "南卡羅來納州",
    "South Dakota": "南達科他州", "Tennessee": "田納西州", "Texas": "德州", "Utah": "猶他州", "Vermont": "佛蒙特州",
    "Virginia": "維吉尼亞州", "Washington": "華盛頓州", "West Virginia": "西維吉尼亞州", "Wisconsin": "威斯康辛州",
    "Wyoming": "懷俄明州",
}


def _e(value: Any) -> str:
    return escape("" if value is None else str(value))


# ---------- 投影：與 d3.geoAlbersUsa().scale(1300).translate([487.5, 305]) 的本土部分相同 ----------

_P0, _P1 = math.radians(29.5), math.radians(45.5)
_N = (math.sin(_P0) + math.sin(_P1)) / 2
_C = 1 + math.sin(_P0) * (2 * _N - math.sin(_P0))
_R0 = math.sqrt(_C) / _N
_K, _TX, _TY = 1300, 487.5, 305


def _raw(lam: float, phi: float) -> tuple[float, float]:
    r = math.sqrt(_C - 2 * _N * math.sin(phi)) / _N
    return r * math.sin(lam * _N), _R0 - r * math.cos(lam * _N)


_CX, _CY = _raw(math.radians(-0.6), math.radians(38.7))


def project(lat: float, lon: float) -> tuple[float, float]:
    lam = math.radians(((lon + 96 + 180) % 360) - 180)  # rotate([96, 0])
    x, y = _raw(lam, math.radians(lat))
    return _TX + _K * (x - _CX), _TY - _K * (y - _CY)


# ---------- 組合 ----------

def _groups(teams: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    """同一城市（或距離很近）的球隊合成一個標記，例如紐約洋基與大都會。"""
    groups: list[list[dict[str, Any]]] = []
    for t in sorted(teams, key=lambda t: t["abbr"]):
        for g in groups:
            if g[0]["city"] == t["city"] or math.dist(g[0]["xy"], t["xy"]) < 10:  # 洛杉磯＋安那罕也合併
                g.append(t)
                break
        else:
            groups.append([t])
    return groups


def _card(group: list[dict[str, Any]], root: str) -> str:
    cities = "、".join(dict.fromkeys(t["city"] for t in sorted(group, key=lambda t: t["league"])))  # 與下方球隊同順序
    rows = []
    for t in sorted(group, key=lambda t: t["league"]):
        rec = t.get("record") or {}
        if rec.get("wins") is not None:
            gb, streak = rec.get("gamesBack"), rec.get("streak")
            behind = "" if gb in (None, "-") else f"（落後 {_e(gb)} 場）"
            stat = (f'<b class="rec">{rec["wins"]}-{rec["losses"]}</b><span>勝率 {_e(rec.get("pct"))}</span>'
                    f'<span>{_e(t["league"])}{_e(t["division"])}第 {_e(rec.get("divisionRank"))} 名{behind}</span>'
                    + (f'<span>季末 {_e(streak)}</span>' if streak else ""))
        else:
            stat = f'<span>{_e(t["league"])}{_e(t["division"])}・戰績尚未抓取</span>'
        rows.append(f'<li><i class="lg {LEAGUE_CLASS[t["league"]]}"></i>'
                    f'<a href="{root}teams/{_e(t["abbr"])}.html"><strong>{_e(t["zh"])}</strong><small>{_e(t["en"])}</small></a>'
                    f'<div class="st">{stat}</div></li>')
    return f'<p class="mc-city">{_e(cities)}</p><ul>{"".join(rows)}</ul>'


def team_map(teams: dict[int, dict[str, Any]], root: str = "") -> str:
    if not MAP_JSON.exists():
        return ""
    geo = json.loads(MAP_JSON.read_text(encoding="utf-8"))
    vb = " ".join(map(str, geo["viewBox"]))
    states = "".join(
        f'<path d="{s["d"]}" data-bbox="{" ".join(f"{v:g}" for v in s["bbox"])}">'
        f'<title>{_e(STATE_ZH.get(s["name"], s["name"]))}</title></path>' for s in geo["states"])

    placed = []
    for tid, t in teams.items():
        row = L.teams().get(tid, {})
        try:
            lat, lon = float(row["緯度"]), float(row["經度"])
        except (KeyError, ValueError):
            continue
        placed.append(t | {"city": row.get("主場城市", ""), "league": t["subLeague"], "xy": project(lat, lon)})

    marks, cards = [], []
    for i, g in enumerate(_groups(placed)):
        cx = sum(t["xy"][0] for t in g) / len(g)
        cy = sum(t["xy"][1] for t in g) / len(g)
        dots = []
        for j, t in enumerate(sorted(g, key=lambda t: t["league"])):
            ox = (j - (len(g) - 1) / 2) * 15  # 同城市的兩隊左右並排（螢幕上固定間距）
            shape = (f'<circle cx="{ox:g}" cy="0" r="6.5"/>' if t["league"] == "美聯"
                     else f'<rect x="{ox - 5.5:g}" y="-5.5" width="11" height="11" transform="rotate(45 {ox:g} 0)"/>')
            rec = t.get("record") or {}
            tip = f'{t["zh"]}（{t["league"]}）' + (f' {rec["wins"]}-{rec["losses"]}' if rec.get("wins") is not None else "")
            dots.append(f'<a class="tm {LEAGUE_CLASS[t["league"]]}" href="{root}teams/{_e(t["abbr"])}.html" data-g="{i}">'
                        f'<title>{_e(tip)}</title><circle class="hit" cx="{ox:g}" cy="0" r="12"/>{shape}</a>')
        label = "、".join(t["zh"] for t in sorted(g, key=lambda t: t["league"]))  # 城市名放在小卡裡
        lx = (len(g) - 1) * 7.5 + 11
        marks.append(f'<g class="city" transform="translate({cx:.1f} {cy:.1f})"><g class="mk">{"".join(dots)}'
                     f'<text class="mlab" x="{lx:g}" y="4">{_e(label)}</text></g></g>')
        cards.append(f'<div data-g="{i}">{_card(g, root)}</div>')

    def region_box(abbrs: list[str]) -> str:
        pts = [t["xy"] for t in placed if t["abbr"] in abbrs]
        if not pts:
            return ""
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return f'{min(xs):.0f} {min(ys):.0f} {max(xs):.0f} {max(ys):.0f}'

    buttons = '<button type="button" data-box="all" class="on">全美</button>' + "".join(
        f'<button type="button" data-box="{region_box(abbrs)}">{name}</button>' for _, name, abbrs in REGIONS)
    return f"""<section class="usmap">
<div class="map-bar">
  <div class="legend"><span><i class="lg al"></i>美聯</span><span><i class="lg nl"></i>國聯</span></div>
  <div class="zoom-btns" role="group" aria-label="地圖範圍">{buttons}</div>
</div>
<div class="map-wrap">
  <svg id="usmap" viewBox="{vb}" data-full="{vb}" role="img" aria-label="MLB 30 隊主場地圖，藍色圓形為美聯、橘色菱形為國聯">
    <g class="states">{states}</g>
    <g class="cities">{"".join(marks)}</g>
  </svg>
  <div class="map-card" hidden><button type="button" class="mc-close" aria-label="關閉">×</button><div class="mc-body"></div></div>
</div>
<p class="map-note">點州或上方按鈕放大，點球隊標記看戰績。多倫多藍鳥位於加拿大。</p>
<div class="map-cards" hidden>{"".join(cards)}</div>
<script src="{root}assets/team_map.js" defer></script>
</section>"""
