"""共用中文對照：球隊、球員譯名、國家、獎項、守位。

網站與影片 pipeline 都從這裡取中文名，不再各自維護一份。
資料來源：
    names/teams_zh.csv    30 隊（以 StatsAPI team_id 為主鍵）
    names/players_zh.csv  球員譯名（以 StatsAPI mlb_id 為主鍵）
"""
from __future__ import annotations

import csv
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any

SHARED_DIR = Path(__file__).resolve().parent
NAMES_DIR = SHARED_DIR / "names"
TEAMS_CSV = NAMES_DIR / "teams_zh.csv"
PLAYERS_CSV = NAMES_DIR / "players_zh.csv"
OUTPUT_DIR = SHARED_DIR / "output"

LEAGUE = "MLB"


def fold(text: str) -> str:
    """去掉重音並轉小寫，讓 Díaz 與 Diaz 對得上。"""
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c)).casefold().strip()


def _read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return [{k: (v or "").strip() for k, v in row.items()} for row in csv.DictReader(handle)]


# ---------- 球隊 ----------

@lru_cache(maxsize=1)
def teams() -> dict[int, dict[str, str]]:
    """team_id → 該隊資料列。"""
    return {int(row["team_id"]): row for row in _read_csv(TEAMS_CSV) if row.get("team_id", "").isdigit()}


def find_team(key: Any) -> dict[str, str] | None:
    """用 team_id、縮寫、英文全名、英文隊名、中文名或別名找球隊。"""
    if key is None:
        return None
    text = str(key).strip()
    if text.isdigit():
        return teams().get(int(text))
    target = fold(text)
    for row in teams().values():
        if target in (fold(row["縮寫"]), fold(row["英文全名"]), fold(row["英文隊名"])) or text in (row["中文名"], row["別名"]):
            return row
    # 舊名或帶城市的名字（例如 Oakland Athletics）：用隊名結尾比對
    for row in teams().values():
        if target.endswith(fold(row["英文隊名"])):
            return row
    return None


def team_zh(key: Any) -> str:
    """Los Angeles Dodgers / 119 / LAD → 道奇（對不到就回傳原文）。"""
    row = find_team(key)
    return row["中文名"] if row else ("" if key is None else str(key))


def team_logo(key: Any) -> str | None:
    row = find_team(key)
    return row["logo檔名"] if row else None


# ---------- 球員譯名 ----------

@lru_cache(maxsize=1)
def players_zh() -> dict[int, dict[str, str]]:
    """mlb_id → 譯名資料列（中文名、簡稱、英文名、台將、影片ID、備註）。"""
    return {int(row["mlb_id"]): row for row in _read_csv(PLAYERS_CSV) if row.get("mlb_id", "").isdigit()}


def player_zh(player_id: int, fallback: str = "") -> str:
    """有譯名回傳中文名，沒有就回傳 fallback（通常是英文名）。"""
    row = players_zh().get(int(player_id))
    return row["中文名"] if row and row["中文名"] else fallback


def player_nicknames(player_id: int) -> list[str]:
    row = players_zh().get(int(player_id))
    if not row or not row["簡稱"]:
        return []
    return [n.strip() for n in row["簡稱"].replace("、", "|").split("|") if n.strip()]


def is_taiwanese(player_id: int) -> bool:
    row = players_zh().get(int(player_id))
    return bool(row and row["台將"].lower() in ("1", "y", "yes", "是", "v", "o"))


def player_videos(player_id: int) -> list[str]:
    row = players_zh().get(int(player_id))
    if not row or not row["影片ID"]:
        return []
    return [v.strip() for v in row["影片ID"].replace("、", "|").split("|") if v.strip()]


def legacy_name_table() -> dict[str, str]:
    """給舊影片程式用的 {中文名或簡稱: 英文名}，格式和舊 player_name_zh.csv 一樣。"""
    table: dict[str, str] = {}
    for pid, row in players_zh().items():
        for zh in [row["中文名"], *player_nicknames(pid)]:
            if zh:
                table[zh] = row["英文名"]
    return table


def find_player_id(name: str) -> int | None:
    """中文名、簡稱或英文名 → mlb_id（只查譯名表）。"""
    text = name.strip()
    if text.isdigit():
        return int(text)
    target = fold(text)
    for pid, row in players_zh().items():
        if text in (row["中文名"], *player_nicknames(pid)) or target == fold(row["英文名"]):
            return pid
    return None


# ---------- 其他對照 ----------

COUNTRY_ZH = {
    "Japan": "日本", "USA": "美國", "Dominican Republic": "多明尼加", "Venezuela": "委內瑞拉", "Cuba": "古巴",
    "Puerto Rico": "波多黎各", "Mexico": "墨西哥", "Canada": "加拿大", "South Korea": "韓國", "Republic of Korea": "韓國",
    "Korea": "韓國", "Taiwan": "台灣", "Chinese Taipei": "台灣", "Panama": "巴拿馬", "Colombia": "哥倫比亞",
    "Curacao": "古拉索", "Aruba": "阿魯巴", "Australia": "澳洲", "Nicaragua": "尼加拉瓜", "Bahamas": "巴哈馬",
    "Germany": "德國", "Netherlands": "荷蘭", "Brazil": "巴西", "Honduras": "宏都拉斯", "Peru": "秘魯",
    "Italy": "義大利", "United Kingdom": "英國", "Jamaica": "牙買加", "Lithuania": "立陶宛", "South Africa": "南非",
}

# StatsAPI award id → 中文（只列主要獎項）
MAJOR_AWARDS = {
    "ALMVP": "美聯MVP", "NLMVP": "國聯MVP",
    "ALCY": "美聯賽揚獎", "NLCY": "國聯賽揚獎",
    "ALROY": "美聯新人王", "NLROY": "國聯新人王",
    "WSCHAMP": "世界大賽冠軍", "WSMVP": "世界大賽MVP",
    "ALCSMVP": "美聯冠軍賽MVP", "NLCSMVP": "國聯冠軍賽MVP",
    "ALSS": "銀棒獎", "NLSS": "銀棒獎",
    "ALGG": "金手套獎", "NLGG": "金手套獎",
    "ALAS": "明星賽", "NLAS": "明星賽",
    "ALHAA": "漢克阿倫獎", "NLHAA": "漢克阿倫獎",
    "WBCMVP": "經典賽MVP",
}
TIMELINE_AWARDS = ("ALMVP", "NLMVP", "ALCY", "NLCY", "ALROY", "NLROY", "WSCHAMP", "WSMVP", "ALCSMVP", "NLCSMVP", "WBCMVP")

POSITION_ZH = {
    "P": "投手", "SP": "先發投手", "RP": "後援投手", "C": "捕手", "1B": "一壘手", "2B": "二壘手", "3B": "三壘手",
    "SS": "游擊手", "LF": "左外野手", "CF": "中外野手", "RF": "右外野手", "OF": "外野手", "IF": "內野手",
    "DH": "指定打擊", "TWP": "二刀流", "UT": "工具人",
}
PITCHER_POSITIONS = {"P", "SP", "RP"}

HAND_ZH = {"L": "左", "R": "右", "S": "左右開弓"}
