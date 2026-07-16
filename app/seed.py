import json
from datetime import date, timedelta

from sqlalchemy import func, select

from .data_service import all_locations
from .database import SessionLocal
from .models import Course, Location, Post


def seed_database() -> None:
    with SessionLocal() as db:
        location_count = db.scalar(select(func.count(Location.id))) or 0
        if location_count == 0:
            rows = []
            seen: set[str] = set()
            for item in all_locations():
                content_id = item.get("contentid", "")
                if not content_id or content_id in seen:
                    continue
                seen.add(content_id)
                rows.append(Location(
                    content_id=content_id,
                    category=item["category"],
                    title=item.get("title", ""),
                    address=item.get("addr1", ""),
                    image=item.get("firstimage", ""),
                    longitude=item.get("mapx", ""),
                    latitude=item.get("mapy", ""),
                    telephone=item.get("tel", ""),
                ))
            db.add_all(rows)

        post_count = db.scalar(select(func.count(Post.id))) or 0
        if post_count == 0:
            db.add_all([
                Post(title="서울숲에서 시작하는 반나절 산책 코스", content="서울숲을 둘러본 뒤 성수동 카페거리까지 천천히 걸어보세요.", password="1234", category="관광지", views=128),
                Post(title="비 오는 날 가기 좋은 서울 문화시설", content="국립중앙박물관과 서울공예박물관을 추천합니다. 실내 이동 위주라 편했어요.", password="1234", category="문화시설", views=84),
                Post(title="이번 주말 축제 정보 같이 나눠요", content="축제 카테고리에서 위치를 확인하고 주변 장소까지 함께 담아보세요.", password="1234", category="축제", views=57),
            ])
        else:
            sample_categories = {
                "서울숲에서 시작하는 반나절 산책 코스": "관광지",
                "비 오는 날 가기 좋은 서울 문화시설": "문화시설",
                "이번 주말 축제 정보 같이 나눠요": "축제",
            }
            sample_posts = db.scalars(select(Post).where(Post.title.in_(sample_categories))).all()
            for post in sample_posts:
                if post.password == "1234":
                    post.category = sample_categories[post.title]

        course_count = db.scalar(select(func.count(Course.id))) or 0
        if course_count == 0:
            samples = [item for item in all_locations() if item["category"] == "관광지" and item.get("mapx") and item.get("mapy")][:3]
            places = [
                {"contentid": item["contentid"], "title": item["title"], "category": item["category"], "addr1": item.get("addr1", ""), "firstimage": item.get("firstimage", ""), "mapx": item.get("mapx", ""), "mapy": item.get("mapy", "")}
                for item in samples
            ]
            if len(places) >= 2:
                db.add(Course(
                    title="서울의 초록을 만나는 하루",
                    description="서울의 대표 야외 명소를 천천히 둘러보는 샘플 코스입니다.",
                    password="1234",
                    start_date=date.today() + timedelta(days=7),
                    duration=1,
                    places_json=json.dumps(places, ensure_ascii=False),
                    ai_review="세 곳을 하루에 둘러보는 균형 잡힌 코스예요. 장소 간 실제 이동 시간은 출발 전에 확인해 주세요.",
                    views=42,
                ))
        db.commit()
