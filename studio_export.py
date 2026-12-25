"""把資訊站的資料轉成「MLB 影片製作站」的資料庫格式 → site/studio/players.json、stats.json。

由 build_site.py 呼叫。欄位定義見製作站的 docs/database.md：
    players：id, name_en, name_zh?, aliases?, team?, number?, position?
    stats  ：player_id, season, group, team?, 數據欄位…
             qualified = 1／0  是否達規定打席／規定局數（率值排行用）
             partial   = 1     這一季只有譯名表球員的資料，不能拿來排全聯盟名次
局數是實際數值（174⅔ 局 = 174.667），製作站的響尾蛇縮寫是 AZ。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import lookup as L

HIT = {  # StatsAPI 欄位 → 製作站欄位
    "gamesPlayed": "g", "plateAppearances": "pa", "atBats": "ab", "hits": "h", "doubles": "double", "triples": "triple",
    "homeRuns": "hr", "rbi": "rbi", "runs": "r", "stolenBases": "sb", "totalBases": "tb", "avg": "avg", "obp": "obp",
    "slg": "slg", "ops": "ops", "babip": "babip", "baseOnBalls": "bb", "strikeOuts": "so"}
PIT = {
    "gamesPlayed": "g", "gamesStarted": "gs", "wins": "w", "losses": "l", "saves": "sv", "holds": "hld",
    "inningsPitched": "ip", "era": "era", "whip": "whip", "strikeOuts": "k", "baseOnBalls": "pbb",
    "strikeoutsPer9Inn": "k9", "walksPer9Inn": "bb9", "homeRunsPer9": "hr9", "strikeoutWalkRatio": "kbb", "avg": "oba"}
# output/players/*.json 的欄位（fetch_players.py 的短名）→ 製作站欄位
OWN_HIT = {"g": "g", "pa": "pa", "ab": "ab", "hits": "h", "doubles": "double", "triples": "triple", "homeRuns": "hr",
           "rbi": "rbi", "runs": "r", "stolenBases": "sb", "tb": "tb", "avg": "avg", "obp": "obp", "slg": "slg",
           "ops": "ops", "babip": "babip", "bb": "bb", "so": "so"}
OWN_PIT = {"g": "g", "gs": "gs", "wins": "w", "losses": "l", "saves": "sv", "holds": "hld", "ip": "ip", "era": "era",
           "whip": "whip", "strikeOuts": "k", "bb": "pbb", "k9": "k9", "bb9": "bb9", "hr9": "hr9", "kbb": "kbb", "oba": "oba"}


def abbr(team_id: Any) -> str:
    row = L.teams().get(team_id)
    return "" if not row else {"ARI": "AZ"}.get(row["縮寫"], row["縮寫"])


def innings(value: Any) -> float | None:
    """174.2（174 又 2/3 局）→ 174.667"""
    try:
        whole, _, outs = str(value).partition(".")
        return round(int(whole) + int(outs or 0) / 3, 3)
    except ValueError:
        return None


def convert(source: dict[str, Any], fields: dict[str, str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, name in fields.items():
        value = source.get(key)
        if name == "ip":
            number = innings(value)
        else:
            try:  # 「-.--」「.---」代表算不出來，略過不填
                number = float(value)
            except (TypeError, ValueError):
                number = None
        if number is not None:
            out[name] = int(number) if number == int(number) else number
    return out


def build(players: dict[int, Any], league: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    people: dict[int, dict[str, Any]] = {}
    rows: dict[int, list[dict[str, Any]]] = {}
    volume: dict[int, float] = {}  # 出賽量，常出賽的球員排前面
    full = {s["season"] for s in league["seasons"]}

    for season in league["seasons"]:  # 由新到舊，球員資料以最新球季為準
        for pid, person in season["people"].items():
            people.setdefault(int(pid), person)
        for group, fields in (("hitting", HIT), ("pitching", PIT)):
            for r in season[group]:
                stat = convert(r["stat"], fields)
                if group == "hitting" and not stat.get("pa"):  # 沒上場打擊的投手
                    continue
                people.setdefault(r["id"], {"en": r["en"], "teamId": r["teamId"], "number": "", "position": ""})
                rows.setdefault(r["id"], []).append({
                    "player_id": str(r["id"]), "season": season["season"], "group": group, "team": abbr(r["teamId"]),
                    "qualified": int(r["qualified"]), **stat})
                volume[r["id"]] = volume.get(r["id"], 0) + stat.get("pa", 0) + stat.get("ip", 0) * 4

    for pid, p in players.items():  # 譯名表球員：基本資料較新，另補過去各季
        people[pid] = {"en": p["en"], "teamId": p.get("teamId"), "number": p.get("number", ""), "position": p.get("position", "")}
        for group, fields in (("hitting", OWN_HIT), ("pitching", OWN_PIT)):
            for r in p.get(group, []):
                if r["season"] in full:
                    continue
                stat = convert(r, fields)
                if group == "hitting" and not stat.get("pa", stat.get("g")):
                    continue
                team_ids = r.get("teamIds") or [None]
                rows.setdefault(pid, []).append({
                    "player_id": str(pid), "season": r["season"], "group": group, "team": abbr(team_ids[-1]), "partial": 1, **stat})

    order = [pid for pid in L.players_zh() if pid in people]
    known = set(order)
    order += sorted((pid for pid in people if pid not in known and pid in rows), key=lambda pid: (-volume.get(pid, 0), pid))

    out_players, out_stats = [], []
    for pid in order:
        person = people[pid]
        entry = {"id": str(pid), "name_en": person["en"], "team": abbr(person["teamId"]),
                 "number": person["number"], "position": L.POSITION_ZH.get(person["position"], person["position"])}
        zh, nick = L.player_zh(pid), L.player_nicknames(pid)
        if zh:
            entry["name_zh"] = zh
        if nick:
            entry["aliases"] = nick
        out_players.append({k: v for k, v in entry.items() if v not in ("", None)})
        main = "pitching" if person["position"] in L.PITCHER_POSITIONS else "hitting"  # 本業排前面，製作站預設顯示第一種
        out_stats += sorted(rows.get(pid, []), key=lambda r: (r["group"] != main, r["season"]))
    return out_players, out_stats


def export(players: dict[int, Any], site_dir: Path) -> str | None:
    """寫出兩個檔案；沒有 league.json（還沒跑 fetch_league.py）就略過。"""
    path = L.OUTPUT_DIR / "league.json"
    if not path.exists():
        return None
    out_players, out_stats = build(players, json.loads(path.read_text(encoding="utf-8")))
    folder = site_dir / "studio"
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in (("players", out_players), ("stats", out_stats)):
        (folder / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return f"影片製作站資料：{len(out_players)} 位球員、{len(out_stats)} 筆成績"
