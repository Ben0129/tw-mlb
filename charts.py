"""網站圖表：用 output/ 的 JSON 直接畫成 SVG（不需要額外套件，手機縮放也清楚）。

    trend_charts(rows, role, color)   逐年趨勢小圖（打者：OPS、全壘打、打擊率；投手：防禦率、三振、WHIP）
    radar_chart(row, role, color)     六角能力雷達圖（指標與滿分標準沿用 mlb_chart_maker.py）
    wins_chart(teams, root)           兩聯盟勝場長條圖（球隊總覽用）

滑鼠移到點或長條上會顯示數字（SVG <title>）；完整數字在頁面下方的逐年成績表。
"""
from __future__ import annotations

import math
from html import escape
from typing import Any

INK, INK2, MUTED, LINE = "#142033", "#4a5568", "#8a94a6", "#e3e7ee"
FALLBACK = "#1d4f91"  # 隊色太淺（例如海盜金）時改用的線條顏色


def _e(value: Any) -> str:
    return escape("" if value is None else str(value))


def _num(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _luminance(hex_color: str) -> float:
    rgb = [int(hex_color.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def mark_color(team_color: str | None) -> str:
    """隊色在白底上對比不到 3:1 就換成深藍，避免線條看不清楚。"""
    try:
        return team_color if team_color and 1.05 / (_luminance(team_color) + 0.05) >= 3 else FALLBACK
    except (ValueError, IndexError):
        return FALLBACK


def ip_to_float(ip: Any) -> float:
    """局數 85.2 代表 85 又 2/3 局。"""
    text = str(ip or "0")
    whole, _, outs = text.partition(".")
    try:
        return int(whole or 0) + int(outs or 0) / 3
    except ValueError:
        return 0.0


def fmt_rate(v: float) -> str:   # .304、1.066
    s = f"{v:.3f}"
    return s[1:] if s.startswith("0") else s


def fmt_int(v: float) -> str:
    return str(int(round(v)))


def fmt_2(v: float) -> str:
    return f"{v:.2f}"


# ---------- 逐年趨勢 ----------

TREND_METRICS = {
    "hitting": [("ops", "OPS", fmt_rate, False), ("homeRuns", "全壘打", fmt_int, False), ("avg", "打擊率", fmt_rate, False)],
    "pitching": [("era", "防禦率", fmt_2, True), ("strikeOuts", "三振", fmt_int, False), ("whip", "WHIP", fmt_2, True)],
}


def _trend_svg(points: list[tuple[int, float]], label: str, fmt, lower_better: bool, color: str) -> str:
    w, h, left, right, top, bottom = 320, 150, 40, 16, 22, 26
    pw, ph = w - left - right, h - top - bottom
    years = [y for y, _ in points]
    vals = [v for _, v in points]
    lo, hi = min(vals), max(vals)
    if hi == lo:
        lo, hi = lo - 1, hi + 1
    pad = (hi - lo) * 0.12
    lo, hi = (max(lo - pad, 0) if lo >= 0 else lo - pad), hi + pad
    y0, y1 = min(years), max(years)

    def x(year: int) -> float:
        return left + (pw * (year - y0) / (y1 - y0) if y1 > y0 else pw / 2)

    def y(v: float) -> float:
        return top + ph * (1 - (v - lo) / (hi - lo))

    grid = "".join(
        f'<line x1="{left}" x2="{w - right}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="{LINE}"/>'
        f'<text x="{left - 6}" y="{y(v) + 4:.1f}" text-anchor="end" class="ax">{_e(fmt(v))}</text>'
        for v in (lo + (hi - lo) * k / 2 for k in range(3)))
    path = " ".join(f"{'M' if i == 0 else 'L'}{x(yr):.1f},{y(v):.1f}" for i, (yr, v) in enumerate(points))
    best = (min if lower_better else max)(points, key=lambda p: p[1])
    last = points[-1]
    dots = "".join(
        f'<circle cx="{x(yr):.1f}" cy="{y(v):.1f}" r="4" fill="{color}" stroke="#fff" stroke-width="2">'
        f'<title>{yr}：{_e(fmt(v))}</title></circle>' for yr, v in points)
    # 選擇性標籤：只標最佳球季與最近一季
    tags = []
    for yr, v in dict.fromkeys([best, last]):
        anchor = "end" if x(yr) > w - 50 else ("start" if x(yr) < left + 20 else "middle")
        tags.append(f'<text x="{x(yr):.1f}" y="{y(v) - 9:.1f}" text-anchor="{anchor}" class="val">{_e(fmt(v))}</text>')
    xaxis = (f'<text x="{x(y0):.1f}" y="{h - 6}" text-anchor="start" class="ax">{y0}</text>'
             + (f'<text x="{x(y1):.1f}" y="{h - 6}" text-anchor="end" class="ax">{y1}</text>' if y1 > y0 else ""))
    best_note = "最低" if lower_better else "最高"
    return (f'<figure class="chart"><figcaption>{_e(label)}<span>標示{best_note}與最近一季</span></figcaption>'
            f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="{_e(label)}逐年趨勢，{y0} 到 {y1} 年">'
            f'{grid}<path d="{path}" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round"/>'
            f'{dots}{"".join(tags)}{xaxis}</svg></figure>')


def trend_charts(rows: list[dict[str, Any]], role: str, color: str) -> str:
    """至少要有兩季才畫。"""
    out = []
    for key, label, fmt, lower_better in TREND_METRICS[role]:
        points = [(r["season"], v) for r in rows if (v := _num(r.get(key))) is not None]
        if len(points) >= 2:
            out.append(_trend_svg(points, label, fmt, lower_better, color))
    return "".join(out)


# ---------- 六角能力雷達圖 ----------

def radar_axes(row: dict[str, Any], role: str) -> list[tuple[str, float, str]]:
    """(標籤, 0–100 分數, 實際數字)。滿分標準與 mlb_chart_maker.py 相同。"""
    g = lambda k: _num(row.get(k)) or 0.0
    if role == "hitting":
        hr, h, rbi, bb, sb, avg = g("homeRuns"), g("hits"), g("rbi"), g("bb"), g("stolenBases"), g("avg")
        return [("長打", min(hr / 45 * 100, 100), fmt_int(hr)), ("安打", min(h / 180 * 100, 100), fmt_int(h)),
                ("打點", min(rbi / 120 * 100, 100), fmt_int(rbi)),
                ("選球", min(bb / 100 * 100, 100), fmt_int(bb) if row.get("bb") is not None else "—"),
                ("速度", min(sb / 40 * 100, 100), fmt_int(sb)), ("打擊率", min(avg / 0.330 * 100, 100), fmt_rate(avg))]
    ip = ip_to_float(row.get("ip"))
    w, so, era, whip = g("wins"), g("strikeOuts"), _num(row.get("era")), _num(row.get("whip"))
    k9 = _num(row.get("k9")) or (so * 9 / ip if ip else 0.0)
    era_score = max(min((6 - era) / 4.5 * 100, 100), 0) if era is not None and ip else 0
    whip_score = max(min((1.8 - whip) / 0.8 * 100, 100), 0) if whip is not None and ip else 0
    return [("勝投", min(w / 18 * 100, 100), fmt_int(w)), ("三振", min(so / 220 * 100, 100), fmt_int(so)),
            ("局數", min(ip / 200 * 100, 100), str(row.get("ip") or "0")),
            ("防禦率", era_score, fmt_2(era) if era is not None else "—"),
            ("WHIP", whip_score, fmt_2(whip) if whip is not None else "—"), ("K/9", min(k9 / 12 * 100, 100), f"{k9:.1f}")]


SCALE_NOTE = {
    "hitting": "滿分標準：45 轟、180 安、120 分打點、100 次保送、40 盜、打擊率 .330",
    "pitching": "滿分標準：18 勝、220 K、200 局、防禦率 1.50、WHIP 1.00、K/9 12",
}


def radar_chart(row: dict[str, Any], role: str, color: str) -> str:
    axes = radar_axes(row, role)
    size, cx, cy, r = 320, 160, 158, 92
    n = len(axes)

    def pt(i: int, radius: float) -> tuple[float, float]:
        a = -math.pi / 2 + 2 * math.pi * i / n
        return cx + radius * math.cos(a), cy + radius * math.sin(a)

    rings = "".join(
        f'<polygon points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in (pt(i, r * k / 4) for i in range(n)))}" '
        f'fill="none" stroke="{LINE}"/>' for k in range(1, 5))
    spokes = "".join(f'<line x1="{cx}" y1="{cy}" x2="{pt(i, r)[0]:.1f}" y2="{pt(i, r)[1]:.1f}" stroke="{LINE}"/>' for i in range(n))
    shape = " ".join(f"{x:.1f},{y:.1f}" for x, y in (pt(i, r * max(s, 2) / 100) for i, (_, s, _) in enumerate(axes)))
    dots, labels = [], []
    for i, (label, score, raw) in enumerate(axes):
        x, y = pt(i, r * max(score, 2) / 100)
        dots.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4" fill="{color}" stroke="#fff" stroke-width="2">'
                    f'<title>{_e(label)} {_e(raw)}（{score:.0f} 分）</title></circle>')
        lx, ly = pt(i, r + 26)
        anchor = "middle" if abs(lx - cx) < 8 else ("start" if lx > cx else "end")
        labels.append(f'<text x="{lx:.1f}" y="{ly - 2:.1f}" text-anchor="{anchor}" class="lab">{_e(label)}</text>'
                      f'<text x="{lx:.1f}" y="{ly + 14:.1f}" text-anchor="{anchor}" class="val">{_e(raw)}</text>')
    summary = "、".join(f"{label} {raw}" for label, _, raw in axes)
    return (f'<figure class="chart radar"><figcaption>{row["season"]} 球季能力雷達圖</figcaption>'
            f'<svg viewBox="0 0 {size} {size}" role="img" aria-label="{_e(summary)}">'
            f'{rings}{spokes}<polygon points="{shape}" fill="{color}" fill-opacity=".18" stroke="{color}" stroke-width="2" stroke-linejoin="round"/>'
            f'{"".join(dots)}{"".join(labels)}</svg>'
            f'<p class="note">{SCALE_NOTE[role]}</p></figure>')


# ---------- 球隊勝場 ----------

def wins_chart(teams: dict[int, dict[str, Any]], root: str) -> str:
    """美聯、國聯各一張橫條圖，依勝場排序；虛線為 81 勝（五成勝率）。"""
    panels = []
    for league in ("美聯", "國聯"):
        ts = sorted((t for t in teams.values() if t["subLeague"] == league and t.get("record", {}).get("wins") is not None),
                    key=lambda t: (-t["record"]["wins"], t["abbr"]))
        if not ts:
            continue
        label_w, bar_w, row_h, top = 92, 196, 24, 22
        w, h = label_w + bar_w + 56, top + row_h * len(ts) + 6
        xmax = max(110, math.ceil(max(t["record"]["wins"] for t in ts) / 10) * 10)
        sx = lambda v: label_w + bar_w * v / xmax
        rows = []
        for i, t in enumerate(ts):
            rec = t["record"]
            y = top + i * row_h
            bw = max(sx(rec["wins"]) - label_w, 4)
            x0, y0, bh = label_w, y + 4, row_h - 8   # 相鄰長條間留白；只有數值端是圓角
            d = (f"M{x0},{y0} h{bw - 4:.1f} a4,4 0 0 1 4,4 v{bh - 8} a4,4 0 0 1 -4,4 h{-(bw - 4):.1f} z")
            rows.append(
                f'<a href="{root}teams/{_e(t["abbr"])}.html"><g class="bar">'
                f'<title>{_e(t["zh"])} {rec["wins"]}-{rec["losses"]}（勝率 {_e(rec.get("pct"))}，{_e(t["division"])}第 {_e(rec.get("divisionRank"))} 名）</title>'
                f'<rect x="0" y="{y}" width="{w}" height="{row_h}" fill="transparent"/>'
                f'<rect x="4" y="{y + 7}" width="10" height="10" rx="3" fill="{_e(t["color"])}"/>'
                f'<text x="20" y="{y + 16}" class="lab">{_e(t["zh"])}</text>'
                f'<path d="{d}" fill="{FALLBACK}"/>'
                f'<text x="{sx(rec["wins"]) + 6:.1f}" y="{y + 16}" class="val">{rec["wins"]}-{rec["losses"]}</text></g></a>')
        ref = (f'<line x1="{sx(81):.1f}" x2="{sx(81):.1f}" y1="{top - 6}" y2="{h - 4}" stroke="{MUTED}" stroke-dasharray="3 3"/>'
               f'<text x="{sx(81):.1f}" y="{top - 9}" text-anchor="middle" class="ax">81 勝（五成）</text>')
        panels.append(f'<figure class="chart wins"><figcaption>{league}<span>依勝場排序</span></figcaption>'
                      f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="{league}各隊勝場">{ref}{"".join(rows)}</svg></figure>')
    return f'<div class="charts two">{"".join(panels)}</div>' if panels else ""
