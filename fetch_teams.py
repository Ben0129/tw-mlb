"""球隊資料層：MLB StatsAPI → output/teams/{team_id}.json 與 output/teams.json。

每隊包含：基本資料（中文名、聯盟、分區、隊色）、該季戰績、40 人名單（附中文譯名）。

用法：
    python fetch_teams.py              # 抓 30 隊，賽季自動判斷（3 月前用去年）
    python fetch_teams.py --season 2026
    python fetch_teams.py --roster active   # 改抓 26 人現役名單（賽季中用）
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from typing import Any

import lookup as L
from fetch_players import API, PLAYERS_DIR, get_json

TEAMS_DIR = L.OUTPUT_DIR / "teams"


def default_season() -> int:
    now = datetime.now()
    return now.year if now.month >= 3 else now.year - 1


def fetch_standings(season: int) -> dict[int, dict[str, Any]]:
    data = get_json(f"{API}/standings?leagueId=103,104&season={season}&standingsTypes=regularSeason")
    records: dict[int, dict[str, Any]] = {}
    for block in data.get("records", []):
        for r in block.get("teamRecords", []):
            records[r["team"]["id"]] = {
                "wins": r.get("wins"), "losses": r.get("losses"), "pct": r.get("winningPercentage"),
                "gamesBack": r.get("gamesBack"), "divisionRank": r.get("divisionRank"),
                "leagueRank": r.get("leagueRank"), "runsScored": r.get("runsScored"),
                "runsAllowed": r.get("runsAllowed"), "runDiff": r.get("runDifferential"),
                "streak": r.get("streak", {}).get("streakCode", ""),
            }
    return records


def fetch_roster(team_id: int, season: int, roster_type: str) -> list[dict[str, Any]]:
    data = get_json(f"{API}/teams/{team_id}/roster?rosterType={roster_type}&season={season}")
    rows = []
    for item in data.get("roster", []):
        person, pos = item.get("person", {}), item.get("position", {}).get("abbreviation", "")
        pid = person.get("id")
        rows.append({
            "id": pid,
            "en": person.get("fullName", ""),
            "zh": L.player_zh(pid, person.get("fullName", "")),
            "hasZhName": pid in L.players_zh(),
            "isTaiwanese": L.is_taiwanese(pid),
            "position": pos,
            "positionZh": L.POSITION_ZH.get(pos, pos),
            "number": item.get("jerseyNumber", ""),
            "status": item.get("status", {}).get("description", ""),
            "hasPage": (PLAYERS_DIR / f"{pid}.json").exists(),
        })
    order = {"P": 0, "C": 1, "1B": 2, "2B": 3, "3B": 4, "SS": 5, "LF": 6, "CF": 7, "RF": 8, "DH": 9, "TWP": 10}
    rows.sort(key=lambda r: (order.get(r["position"], 11), r["en"]))
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="抓 MLB 30 隊資料到 shared_data/output/teams/")
    parser.add_argument("--season", type=int, default=default_season())
    parser.add_argument("--roster", default="40Man", choices=["40Man", "active", "fullRoster"])
    args = parser.parse_args()

    TEAMS_DIR.mkdir(parents=True, exist_ok=True)
    print(f"{args.season} 球季，名單類型 {args.roster}")
    try:
        standings = fetch_standings(args.season)
    except (OSError, ValueError) as exc:
        print(f"⚠ 戰績讀取失敗，先略過：{exc}")
        standings = {}

    summary = []
    for n, (tid, row) in enumerate(sorted(L.teams().items(), key=lambda kv: (kv[1]["聯盟"], kv[1]["分區"], kv[1]["縮寫"])), 1):
        try:
            roster = fetch_roster(tid, args.season, args.roster)
        except (OSError, ValueError) as exc:
            print(f"[{n}/30] ✗ {row['中文名']}：{exc}")
            roster = []
        team = {
            "league": L.LEAGUE, "siteId": f"mlb-team-{tid}", "id": tid,
            "abbr": row["縮寫"], "en": row["英文全名"], "nickname": row["英文隊名"], "zh": row["中文名"],
            "subLeague": row["聯盟"], "division": row["分區"], "color": row["主色"], "logo": row["logo檔名"],
            "season": args.season, "record": standings.get(tid, {}),
            "rosterType": args.roster, "roster": roster,
            "taiwanese": [r["id"] for r in roster if r["isTaiwanese"]],
            "fetchedAt": datetime.now().strftime("%Y-%m-%d %H:%M"),
        }
        (TEAMS_DIR / f"{tid}.json").write_text(json.dumps(team, ensure_ascii=False, indent=1), encoding="utf-8")
        rec = team["record"]
        summary.append({k: team[k] for k in ("siteId", "id", "abbr", "en", "zh", "subLeague", "division", "color", "logo")}
                       | {"wins": rec.get("wins"), "losses": rec.get("losses"), "divisionRank": rec.get("divisionRank")})
        print(f"[{n}/30] {row['聯盟']}{row['分區']} {row['中文名']} {rec.get('wins', '-')}-{rec.get('losses', '-')}，名單 {len(roster)} 人 ✓")

    (L.OUTPUT_DIR / "teams.json").write_text(
        json.dumps({"season": args.season, "updatedAt": datetime.now().strftime("%Y-%m-%d %H:%M"), "teams": summary},
                   ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n完成 → {TEAMS_DIR}")


if __name__ == "__main__":
    main()
