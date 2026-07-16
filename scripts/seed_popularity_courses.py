"""Seed deterministic synthetic courses for place-popularity development data."""

from __future__ import annotations

import json
import math
import random
import shutil
import sys
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import settings  # noqa: E402
from app.data_service import all_locations  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.models import Course  # noqa: E402


SEED_PASSWORD = "__localhub_popularity_seed_v1__"
SEED_COUNT = 1_000
RANDOM_SEED = 20260716

THEME_KEYWORDS = {
    "자연": ("산", "공원", "숲", "한강", "계곡", "생태", "둘레길", "정원", "호수", "하천", "수목원"),
    "역사": ("궁", "성", "유적", "역사", "박물관", "기념관", "한옥", "사당", "묘", "독립", "전통"),
    "문화예술": ("미술관", "공연", "극장", "문화", "아트", "갤러리", "공예", "음악", "예술", "전시"),
    "쇼핑": ("시장", "쇼핑", "백화점", "상가", "거리", "몰", "패션", "상점"),
    "활동": ("체험", "스포츠", "레포츠", "클라이밍", "자전거", "수영", "스케이트", "캠핑"),
    "축제": ("축제", "페스티벌", "행사", "공연"),
    "휴식": ("호텔", "게스트", "숙소", "리조트", "한옥", "스테이"),
}

CATEGORY_THEME = {
    "관광지": "자연",
    "문화시설": "문화예술",
    "레포츠": "활동",
    "쇼핑": "쇼핑",
    "축제": "축제",
    "숙박": "휴식",
    "여행코스": "자연",
}

LANDMARK_TERMS = (
    "경복궁", "서울숲", "남산", "한강", "북촌", "롯데월드", "덕수궁", "창덕궁", "청계천",
    "광화문", "국립중앙박물관", "동대문", "명동", "북한산", "인사동", "서울대공원", "월드컵공원",
)

TITLE_TEMPLATES = {
    "자연": ("서울의 초록을 만나는 산책", "도심을 벗어난 자연 여행", "한 박자 쉬어가는 서울의 풍경"),
    "역사": ("시간을 따라 걷는 서울", "서울에서 만나는 한국의 역사", "궁과 옛이야기를 잇는 하루"),
    "문화예술": ("서울의 감성을 채우는 문화 산책", "전시와 예술을 만나는 하루", "취향을 발견하는 문화 여행"),
    "쇼핑": ("서울의 활기를 담은 쇼핑 여행", "시장과 거리를 누비는 하루", "서울의 트렌드를 만나는 코스"),
    "활동": ("몸과 마음이 가벼워지는 서울", "도심 속 활동적인 하루", "서울에서 즐기는 에너지 충전"),
    "축제": ("축제의 설렘을 잇는 서울 여행", "공연과 행사가 있는 특별한 하루", "서울의 오늘을 즐기는 코스"),
    "휴식": ("천천히 머무는 서울 여행", "편안한 쉼을 위한 서울 코스", "여유롭게 즐기는 도심 휴식"),
}

DESCRIPTION_TEMPLATES = {
    "자연": "도심 속 자연과 탁 트인 풍경을 좋아하는 분에게 어울리는 코스예요. 천천히 걸으며 서울의 초록을 즐겨보세요.",
    "역사": "한국의 역사와 서울의 옛이야기를 알고 싶은 분에게 추천해요. 시대의 흔적이 남은 장소들을 차례로 둘러볼 수 있어요.",
    "문화예술": "전시와 공연, 문화 공간에서 새로운 영감을 얻고 싶은 분에게 잘 맞는 코스예요. 서울의 다양한 예술적 분위기를 만나보세요.",
    "쇼핑": "시장과 쇼핑 명소에서 서울의 활기와 트렌드를 즐기고 싶은 분에게 추천해요. 서로 다른 거리의 매력을 비교해 보세요.",
    "활동": "구경하는 여행보다 직접 움직이고 체험하는 것을 좋아하는 분에게 어울려요. 서울에서 활동적인 하루를 보내기 좋은 코스예요.",
    "축제": "공연과 축제의 생생한 분위기를 즐기고 싶은 분에게 추천해요. 계절마다 달라지는 서울의 즐거움을 만날 수 있어요.",
    "휴식": "바쁜 일정에서 벗어나 편안하게 머물고 싶은 분에게 어울리는 코스예요. 여유로운 서울 여행을 계획해 보세요.",
}


def sqlite_path() -> Path:
    prefix = "sqlite:///"
    if not settings.database_url.startswith(prefix):
        raise RuntimeError("This seed script only supports a SQLite DATABASE_URL.")
    raw_path = Path(settings.database_url.removeprefix(prefix))
    return raw_path if raw_path.is_absolute() else (BACKEND_DIR / raw_path).resolve()


