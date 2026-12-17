"""個人成績排行榜：MLB StatsAPI 官方排行 → output/leaders.json。

範圍：大聯盟、美聯、國聯；項目：打擊 6 項、投球 6 項，各取前 10 名（並列會一起列出）。
率值項目（打擊率、OPS、防禦率、WHIP）由 StatsAPI 只列規定打席／規定局數以上的球員。
每次執行只需 6 次請求。

用法：
    python fetch_leaders.py               # 賽季自動判斷（3 月前用去年）
    python fetch_leaders.py --season 2026
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from typing import Any

import lookup as L
from fetch_players import API, get_json
from fetch_teams import default_season

LEADERS_PATH = L.OUTPUT_DIR / "leaders.json"
LIMIT = 10
SCOPES = [("mlb", "大聯盟", None), ("al", "美聯", 103), ("nl", "國聯", 104)]
CATEGORIES = {  # StatsAPI leaderCategory → 中文（順序即網頁上的順序）
    "hitting": {"homeRuns": "全壘打", "battingAverage": "打擊率", "runsBattedIn": "打點",
                "onBasePlusSlugging": "OPS", "hits": "安打", "stolenBases": "盜壘"},
    "pitching": {"earnedRunAverage": "防禦率", "strikeouts": "三振", "wins": "勝投",
                 "saves": "救援", "walksAndHitsPerInningPitched": "WHIP", "inningsPitched": "局數"},
}


def fetch_scope(season: int, group: str, league_id: int | None) -> dict[str, list[dict[str, Any]]]:
    cats = ",".join(CATEGORIES[group])
    url = f"{API}/stats/leaders?leaderCategories={cats}&statGroup={group}&season={season}&sportId=1&limit={LIMIT}"
    if league_id:
        url += f"&leagueId={league_id}"
    boards: dict[str, list[dict[str, Any]]] = {}
    for block in get_json(url).get("leagueLeaders", []):
        key = block.get("leaderCategory")
        if key not in CATEGORIES[group]:
            continue
        rows = []
        for item in block.get("leaders", []):
            person, team = item.get("person", {}), item.get("team", {})
            pid = person.get("id")
            rows.append({
                "rank": item.get("rank"), "value": item.get("value"),
                "id": pid, "en": person.get("fullName", ""), "zh": L.player_zh(pid, person.get("fullName", "")),
                "hasZhName": bool(pid in L.players_zh() and L.players_zh()[pid]["中文名"]),
                "isTaiwanese": L.is_taiwanese(pid),
                "teamId": team.get("id"), "teamZh": L.team_zh(team.get("id")) if team.get("id") else "",
            })
        boards[key] = rows
    return boards


def main() -> None:
    parser = argparse.ArgumentParser(description="抓 MLB 個人成績排行榜到 output/leaders.json")
    parser.add_argument("--season", type=int, default=default_season())
    args = parser.parse_args()

    result: dict[str, Any] = {"league": L.LEAGUE, "season": args.season,
                              "updatedAt": datetime.now().strftime("%Y-%m-%d %H:%M"), "scopes": {}}
    for key, name, league_id in SCOPES:
        result["scopes"][key] = {"name": name}
        for group in CATEGORIES:
            boards = fetch_scope(args.season, group, league_id)
            result["scopes"][key][group] = boards
            print(f"{name} {'打擊' if group == 'hitting' else '投球'}：{len(boards)} 項 ✓")
    L.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    LEADERS_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"完成 → {LEADERS_PATH}")


if __name__ == "__main__":
    main()
