"""找出所有出生地是台灣的美職球員（大聯盟 + 小聯盟），產生候選名單，可一鍵併入譯名表。

用法：
    python find_taiwanese.py               # 掃描後輸出 names/taiwanese_candidates.csv，先給你看
    python find_taiwanese.py --merge       # 掃描後直接併入 names/players_zh.csv（會先備份）
    python find_taiwanese.py --season 2026

併入規則：
    - 已在譯名表的球員：把「台將」欄設為 1，其他欄位不動
    - 不在譯名表的球員：新增一列，台將=1，中文名留空（請自己補）
"""
from __future__ import annotations

import argparse
import csv
import shutil
from datetime import datetime

import lookup as L
from fetch_players import API, get_json

TAIWAN = {"taiwan", "chinese taipei", "republic of china", "roc"}
LEVELS = {1: "大聯盟", 11: "3A", 12: "2A", 13: "高階1A", 14: "1A", 16: "新人聯盟"}
CANDIDATES_CSV = L.NAMES_DIR / "taiwanese_candidates.csv"
PLAYER_FIELDS = ["mlb_id", "中文名", "簡稱", "英文名", "台將", "影片ID", "備註"]


def default_season() -> int:
    now = datetime.now()
    return now.year if now.month >= 3 else now.year - 1


def team_map(season: int) -> dict[int, dict[str, str]]:
    """team_id → {name, parent}；小聯盟球隊附上所屬大聯盟母隊。"""
    ids = ",".join(map(str, LEVELS))
    teams = get_json(f"{API}/teams?sportIds={ids}&season={season}").get("teams", [])
    return {t["id"]: {"name": t.get("name", ""), "parent": t.get("parentOrgName", "") or t.get("name", "")} for t in teams}


def scan(season: int) -> list[dict[str, str]]:
    teams = team_map(season)
    found: dict[int, dict[str, str]] = {}
    for sport_id, level in LEVELS.items():
        print(f"掃描 {level}…", end="", flush=True)
        try:
            people = get_json(f"{API}/sports/{sport_id}/players?season={season}").get("people", [])
        except OSError as exc:
            print(f" ✗ {exc}")
            continue
        hits = 0
        for p in people:
            if L.fold(p.get("birthCountry", "")) not in TAIWAN or p["id"] in found:
                continue
            hits += 1
            team = teams.get(p.get("currentTeam", {}).get("id"), {})
            found[p["id"]] = {
                "mlb_id": str(p["id"]),
                "英文名": p.get("fullName", ""),
                "層級": level,
                "球隊": team.get("name", ""),
                "母隊": L.team_zh(team.get("parent", "")) if team else "",
                "守位": L.POSITION_ZH.get(p.get("primaryPosition", {}).get("abbreviation", ""), ""),
                "出生地": p.get("birthCity", ""),
                "生日": p.get("birthDate", ""),
                "已在譯名表": "是" if p["id"] in L.players_zh() else "",
            }
        print(f" {len(people)} 人，台灣出生 {hits} 人")
    order = list(LEVELS.values())
    return sorted(found.values(), key=lambda r: (order.index(r["層級"]), r["英文名"]))


def write_candidates(rows: list[dict[str, str]]) -> None:
    with CANDIDATES_CSV.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["mlb_id", "英文名", "層級", "球隊", "母隊", "守位", "出生地", "生日", "已在譯名表"])
        writer.writeheader()
        writer.writerows(rows)
    print(f"\n候選名單 → {CANDIDATES_CSV}")


def merge(rows: list[dict[str, str]]) -> None:
    backup = L.PLAYERS_CSV.with_name(f"players_zh.csv.bak_{datetime.now():%Y%m%d_%H%M}")
    shutil.copy2(L.PLAYERS_CSV, backup)
    with L.PLAYERS_CSV.open(encoding="utf-8-sig", newline="") as handle:
        table = list(csv.DictReader(handle))
    by_id = {r["mlb_id"]: r for r in table}
    marked = added = 0
    for c in rows:
        if c["mlb_id"] in by_id:
            if by_id[c["mlb_id"]].get("台將") != "1":
                by_id[c["mlb_id"]]["台將"] = "1"
                marked += 1
        else:
            table.append({"mlb_id": c["mlb_id"], "中文名": "", "簡稱": "", "英文名": c["英文名"], "台將": "1", "影片ID": "",
                          "備註": f"{c['層級']} {c['母隊']}，中文名待補"})
            added += 1
    with L.PLAYERS_CSV.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=PLAYER_FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(table)
    print(f"已併入譯名表：新增 {added} 位、標記台將 {marked} 位（舊表備份：{backup.name}）")
    if added:
        print("→ 請打開 names/players_zh.csv，把「中文名待補」的球員填上中文名")


def main() -> None:
    parser = argparse.ArgumentParser(description="找出台灣出生的美職球員")
    parser.add_argument("--season", type=int, default=default_season())
    parser.add_argument("--merge", action="store_true", help="直接併入 players_zh.csv")
    args = parser.parse_args()

    print(f"{args.season} 球季")
    rows = scan(args.season)
    print(f"\n共找到 {len(rows)} 位台灣出生球員：")
    for r in rows:
        mark = "（已在表中）" if r["已在譯名表"] else ""
        print(f"  {r['層級']:<5} {r['英文名']:<24} {r['母隊'] or r['球隊']} {r['守位']}{mark}")
    write_candidates(rows)
    if args.merge:
        merge(rows)
    else:
        print("確認名單沒問題後，執行 python find_taiwanese.py --merge 併入譯名表")


if __name__ == "__main__":
    main()
