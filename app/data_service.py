import json
from functools import lru_cache
from pathlib import Path

from .config import settings


CATEGORY_FILES = {
    "관광지": "서울_관광지.json",
    "레포츠": "서울_레포츠.json",
    "문화시설": "서울_문화시설.json",
    "쇼핑": "서울_쇼핑.json",
    "숙박": "서울_숙박.json",
    "여행코스": "서울_여행코스.json",
    "축제": "서울_축제공연행사.json",
}


def _read_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8-sig") as file:
        return json.load(file)


@lru_cache(maxsize=1)
def all_locations() -> list[dict]:
    locations: list[dict] = []
    for category, filename in CATEGORY_FILES.items():
        path = settings.data_path / filename
        if not path.exists():
            continue
        payload = _read_json(path)
        for item in payload.get("items", []):
            if not item.get("title"):
                continue
            normalized = dict(item)
            normalized["category"] = category
            normalized["contentid"] = str(item.get("contentid", ""))
            locations.append(normalized)
    return locations


def summary() -> dict:
    counts = {category: 0 for category in CATEGORY_FILES}
    for location in all_locations():
        counts[location["category"]] += 1
    return {"total": sum(counts.values()), "categories": counts}


def search_locations(category: str = "전체", query: str = "") -> list[dict]:
    query = query.strip().lower()
    result = all_locations()
    if category and category != "전체":
        result = [item for item in result if item["category"] == category]
    if query:
        result = [
            item for item in result
            if query in item.get("title", "").lower() or query in item.get("addr1", "").lower()
        ]
    return result