def backup_database(path: Path) -> Path | None:
    if not path.exists():
        return None
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup = path.with_name(f"{path.stem}.before-popularity-seed.{stamp}{path.suffix}")
    shutil.copy2(path, backup)
    return backup


def classify(place: dict) -> str:
    title = place.get("title", "")
    scores = {
        theme: sum(keyword in title for keyword in keywords)
        for theme, keywords in THEME_KEYWORDS.items()
    }
    best_theme, best_score = max(scores.items(), key=lambda item: item[1])
    return best_theme if best_score else CATEGORY_THEME.get(place.get("category"), "문화예술")


def place_weight(place: dict) -> float:
    title = place.get("title", "")
    landmark_boost = sum(term in title for term in LANDMARK_TERMS) * 12
    image_boost = 1.5 if place.get("firstimage") else 0
    return 1 + landmark_boost + image_boost


def weighted_sample(rng: random.Random, places: list[dict], count: int) -> list[dict]:
    available = places[:]
    selected: list[dict] = []
    for _ in range(min(count, len(available))):
        chosen = rng.choices(available, weights=[place_weight(place) for place in available], k=1)[0]
        selected.append(chosen)
        available.remove(chosen)
    return selected


def serialize_place(place: dict) -> dict:
    return {
        "contentid": str(place.get("contentid", "")),
        "title": place.get("title", ""),
        "category": place.get("category", "관광지"),
        "addr1": place.get("addr1", ""),
        "firstimage": place.get("firstimage", ""),
        "mapx": str(place.get("mapx", "")),
        "mapy": str(place.get("mapy", "")),
    }


def build_courses(count: int = SEED_COUNT) -> list[Course]:
    rng = random.Random(RANDOM_SEED)
    valid_places = [
        place for place in all_locations()
        if place.get("contentid") and place.get("title") and place.get("mapx") and place.get("mapy")
    ]
    buckets: dict[str, list[dict]] = {theme: [] for theme in THEME_KEYWORDS}
    for place in valid_places:
        buckets[classify(place)].append(place)
    usable_themes = [theme for theme, places in buckets.items() if len(places) >= 6]
    theme_weights = [24 if theme in {"자연", "역사", "문화예술"} else 10 for theme in usable_themes]

    courses: list[Course] = []
    signatures: set[tuple[str, ...]] = set()
    title_counts: Counter[str] = Counter()
    attempts = 0
    while len(courses) < count and attempts < count * 30:
        attempts += 1
        theme = rng.choices(usable_themes, weights=theme_weights, k=1)[0]
        place_count = rng.choices((2, 3, 4, 5, 6), weights=(12, 28, 30, 20, 10), k=1)[0]
        selected = weighted_sample(rng, buckets[theme], place_count)
        signature = tuple(sorted(str(place["contentid"]) for place in selected))
        if signature in signatures:
            continue
        signatures.add(signature)

        base_title = rng.choice(TITLE_TEMPLATES[theme])
        title_counts[base_title] += 1
        title = base_title if title_counts[base_title] == 1 else f"{base_title} #{title_counts[base_title]}"
        views = min(7_500, max(1, round(math.exp(rng.normalvariate(4.5, 1.15)))))
        start_date = date.today() + timedelta(days=rng.randint(1, 330))
        created_at = datetime.now() - timedelta(days=rng.randint(0, 540), seconds=rng.randint(0, 86_399))
        courses.append(Course(
            title=title,
            description=DESCRIPTION_TEMPLATES[theme],
            password=SEED_PASSWORD,
            start_date=start_date,
            duration=1 if place_count <= 4 else 2,
            places_json=json.dumps([serialize_place(place) for place in selected], ensure_ascii=False),
            ai_review=f"{place_count}개 장소가 {theme}이라는 공통 주제로 자연스럽게 이어지는 코스예요.",
            views=views,
            created_at=created_at,
        ))
    if len(courses) != count:
        raise RuntimeError(f"Could only build {len(courses)} unique courses out of {count} requested.")
    return courses


def main() -> None:
    database = sqlite_path()
    backup = backup_database(database)
    Base.metadata.create_all(bind=engine)
    courses = build_courses()
    view_values = [course.views for course in courses]
    total_views = sum(view_values)
    view_range = (min(view_values), max(view_values))
    with SessionLocal() as db:
        deleted = db.query(Course).filter(Course.password == SEED_PASSWORD).delete(synchronize_session=False)
        db.add_all(courses)
        db.commit()
    print(f"database={database}")
    print(f"backup={backup or 'not-created (database did not exist)'}")
    print(f"replaced_seed_courses={deleted}")
    print(f"inserted_courses={len(courses)}")
    print(f"total_seed_views={total_views}")
    print(f"view_range={view_range[0]}..{view_range[1]}")


if __name__ == "__main__":
    main()
