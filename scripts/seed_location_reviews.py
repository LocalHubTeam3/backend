"""Back up SQLite and replace only LocalHub's synthetic location-review samples."""

from __future__ import annotations

import hashlib
import os
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, func, insert, select


BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))
os.chdir(BACKEND_DIR)

from app.config import settings  # noqa: E402
from app.data_service import all_locations  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.models import Location, LocationReview  # noqa: E402


SAMPLE_SOURCE = "localhub-location-review-seed-v1"
AUTHORS = (
    "서울산책러", "주말나들이", "동네탐험가", "여행기록중", "서울한바퀴",
    "느린여행자", "오늘의발견", "골목수집가", "문화생활러", "가벼운발걸음",
    "도시여행자", "소소한나들이", "서울구경중", "기억수집가", "반나절여행",
)

CATEGORY_REVIEWS = {
    "관광지": {
        5: ("서울 나들이 장소를 찾다가 방문했는데 분위기가 인상 깊었어요.", "천천히 둘러보며 이곳만의 분위기를 느끼기 좋았어요.", "사진보다 직접 마주했을 때 더 기억에 남는 장소였어요."),
        4: ("부담 없이 일정에 넣어 둘러보기 좋았어요.", "주변을 걸으며 서울의 다른 매력을 느낄 수 있었어요.", "기대했던 분위기와 잘 맞아 만족스러운 방문이었어요."),
        3: ("가볍게 둘러보기에는 무난했어요.", "기대가 컸던 만큼 조금 아쉬웠지만 한 번쯤 들러볼 만했어요.", "짧게 머물며 분위기를 살펴보기 괜찮았어요."),
    },
    "문화시설": {
        5: ("문화적인 분위기를 차분히 즐길 수 있어 기억에 남았어요.", "관심 있던 주제를 가까이에서 접할 수 있어 만족스러웠어요.", "서울에서 문화 공간을 찾는 분께 소개하고 싶은 곳이에요."),
        4: ("일정 중 차분하게 둘러보기 좋은 문화 공간이었어요.", "공간의 성격이 분명해 흥미롭게 둘러봤어요.", "문화생활을 즐기고 싶은 날 방문하기 괜찮았어요."),
        3: ("전체적으로 무난하게 둘러봤어요.", "개인적인 관심사와는 조금 달랐지만 새로운 분위기를 경험했어요.", "기대했던 부분은 다소 아쉬웠지만 차분히 살펴보기 괜찮았어요."),
    },
    "쇼핑": {
        5: ("구경할 거리를 찾아 천천히 둘러보는 재미가 있었어요.", "쇼핑 일정에 넣었는데 활기찬 분위기가 마음에 들었어요.", "이곳만의 분위기를 느끼며 둘러보기 좋았어요."),
        4: ("부담 없이 둘러보며 쇼핑하기 괜찮았어요.", "다른 일정과 함께 들르기 좋은 쇼핑 장소였어요.", "구경하는 동안 지루하지 않아 만족스러웠어요."),
        3: ("가볍게 구경하기에는 무난했어요.", "기대했던 것보다는 평범했지만 둘러볼 만했어요.", "취향에 따라 만족도가 달라질 것 같아요."),
    },
    "숙박": {
        5: ("서울 여행 중 편안한 기분으로 머문 곳이라 기억에 남아요.", "여행 일정을 마무리하며 쉬어가기 만족스러웠어요.", "전체적인 인상이 좋아 다음 서울 일정에도 떠올릴 것 같아요."),
        4: ("서울 일정 중 머물기 전반적으로 무난하고 편안했어요.", "여행 동선에 맞춰 선택했는데 만족스러운 편이었어요.", "복잡한 일정 뒤 쉬어가기 괜찮았어요."),
        3: ("머무는 동안 전반적으로 무난했어요.", "개인적으로 조금 아쉬운 부분은 있었지만 큰 불편 없이 지냈어요.", "기대와는 조금 달랐지만 짧게 머물기에는 괜찮았어요."),
    },
    "레포츠": {
        5: ("활동적인 서울 일정을 원할 때 잘 어울리는 장소였어요.", "몸을 움직이며 기분을 전환하기 좋아 만족스러웠어요.", "평소와 다른 방식으로 서울을 즐긴 기분이 들었어요."),
        4: ("활동적인 일정에 넣어 즐기기 괜찮았어요.", "새로운 기분으로 시간을 보내기 좋은 곳이었어요.", "경험 자체가 기억에 남아 만족스러웠어요."),
        3: ("가볍게 경험해 보기에는 무난했어요.", "기대만큼은 아니었지만 색다른 시간을 보냈어요.", "취향과 컨디션에 따라 느낌이 달라질 것 같아요."),
    },
    "축제": {
        5: ("행사 특유의 생동감 있는 분위기가 기억에 남았어요.", "서울 나들이에 특별한 기분을 더해 준 경험이었어요.", "평소와 다른 분위기를 느낄 수 있어 즐거웠어요."),
        4: ("행사의 분위기를 느끼며 둘러보기 좋았어요.", "나들이 일정에 색다른 재미를 더하기 괜찮았어요.", "기대했던 분위기를 즐길 수 있어 만족했어요."),
        3: ("가볍게 분위기를 경험하기에는 무난했어요.", "기대가 컸던 만큼 조금 아쉬웠지만 색다른 시간이었어요.", "개인적인 취향과는 조금 달랐지만 한 번쯤 경험할 만했어요."),
    },
    "여행코스": {
        5: ("서울의 여러 모습을 이어서 살펴보는 흐름이 인상적이었어요.", "하나의 주제로 장소를 따라가 보는 재미가 있었어요.", "서울 나들이 계획에 참고하기 좋은 코스였어요."),
        4: ("장소들을 연결해 둘러보는 구성이 괜찮았어요.", "서울 일정을 계획할 때 참고하기 좋았어요.", "코스의 주제가 잘 느껴져 만족스러웠어요."),
        3: ("전체 흐름은 무난했지만 취향에 따라 조정하면 더 좋을 것 같아요.", "참고하기에는 괜찮았지만 일부 구성은 조금 아쉬웠어요.", "여유에 맞춰 골라 둘러보기 괜찮은 코스였어요."),
    },
}

