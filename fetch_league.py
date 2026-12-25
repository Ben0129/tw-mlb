"""全聯盟球員成績：MLB StatsAPI → output/league.json（給 MLB 影片製作站用）。

抓最近兩個球季所有出賽球員的例行賽成績，並標記是否達規定打席／規定局數（官方判定）。
每個球季 5 次請求：打擊、投球、達標打者、達標投手、球員名單。轉隊球員由 StatsAPI 合計成一列。

用法：
    python fetch_league.py                # 賽季自動判斷（今年＋去年）
    python fetch_league.py --season 2026  # 指定最新球季
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from typing import Any

import lookup as L
from fetch_players import API, get_json
from fetch_teams import default_season

LEAGUE_PATH = L.OUTPUT_DIR / "league.json"
SEASONS = 2  # 抓最近幾季；季初時仍查得到去年完整成績
LIMIT = 5000


def fetch_stats(season: int, group: str, pool: str) -> list[dict[str, Any]]:
    url = (f"{API}/stats?stats=season&group={group}&season={season}&sportId=1"
           f"&gameType=R&playerPool={pool}&limit={LIMIT}")
    blocks = get_json(url).get("stats", [])
    if not blocks:
        return []
    splits = blocks[0].get("splits", [])
    total = blocks[0].get("totalSplits", len(splits))
    if len(splits) < total:  # 少抓會讓排行榜缺人，寧可中止
        raise SystemExit(f"✗ {season} {group} 只拿到 {len(splits)}/{total} 筆，資料不完整")
    return splits


def fetch_season(season: int) -> dict[str, Any] | None:
    result: dict[str, Any] = {"season": season, "people": {}}
    for group in ("hitting", "pitching"):
        splits = fetch_stats(season, group, "ALL")
        if not splits:  # 還沒開季
            return None
        qualified = {s["player"]["id"] for s in fetch_stats(season, group, "QUALIFIED")}
        result[group] = [{"id": s["player"]["id"], "en": s["player"].get("fullName", ""),
                          "teamId": s.get("team", {}).get("id"), "qualified": s["player"]["id"] in qualified,
                          "stat": s["stat"]} for s in splits]
        print(f"{season} {'打擊' if group == 'hitting' else '投球'}：{len(splits)} 人，達標 {len(qualified)} 人 ✓")
    for person in get_json(f"{API}/sports/1/players?season={season}").get("people", []):
        result["people"][person["id"]] = {
            "en": person.get("fullName", ""), "number": person.get("primaryNumber", ""),
            "teamId": person.get("currentTeam", {}).get("id"),
            "position": person.get("primaryPosition", {}).get("abbreviation", "")}
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="抓全聯盟球員成績到 output/league.json")
    parser.add_argument("--season", type=int, default=default_season())
    args = parser.parse_args()
    seasons = [s for s in (fetch_season(y) for y in range(args.season, args.season - SEASONS, -1)) if s]
    if not seasons:
        raise SystemExit("✗ 沒有抓到任何球季的成績")
    L.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    LEAGUE_PATH.write_text(json.dumps({"updatedAt": datetime.now().strftime("%Y-%m-%d %H:%M"), "seasons": seasons},
                                      ensure_ascii=False), encoding="utf-8")
    print(f"完成 → {LEAGUE_PATH}")


if __name__ == "__main__":
    main()
