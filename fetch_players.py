"""球員資料層：MLB StatsAPI → output/players/{mlb_id}.json，並更新 output/index.json。

改寫自 MLB_Auto_Vlog/player_feature_data.py 的 fetch_player_feature：
- 欄位名稱和舊版球員 JSON 相同，影片程式可以直接讀
- 另外加上 league、siteId、nicknames、isTaiwanese、videos 等網站用欄位
- 不再依賴影片專案的任何檔案

用法：
    python fetch_players.py               # 抓譯名表 names/players_zh.csv 裡的所有球員
    python fetch_players.py -p 660271     # 只抓指定球員（ID、中文名或英文名都可以，可多個）
    python fetch_players.py --index-only  # 不抓資料，只用現有 JSON 重建 index.json
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import datetime
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import lookup as L

API = "https://statsapi.mlb.com/api/v1"
PLAYERS_DIR = L.OUTPUT_DIR / "players"
INDEX_PATH = L.OUTPUT_DIR / "index.json"
REQUEST_GAP = 0.3  # 每次請求間隔（秒），避免打太快
TIMEOUT = 15       # 單次請求最多等幾秒
RETRIES = 3        # 逾時或連線失敗時重試幾次
# 誠實標明是哪個工具在抓資料（不偽裝成瀏覽器）；所有抓取程式都經過 get_json，只要改這裡
USER_AGENT = "tw-mlb-site/1.0 (non-commercial fan site; daily stats update; Python urllib)"

HITTING_FIELDS = {"gamesPlayed": "g", "avg": "avg", "homeRuns": "homeRuns", "rbi": "rbi", "stolenBases": "stolenBases",
                  "hits": "hits", "runs": "runs", "obp": "obp", "slg": "slg", "ops": "ops", "baseOnBalls": "bb",
                  # 以下只給影片製作站用
                  "plateAppearances": "pa", "atBats": "ab", "doubles": "doubles", "triples": "triples",
                  "totalBases": "tb", "strikeOuts": "so", "babip": "babip"}
PITCHING_FIELDS = {"gamesPlayed": "g", "gamesStarted": "gs", "wins": "wins", "losses": "losses", "saves": "saves", "era": "era",
                   "inningsPitched": "ip", "strikeOuts": "strikeOuts", "whip": "whip", "strikeoutsPer9Inn": "k9",
                   # 以下只給影片製作站用
                   "holds": "holds", "baseOnBalls": "bb", "walksPer9Inn": "bb9", "homeRunsPer9": "hr9",
                   "strikeoutWalkRatio": "kbb", "avg": "oba"}


class FetchError(Exception):
    pass


def get_json(url: str) -> dict[str, Any]:
    """讀 StatsAPI；逾時或連線中斷會自動重試，全部失敗才丟出錯誤。"""
    last_error: Exception | None = None
    for attempt in range(1, RETRIES + 1):
        time.sleep(REQUEST_GAP if attempt == 1 else 2 * attempt)
        try:
            with urlopen(Request(url, headers={"User-Agent": USER_AGENT}), timeout=TIMEOUT) as response:
                return json.load(response)
        except (OSError, ValueError) as exc:  # TimeoutError、連線錯誤、JSON 不完整都算
            last_error = exc
            if attempt < RETRIES:
                print(f"    …第 {attempt} 次沒回應（{type(exc).__name__}），重試中")
    raise OSError(f"重試 {RETRIES} 次仍失敗：{last_error}")


def _num(value: Any) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def height_cm(text: str) -> int | None:
    try:
        feet, inches = text.replace('"', "").split("'")
        return round((int(feet) * 12 + int(inches.strip() or 0)) * 2.54)
    except (ValueError, AttributeError):
        return None


# ---------- 找球員 ----------

def resolve_id(name_or_id: str) -> int:
    """ID、中文名、簡稱或英文名 → mlb_id。先查譯名表，查不到再問 StatsAPI。"""
    pid = L.find_player_id(name_or_id)
    if pid:
        return pid
    people = get_json(f"{API}/people/search?{urlencode({'names': name_or_id, 'sportIds': 1})}").get("people", [])
    if not people:
        raise FetchError(f"StatsAPI 找不到球員：{name_or_id}")
    if len(people) > 1:
        names = "、".join(f"{p['fullName']}({p['id']})" for p in people[:5])
        print(f"  ⚠ 「{name_or_id}」有多位同名球員，先用第一位：{names}；建議改用 ID")
    return int(people[0]["id"])


# ---------- 數據整理 ----------

def _season_rows(splits: list[dict[str, Any]], fields: dict[str, str]) -> list[dict[str, Any]]:
    """逐年成績：同一季待過多隊時 StatsAPI 會給各隊各一列加一列總計（沒有 team），取總計並把隊名串起來。"""
    by_season: dict[str, dict[str, Any]] = {}
    for split in splits:
        season = split.get("season")
        if not season:
            continue
        team = split.get("team", {})
        entry = by_season.setdefault(season, {"season": int(season), "teams": [], "total": None, "last": None})
        if team.get("name"):
            entry["teams"].append(team)
            entry["last"] = split["stat"]
        else:
            entry["total"] = split["stat"]
    rows = []
    for season in sorted(by_season):
        entry = by_season[season]
        stat = entry["total"] or entry["last"] or {}
        names = list(dict.fromkeys(t["name"] for t in entry["teams"]))
        ids = list(dict.fromkeys(t.get("id") for t in entry["teams"] if t.get("id")))
        row = {
            "season": entry["season"],
            "team": " / ".join(names),
            "teamZh": "／".join(dict.fromkeys(L.team_zh(t.get("id") or t["name"]) for t in entry["teams"])),
            "teamIds": ids,
        }
        row.update({short: stat.get(key) for key, short in fields.items()})
        rows.append(row)
    return rows


def _career_row(splits: list[dict[str, Any]], fields: dict[str, str]) -> dict[str, Any]:
    if not splits:
        return {}
    return {short: splits[0]["stat"].get(key) for key, short in fields.items()}


def _stats(player_id: int, game_type: str) -> dict[str, Any]:
    data = get_json(f"{API}/people/{player_id}/stats?stats=yearByYear,career&group=hitting,pitching&gameType={game_type}")
    result: dict[str, Any] = {"hitting": [], "pitching": [], "careerHitting": {}, "careerPitching": {}}
    for block in data.get("stats", []):
        group = block["group"]["displayName"]
        fields = HITTING_FIELDS if group == "hitting" else PITCHING_FIELDS
        if block["type"]["displayName"] == "yearByYear":
            result[group] = _season_rows(block.get("splits", []), fields)
        else:
            result["careerHitting" if group == "hitting" else "careerPitching"] = _career_row(block.get("splits", []), fields)
    return result


def _awards(person: dict[str, Any]) -> list[dict[str, Any]]:
    grouped: dict[str, set[int]] = {}
    for award in person.get("awards", []):
        zh = L.MAJOR_AWARDS.get(award.get("id", ""))
        if zh and str(award.get("season", "")).isdigit():
            grouped.setdefault(award["id"], set()).add(int(award["season"]))
    return [{"key": key, "zh": L.MAJOR_AWARDS[key], "seasons": sorted(seasons)} for key, seasons in grouped.items()]


def _moves(person: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """異動紀錄 →（加盟／交易, 傷兵名單）。"""
    moves, injuries = [], []
    for item in person.get("transactions", []):
        kind, text, date = item.get("typeDesc", ""), item.get("description", ""), (item.get("date") or "")[:10]
        if kind in ("Signed as Free Agent", "Trade", "Traded", "Drafted", "Claimed Off Waivers") and "minor league" not in text:
            team = item.get("toTeam", {})
            moves.append({"date": date, "type": kind, "team": team.get("name", ""), "teamId": team.get("id"),
                          "teamZh": L.team_zh(team.get("id") or team.get("name", "")), "text": text})
        elif kind == "Status Change" and "injured list" in text and "placed" in text:
            reason = text.split(". ", 1)[1].rstrip(".") if ". " in text else ""
            injuries.append({"date": date, "reason": reason, "text": text})
    return moves, injuries


def _best(rows: list[dict[str, Any]], key: str, lowest: bool = False, min_key: str | None = None, min_value: float = 0) -> dict[str, Any] | None:
    usable = [r for r in rows if _num(r.get(key)) is not None and (not min_key or (_num(r.get(min_key)) or 0) >= min_value)]
    if not usable:
        return None
    return (min if lowest else max)(usable, key=lambda r: _num(r[key]))


def build_timeline(p: dict[str, Any]) -> list[dict[str, Any]]:
    """自動時間軸：初登場、每年的主要獎項、加盟新球隊。"""
    events: dict[int, list[str]] = {}

    def add(year: int, text: str) -> None:
        if text and text not in events.setdefault(year, []):
            events[year].append(text)

    if p.get("debut"):
        first = p["hitting"][0] if p["hitting"] else (p["pitching"][0] if p["pitching"] else {})
        add(int(p["debut"][:4]), f"{first.get('teamZh', '')}大聯盟初登場".strip())
    seasons = {r["season"]: r.get("teamZh", "") for r in p["hitting"] + p["pitching"]}
    for move in p["moves"]:
        if move["teamZh"] and move["date"][:4].isdigit():
            year = int(move["date"][:4]) + (1 if move["date"][5:7] >= "11" else 0)
            if seasons.get(year - 1, "").endswith(move["teamZh"]):
                continue  # 跟原球隊續約，不算「加盟」
            add(year, f"加盟{move['teamZh']}")
    for award in p["awards"]:
        if award["key"] in L.TIMELINE_AWARDS:
            for season in award["seasons"]:
                add(season, award["zh"])
    return [{"year": year, "text": "、".join(texts)} for year, texts in sorted(events.items())]


# ---------- 主流程 ----------

def fetch_player(player_id: int) -> dict[str, Any]:
    try:
        print("    基本資料…", end="", flush=True)
        person = get_json(f"{API}/people/{player_id}?hydrate=currentTeam,awards,transactions")["people"][0]
        print(" 例行賽…", end="", flush=True)
        regular = _stats(player_id, "R")
    except (OSError, ValueError, KeyError, IndexError) as exc:
        print()
        raise FetchError(f"StatsAPI 讀取失敗（{player_id}）：{exc}") from exc
    try:
        print(" 季後賽…", flush=True)
        post = _stats(player_id, "P")
    except (OSError, ValueError, KeyError) as exc:
        print(f"    ⚠ 季後賽數據抓不到，先略過：{exc}")
        post = {"hitting": [], "pitching": [], "careerHitting": {}, "careerPitching": {}}

    position = person.get("primaryPosition", {}).get("abbreviation", "")
    team = person.get("currentTeam", {})
    affiliate: dict[str, Any] | None = None
    if team.get("id") and team["id"] not in L.teams() and team.get("parentOrgId") in L.teams():
        # 小聯盟球員：currentTeam 是小聯盟球隊，改用大聯盟母隊，小聯盟球隊另存
        affiliate = {"id": team["id"], "name": team.get("name", "")}
        parent = L.teams()[team["parentOrgId"]]
        team = {"id": team["parentOrgId"], "name": parent["英文全名"]}
    moves, injuries = _moves(person)
    p: dict[str, Any] = {
        # 網站用欄位
        "league": L.LEAGUE,
        "siteId": f"mlb-{player_id}",
        "nicknames": L.player_nicknames(player_id),
        "isTaiwanese": L.is_taiwanese(player_id),
        "hasZhName": player_id in L.players_zh() and bool(L.players_zh()[player_id]["中文名"]),
        "videos": L.player_videos(player_id),
        "active": person.get("active"),
        "positionZh": L.POSITION_ZH.get(position, position),
        "teamId": team.get("id"),
        "affiliate": affiliate,  # 小聯盟球員所屬的小聯盟球隊；大聯盟球員為 None
        # 以下與舊版 player_feature JSON 相同
        "id": player_id,
        "en": person.get("fullName", ""),
        "zh": L.player_zh(player_id, person.get("fullName", "")),
        "team": team.get("name", ""),
        "teamZh": L.team_zh(team.get("id") or team.get("name")) if team else "",
        "logo": L.team_logo(team.get("id")) if team else None,
        "position": position,
        "number": person.get("primaryNumber", ""),
        "age": person.get("currentAge"),
        "birthDate": person.get("birthDate", ""),
        "birthCity": person.get("birthCity", ""),
        "birthCountry": person.get("birthCountry", ""),
        "birthCountryZh": L.COUNTRY_ZH.get(person.get("birthCountry", ""), person.get("birthCountry", "")),
        "heightCm": height_cm(person.get("height", "")),
        "weightKg": round(person["weight"] * 0.4536) if person.get("weight") else None,
        "bats": person.get("batSide", {}).get("code", ""),
        "throws": person.get("pitchHand", {}).get("code", ""),
        "debut": person.get("mlbDebutDate", ""),
        "isPitcher": position in L.PITCHER_POSITIONS,
        "isTwoWay": position == "TWP",
        "hitting": regular["hitting"],
        "pitching": regular["pitching"],
        "careerHitting": regular["careerHitting"],
        "careerPitching": regular["careerPitching"],
        "postHitting": post["hitting"],
        "postPitching": post["pitching"],
        "postCareerHitting": post["careerHitting"],
        "postCareerPitching": post["careerPitching"],
        "awards": _awards(person),
        "moves": moves,
        "injuries": injuries,
        "fetchedAt": datetime.now().strftime("%Y-%m-%d %H:%M"),
    }
    p["peaks"] = {
        "homeRuns": _best(p["hitting"], "homeRuns"),
        "ops": _best(p["hitting"], "ops", min_key="g", min_value=80),
        "stolenBases": _best(p["hitting"], "stolenBases"),
        "era": _best(p["pitching"], "era", lowest=True, min_key="ip", min_value=40),
        "strikeOuts": _best(p["pitching"], "strikeOuts"),
        "wins": _best(p["pitching"], "wins"),
    }
    p["timeline"] = build_timeline(p)
    return p


def save_player(p: dict[str, Any]) -> None:
    PLAYERS_DIR.mkdir(parents=True, exist_ok=True)
    (PLAYERS_DIR / f"{p['id']}.json").write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8")


def build_index() -> int:
    """把 output/players/*.json 摘要成 index.json（網站搜尋、列表用）。"""
    entries = []
    for path in sorted(PLAYERS_DIR.glob("*.json")):
        p = json.loads(path.read_text(encoding="utf-8"))
        entries.append({k: p.get(k) for k in (
            "siteId", "league", "id", "zh", "en", "nicknames", "team", "teamZh", "teamId",
            "position", "positionZh", "number", "isTaiwanese", "hasZhName", "videos", "fetchedAt")})
    entries.sort(key=lambda e: (not e["isTaiwanese"], not e["hasZhName"], e["en"]))
    L.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    INDEX_PATH.write_text(json.dumps({"updatedAt": datetime.now().strftime("%Y-%m-%d %H:%M"), "players": entries},
                                     ensure_ascii=False, indent=1), encoding="utf-8")
    return len(entries)


def main() -> None:
    parser = argparse.ArgumentParser(description="抓 MLB 球員資料到 shared_data/output/players/")
    parser.add_argument("-p", "--player", nargs="+", help="只抓指定球員：ID、中文名或英文名")
    parser.add_argument("--index-only", action="store_true", help="只重建 index.json")
    parser.add_argument("--skip-today", action="store_true", help="今天已經抓過的球員跳過（中斷後接著跑用）")
    parser.add_argument("--fail-ratio", type=float, default=None,
                        help="失敗比例超過這個值就以錯誤結束（自動流程用，例如 0.1 = 10%%）")
    args = parser.parse_args()
    failed: list[int] = []
    targets: list[int] = []

    if not args.index_only:
        targets = [resolve_id(x) for x in args.player] if args.player else list(L.players_zh())
        if args.skip_today:
            today = datetime.now().strftime("%Y-%m-%d")

            def done_today(pid: int) -> bool:
                path = PLAYERS_DIR / f"{pid}.json"
                return path.exists() and json.loads(path.read_text(encoding="utf-8")).get("fetchedAt", "").startswith(today)

            skipped = [pid for pid in targets if done_today(pid)]
            targets = [pid for pid in targets if pid not in skipped]
            print(f"今天已抓過 {len(skipped)} 位，跳過")
        print(f"準備抓取 {len(targets)} 位球員…（中途可按 Ctrl+C 停止，已完成的會保留）")
        try:
            for n, pid in enumerate(targets, 1):
                name = L.player_zh(pid, str(pid))
                print(f"[{n}/{len(targets)}] {name}")
                try:
                    p = fetch_player(pid)
                    save_player(p)
                    tag = "【台將】" if p["isTaiwanese"] else ""
                    print(f"    ✓ {tag}{p['zh']}（{p['en']}）{p['teamZh']}")
                except FetchError as exc:
                    failed.append(pid)
                    print(f"    ✗ {exc}")
        except KeyboardInterrupt:
            print("\n已中斷。下次用 python fetch_players.py --skip-today 可以接著跑。")
        if failed:
            print(f"\n失敗 {len(failed)} 位：{failed}")
    count = build_index()
    print(f"\nindex.json 已更新，共 {count} 位球員 → {INDEX_PATH}")
    if args.fail_ratio is not None and targets and len(failed) / len(targets) > args.fail_ratio:
        raise SystemExit(f"✗ 失敗 {len(failed)}/{len(targets)} 位，超過 {args.fail_ratio:.0%}，中止（自動流程不會發布）")


if __name__ == "__main__":
    main()