FEATURES = (
    (("산", "봉", "둘레길"), "산과 길의 분위기를 좋아하는 분이라면 이름부터 눈길이 갈 만해요."),
    (("공원", "숲", "수목원"), "공원과 숲을 좋아해 선택했는데 장소의 성격이 잘 느껴졌어요."),
    (("궁", "릉", "묘", "성곽"), "역사적인 장소를 찾아보는 여행이라면 함께 살펴볼 만해요."),
    (("박물관", "미술관", "전시관", "기념관"), "이름에 담긴 주제에 관심이 있어 더욱 흥미롭게 둘러봤어요."),
    (("시장", "상가", "몰", "백화점"), "시장과 쇼핑 공간 특유의 분위기를 구경하는 재미가 있었어요."),
    (("한강", "천", "호수"), "물가 풍경이 있는 장소를 좋아해 기억에 남았어요."),
    (("사찰", "암", "성당", "교회"), "장소 이름에서 느껴지는 차분한 분위기가 인상적이었어요."),
)


def stable_number(*parts: object) -> int:
    value = "|".join(str(part) for part in parts).encode("utf-8")
    return int.from_bytes(hashlib.sha256(value).digest()[:8], "big")


def review_count(content_id: str) -> int:
    bucket = stable_number(content_id, "count") % 100
    return 2 if bucket < 25 else 3 if bucket < 83 else 4


def rating_for(content_id: str, index: int) -> int:
    bucket = stable_number(content_id, index, "rating") % 100
    return 5 if bucket < 50 else 4 if bucket < 88 else 3


def feature_sentence(title: str, content_id: str, index: int) -> str:
    matches = [sentence for keywords, sentence in FEATURES if any(keyword in title for keyword in keywords)]
    if not matches:
        return ""
    return matches[stable_number(content_id, index, "feature") % len(matches)]


def review_text(location: dict, rating: int, index: int) -> str:
    content_id = str(location["contentid"])
    category = location["category"]
    choices = CATEGORY_REVIEWS[category][rating]
    main = choices[stable_number(content_id, index, "text") % len(choices)]
    feature = feature_sentence(location.get("title", ""), content_id, index)
    return f"{main} {feature}".strip()


def sqlite_path() -> Path:
    if engine.url.get_backend_name() != "sqlite" or not engine.url.database or engine.url.database == ":memory:":
        raise RuntimeError("이 시드 스크립트는 파일 기반 SQLite DB에서만 실행할 수 있습니다.")
    path = Path(engine.url.database)
    return path if path.is_absolute() else (BACKEND_DIR / path).resolve()


def backup_database(database_path: Path) -> Path:
    if not database_path.exists():
        raise FileNotFoundError(f"백업할 DB가 없습니다: {database_path}")
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    backup_path = database_path.with_name(f"{database_path.stem}.before-location-review-seed.{stamp}{database_path.suffix}")
    with sqlite3.connect(database_path) as source, sqlite3.connect(backup_path) as target:
        source.backup(target)
    return backup_path


def build_rows(reference_time: datetime) -> list[dict]:
    rows = []
    seen = set()
    for location in all_locations():
        content_id = str(location.get("contentid", ""))
        if not content_id or content_id in seen:
            continue
        seen.add(content_id)
        for index in range(review_count(content_id)):
            rating = rating_for(content_id, index)
            age_days = stable_number(content_id, index, "date") % 540
            age_minutes = stable_number(content_id, index, "time") % 1440
            rows.append({
                "content_id": content_id,
                "author_nickname": AUTHORS[stable_number(content_id, index, "author") % len(AUTHORS)],
                "rating": rating,
                "content": review_text(location, rating, index),
                "created_at": reference_time - timedelta(days=age_days, minutes=age_minutes),
                "is_synthetic": True,
                "sample_source": SAMPLE_SOURCE,
            })
    return rows


def seed_location_reviews() -> tuple[Path, int]:
    database_path = sqlite_path()
    backup_path = backup_database(database_path)
    Base.metadata.create_all(bind=engine)
    rows = build_rows(datetime.now().replace(second=0, microsecond=0))

    with SessionLocal.begin() as db:
        known_ids = set(db.scalars(select(Location.content_id)).all())
        missing = {row["content_id"] for row in rows} - known_ids
        if missing:
            raise RuntimeError(f"locations 테이블에 없는 content_id가 {len(missing)}개 있습니다.")
        db.execute(delete(LocationReview).where(
            LocationReview.is_synthetic.is_(True),
            LocationReview.sample_source == SAMPLE_SOURCE,
        ))
        db.execute(insert(LocationReview), rows)

    with SessionLocal() as db:
        inserted = db.scalar(select(func.count(LocationReview.id)).where(
            LocationReview.is_synthetic.is_(True),
            LocationReview.sample_source == SAMPLE_SOURCE,
        )) or 0
    return backup_path, inserted


if __name__ == "__main__":
    backup, count = seed_location_reviews()
    print(f"DB backup: {backup}")
    print(f"Synthetic location reviews: {count:,}")
