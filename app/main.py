import json
import logging
from contextlib import asynccontextmanager
from datetime import date, datetime, timedelta, timezone
from math import ceil
from urllib.parse import quote

import httpx
from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session

from .config import settings
from .data_service import search_locations, summary
from .database import Base, engine, get_db
from .models import Course, Location, LocationReview, Post, Review
from .planner_analysis import analyze_request
from .schemas import ChatRequest, CourseCreate, CourseDescriptionRequest, LocationReviewSummary, PasswordCheck, PlannerAnalysisRequest, PostCreate, PostOut, PostUpdate, ReviewCreate, ReviewOut, ReviewUpdate
from .seed import seed_database
from .weather_service import seoul_forecast


logger = logging.getLogger(__name__)

COURSE_DESCRIPTION_INSTRUCTIONS = (
    "당신은 서울 여행 코스 소개를 작성하는 도우미입니다. 입력된 장소의 이름, 카테고리, 주소와 방문 순서만 근거로 장소들의 공통 주제를 파악하세요. "
    "자연, 역사, 문화, 예술, 쇼핑, 휴식, 체험 같은 핵심 성격을 찾아 이 코스가 어떤 취향의 여행자에게 어울리는지 한국어 2~3문장으로 소개하세요. "
    "예를 들어 산과 공원 중심이면 자연을 좋아하거나 산책하고 싶은 사람에게, 궁궐과 유적 중심이면 한국의 역사를 알고 싶은 사람에게 추천하는 식으로 작성하세요. "
    "성격이 섞여 있으면 가장 두드러진 주제 두 가지를 자연스럽게 연결하세요. 장소를 단순히 나열하지 말고 제목, 글머리표, 따옴표 없이 소개 문장만 반환하세요. "
    "입력에 없는 시설, 체험, 운영시간, 이동시간, 날씨는 추측하지 마세요."
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    seed_database()
    yield


app = FastAPI(title="LocalHub Seoul API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_origin_regex=settings.frontend_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def parse_course_places(course: Course) -> tuple[list[dict], dict[str, list[dict]]]:
    """Read both legacy flat courses and the date-keyed course format."""
    raw = json.loads(course.places_json)
    daily_places = {
        (course.start_date + timedelta(days=offset)).isoformat(): []
        for offset in range(max(1, course.duration))
    }
    if isinstance(raw, list):
        daily_places[course.start_date.isoformat()] = raw
        return raw, daily_places
    if isinstance(raw, dict):
        stored_days = {str(day): places for day, places in raw.items() if isinstance(places, list)}
        daily_places.update(stored_days)
        return [place for places in stored_days.values() for place in places], daily_places
    return [], {}


def payload_daily_places(payload: CourseCreate) -> dict[str, list[dict]]:
    if payload.daily_places is None:
        return {payload.start_date.isoformat(): [place.model_dump() for place in payload.places]}
    return {
        day.isoformat(): [place.model_dump() for place in places]
        for day, places in sorted(payload.daily_places.items())
    }


def serialize_course(course: Course) -> dict:
    places, daily_places = parse_course_places(course)
    return {
        "id": course.id,
        "title": course.title,
        "description": course.description,
        "start_date": course.start_date,
        "duration": course.duration,
        "places": places,
        "daily_places": daily_places,
        "ai_review": course.ai_review,
        "views": course.views,
        "created_at": course.created_at,
    }


def openai_text(instructions: str, user_input: str) -> str | None:
    """Call the Responses API only when a key is configured; failures use local fallback."""
    if not settings.openai_api_key:
        return None
    try:
        response = httpx.post(
            "https://api.openai.com/v1/responses",
            headers={"Authorization": f"Bearer {settings.openai_api_key}"},
            json={
                "model": settings.openai_model,
                "instructions": instructions,
                "input": user_input,
                "reasoning": {"effort": "low"},
                "max_output_tokens": 900,
            },
            timeout=20,
        )
        response.raise_for_status()
        payload = response.json()
        for output in payload.get("output", []):
            for content in output.get("content", []):
                if content.get("type") == "output_text" and content.get("text"):
                    return content["text"].strip()
    except (httpx.HTTPError, KeyError, ValueError) as error:
        logger.warning("OpenAI text generation failed: %s", error)
        return None
    logger.warning("OpenAI text generation returned no output text")
    return None


def course_place_popularity(db: Session) -> dict[str, int]:
    popularity: dict[str, int] = {}
    for places_json, views in db.execute(select(Course.places_json, Course.views)).all():
        try:
            raw = json.loads(places_json)
            places = raw if isinstance(raw, list) else [place for day in raw.values() for place in day]
            place_ids = {
                str(place.get("contentid", ""))
                for place in places
                if place.get("contentid")
            }
        except (TypeError, ValueError, json.JSONDecodeError):
            logger.warning("Skipping invalid course places JSON while calculating popularity")
            continue
        for contentid in place_ids:
            popularity[contentid] = popularity.get(contentid, 0) + max(0, int(views or 0))
    return popularity


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "localhub-seoul"}


@app.get("/api/locations/summary")
def location_summary():
    return summary()


@app.get("/api/locations")
def locations(
    category: str = "전체",
    q: str = "",
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=1000),
    db: Session = Depends(get_db),
):
    popularity = course_place_popularity(db)
    result = [
        {**place, "popularity": popularity.get(str(place.get("contentid", "")), 0)}
        for place in search_locations(category, q)
    ]
    result.sort(key=lambda place: (-place["popularity"], place.get("title", "").casefold(), place["contentid"]))
    start = (page - 1) * size
    return {
        "items": result[start:start + size],
        "total": len(result),
        "page": page,
        "size": size,
        "pages": max(1, ceil(len(result) / size)),
    }


@app.get("/api/locations/{content_id}/reviews", response_model=LocationReviewSummary)
def location_reviews(content_id: str, db: Session = Depends(get_db)):
    location_exists = db.scalar(select(Location.id).where(Location.content_id == content_id))
    if location_exists is None:
        raise HTTPException(404, "장소를 찾을 수 없습니다.")

    average_rating, review_count = db.execute(
        select(func.avg(LocationReview.rating), func.count(LocationReview.id))
        .where(LocationReview.content_id == content_id)
    ).one()
    recent_reviews = db.scalars(
        select(LocationReview)
        .where(LocationReview.content_id == content_id)
        .order_by(desc(LocationReview.created_at), desc(LocationReview.id))
        .limit(3)
    ).all()
    return {
        "content_id": content_id,
        "average_rating": round(float(average_rating or 0), 1),
        "review_count": int(review_count or 0),
        "recent_reviews": recent_reviews,
    }


@app.get("/api/posts")
def list_posts(
    q: str = "",
    category: str = "전체",
    page: int = Query(1, ge=1),
    size: int = Query(10, ge=1, le=50),
    sort: str = "latest",
    db: Session = Depends(get_db),
):
    filters = []
    if q:
        filters.append(or_(Post.title.contains(q), Post.content.contains(q)))
    if category != "전체":
        filters.append(Post.category == category)
    count = db.scalar(select(func.count(Post.id)).where(*filters)) or 0
    order = desc(Post.views) if sort == "popular" else desc(Post.created_at)
    items = db.scalars(select(Post).where(*filters).order_by(order).offset((page - 1) * size).limit(size)).all()
    return {"items": [PostOut.model_validate(item) for item in items], "total": count, "page": page, "pages": max(1, ceil(count / size))}


@app.get("/api/posts/{post_id}", response_model=PostOut)
def get_post(post_id: int, db: Session = Depends(get_db)):
    post = db.get(Post, post_id)
    if not post:
        raise HTTPException(404, "게시글을 찾을 수 없습니다.")
    post.views += 1
    db.commit()
    db.refresh(post)
    return post


@app.post("/api/posts", response_model=PostOut, status_code=status.HTTP_201_CREATED)
def create_post(payload: PostCreate, db: Session = Depends(get_db)):
    post = Post(**payload.model_dump())
    db.add(post)
    db.commit()
    db.refresh(post)
    return post


@app.put("/api/posts/{post_id}", response_model=PostOut)
def update_post(post_id: int, payload: PostUpdate, db: Session = Depends(get_db)):
    post = db.get(Post, post_id)
    if not post:
        raise HTTPException(404, "게시글을 찾을 수 없습니다.")
    if post.password != payload.password:
        raise HTTPException(403, "비밀번호가 일치하지 않습니다.")
    post.title, post.content, post.category = payload.title, payload.content, payload.category
    db.commit()
    db.refresh(post)
    return post


@app.delete("/api/posts/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_post(post_id: int, payload: PasswordCheck, db: Session = Depends(get_db)):
    post = db.get(Post, post_id)
    if not post:
        raise HTTPException(404, "게시글을 찾을 수 없습니다.")
    if post.password != payload.password:
        raise HTTPException(403, "비밀번호가 일치하지 않습니다.")
    db.delete(post)
    db.commit()


@app.get("/api/posts/{post_id}/reviews", response_model=list[ReviewOut])
def list_reviews(post_id: int, db: Session = Depends(get_db)):
    if not db.get(Post, post_id):
        raise HTTPException(404, "게시글을 찾을 수 없습니다.")
    return db.scalars(select(Review).where(Review.post_id == post_id).order_by(Review.created_at)).all()


@app.post("/api/posts/{post_id}/reviews", response_model=ReviewOut, status_code=status.HTTP_201_CREATED)
def create_review(post_id: int, payload: ReviewCreate, db: Session = Depends(get_db)):
    if not db.get(Post, post_id):
        raise HTTPException(404, "게시글을 찾을 수 없습니다.")
    review = Review(post_id=post_id, **payload.model_dump())
    db.add(review)
    db.commit()
    db.refresh(review)
    return review


@app.put("/api/reviews/{review_id}", response_model=ReviewOut)
def update_review(review_id: int, payload: ReviewUpdate, db: Session = Depends(get_db)):
    review = db.get(Review, review_id)
    if not review:
        raise HTTPException(404, "댓글을 찾을 수 없습니다.")
    if review.password != payload.password:
        raise HTTPException(403, "비밀번호가 일치하지 않습니다.")
    review.author, review.content = payload.author, payload.content
    db.commit()
    db.refresh(review)
    return review


@app.post("/api/reviews/{review_id}/verify")
def verify_review_password(review_id: int, payload: PasswordCheck, db: Session = Depends(get_db)):
    review = db.get(Review, review_id)
    if not review:
        raise HTTPException(404, "댓글을 찾을 수 없습니다.")
    if review.password != payload.password:
        raise HTTPException(403, "비밀번호가 일치하지 않습니다.")
    return {"valid": True}


@app.delete("/api/reviews/{review_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_review(review_id: int, payload: PasswordCheck, db: Session = Depends(get_db)):
    review = db.get(Review, review_id)
    if not review:
        raise HTTPException(404, "댓글을 찾을 수 없습니다.")
    if review.password != payload.password:
        raise HTTPException(403, "비밀번호가 일치하지 않습니다.")
    db.delete(review)
    db.commit()


@app.get("/api/courses")
def list_courses(upcoming: bool = False, db: Session = Depends(get_db)):
    query = select(Course)
    if upcoming:
        query = query.where(Course.start_date >= date.today()).order_by(Course.start_date)
    else:
        query = query.order_by(desc(Course.views), desc(Course.created_at))
    return [serialize_course(item) for item in db.scalars(query.limit(50)).all()]


@app.get("/api/courses/{course_id}")
def get_course(course_id: int, db: Session = Depends(get_db)):
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "코스를 찾을 수 없습니다.")
    return serialize_course(course)


@app.post("/api/courses/{course_id}/view")
def record_course_view(course_id: int, db: Session = Depends(get_db)):
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "코스를 찾을 수 없습니다.")
    course.views += 1
    db.commit()
    db.refresh(course)
    return {"views": course.views}


@app.post("/api/courses/{course_id}/verify")
def verify_course_password(course_id: int, payload: PasswordCheck, db: Session = Depends(get_db)):
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "코스를 찾을 수 없습니다.")
    if course.password != payload.password:
        raise HTTPException(403, "비밀번호가 일치하지 않습니다.")
    return {"valid": True}


@app.post("/api/courses", status_code=status.HTTP_201_CREATED)
def create_course(payload: CourseCreate, db: Session = Depends(get_db)):
    daily_places = payload_daily_places(payload)
    place_names = [place["title"] for places in daily_places.values() for place in places]
    review = f"{len(place_names)}개 장소를 잇는 알찬 서울 코스예요. "
    if len(place_names) >= 4:
        review += "일정이 다소 빽빽할 수 있으니 장소별 체류 시간과 이동 여유를 확인해 보세요."
    else:
        review += f"{place_names[0]}에서 시작해 {place_names[-1]}로 마무리하는 흐름이 자연스럽습니다."
    ai_review = openai_text(
        "서울 여행 코스를 평가하는 도우미다. 입력에 포함된 장소만 근거로 동선과 일정 밀도를 한국어 2문장으로 간단히 평가한다. 실제 도로 이동시간은 추측하지 않는다.",
        f"당일 코스 장소 순서: {' -> '.join(place_names)}",
    ) or review
    course = Course(
        title=payload.title,
        description=payload.description,
        password=payload.password,
        start_date=payload.start_date,
        duration=payload.duration,
        places_json=json.dumps(daily_places, ensure_ascii=False),
        ai_review=ai_review,
    )
    db.add(course)
    db.commit()
    db.refresh(course)
    return serialize_course(course)


@app.put("/api/courses/{course_id}")
def update_course(course_id: int, payload: CourseCreate, db: Session = Depends(get_db)):
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "코스를 찾을 수 없습니다.")
    if course.password != payload.password:
        raise HTTPException(403, "비밀번호가 일치하지 않습니다.")
    daily_places = payload_daily_places(payload)
    place_names = [place["title"] for places in daily_places.values() for place in places]
    review = f"{len(place_names)}개 장소를 잇는 알찬 서울 코스예요. "
    if len(place_names) >= 4:
        review += "일정이 다소 빽빽할 수 있으니 장소별 체류 시간과 이동 여유를 확인해 보세요."
    else:
        review += f"{place_names[0]}에서 시작해 {place_names[-1]}로 마무리하는 흐름이 자연스럽습니다."
    course.title = payload.title
    course.description = payload.description
    course.start_date = payload.start_date
    course.duration = payload.duration
    course.places_json = json.dumps(daily_places, ensure_ascii=False)
    course.ai_review = openai_text(
        "서울 여행 코스를 평가하는 도우미다. 입력에 포함된 장소만 근거로 동선과 일정 밀도를 한국어 2문장으로 간단히 평가한다. 실제 도로 이동시간은 추측하지 않는다.",
        f"당일 코스 장소 순서: {' -> '.join(place_names)}",
    ) or review
    db.commit()
    db.refresh(course)
    return serialize_course(course)


@app.delete("/api/courses/{course_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_course(course_id: int, payload: PasswordCheck, db: Session = Depends(get_db)):
    course = db.get(Course, course_id)
    if not course:
        raise HTTPException(404, "코스를 찾을 수 없습니다.")
    if course.password != payload.password:
        raise HTTPException(403, "비밀번호가 일치하지 않습니다.")
    db.delete(course)
    db.commit()


@app.get("/api/weather")
async def weather(
    start: date | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
):
    first = start_date or start or date.today()
    last = end_date or first + timedelta(days=2)
    if last < first:
        raise HTTPException(400, "여행 종료일은 시작일보다 빠를 수 없습니다.")
    if last > first + timedelta(days=4):
        raise HTTPException(400, "여행 일정과 날씨는 시작일 포함 최대 5일까지 조회할 수 있습니다.")
    return await seoul_forecast(first, last)


@app.post("/api/ai/travel-basket-feedback")
def travel_basket_feedback(payload: PlannerAnalysisRequest):
    return analyze_request(payload, openai_text)


@app.post("/api/ai/course-description")
def course_description(payload: CourseDescriptionRequest):
    place_context = [
        {
            "order": index,
            "title": place.title,
            "category": place.category,
            "address": place.addr1,
        }
        for index, place in enumerate(payload.places, start=1)
    ]
    description = openai_text(COURSE_DESCRIPTION_INSTRUCTIONS, json.dumps(place_context, ensure_ascii=False))
    if not description:
        raise HTTPException(503, "AI 코스 소개를 생성하지 못했습니다. 직접 작성해 주세요.")
    return {"description": description}


@app.get("/api/crowd")
def crowd(area: str):
    if not settings.seoul_api_key:
        return {"supported": False, "message": "SEOUL_API_KEY를 설정하면 최신 추정 인구를 확인할 수 있습니다."}
    try:
        url = f"https://openapi.seoul.go.kr:8088/{settings.seoul_api_key}/json/citydata_ppltn/1/5/{quote(area)}"
        response = httpx.get(url, timeout=15)
        response.raise_for_status()
        data = response.json().get("SeoulRtd.citydata_ppltn", {}).get("row", [])[0]
        return {"supported": True, "area": data.get("AREA_NM", area), "level": data.get("AREA_CONGEST_LVL"), "message": data.get("AREA_CONGEST_MSG"), "min": data.get("AREA_PPLTN_MIN"), "max": data.get("AREA_PPLTN_MAX"), "time": data.get("PPLTN_TIME")}
    except (httpx.HTTPError, KeyError, IndexError, ValueError):
        return {"supported": False, "message": "혼잡도 정보를 가져오지 못했습니다."}


@app.post("/api/chat")
def chat(payload: ChatRequest, db: Session = Depends(get_db)):
    message = payload.message.strip()
    category = next((name for name in ["관광지", "레포츠", "문화시설", "쇼핑", "숙박", "축제", "여행코스"] if name in message), "전체")
    if "게시글" in message or "커뮤니티" in message:
        keyword = message.replace("게시글", "").replace("커뮤니티", "").replace("검색", "").strip()
        query = select(Post).order_by(desc(Post.created_at)).limit(3)
        if keyword:
            query = select(Post).where(or_(Post.title.contains(keyword), Post.content.contains(keyword))).limit(3)
        posts = db.scalars(query).all()
        answer = "관련 게시글은 " + (", ".join(f"‘{p.title}’" for p in posts) if posts else "아직 없습니다") + "."
        return {"answer": answer, "sources": [{"type": "community", "id": p.id} for p in posts]}
    keyword = ""
    for token in message.replace("추천", "").replace("알려줘", "").replace("어디", "").split():
        if len(token) >= 2 and token not in CATEGORY_FILES_KEYS:
            keyword = token
            break
    matches = search_locations(category, keyword)[:5]
    if not matches and keyword:
        matches = search_locations(category)[:5]
    if matches:
        names = ", ".join(item["title"] for item in matches)
        prefix = f"서울 {category} 데이터에서" if category != "전체" else "서울 지역 데이터에서"
        answer = f"{prefix} {names}을(를) 확인해 보세요. 지역정보 페이지에서 위치와 주소를 더 볼 수 있어요."
    else:
        answer = "조건에 맞는 장소를 찾지 못했어요. 관광지, 문화시설, 축제, 숙박처럼 카테고리를 넣어 다시 물어보세요."
    context = "\n".join(f"- {item['title']} | {item.get('category')} | {item.get('addr1', '')}" for item in matches)
    answer = openai_text(
        "LocalHub 서울 여행 도우미다. 제공된 지역정보 컨텍스트만 근거로 친절한 한국어 3문장 이내로 답한다. 컨텍스트에 없는 운영시간, 가격, 실시간 사실은 만들어내지 않는다.",
        f"사용자 질문: {message}\n지역정보:\n{context or '검색 결과 없음'}",
    ) or answer
    return {"answer": answer, "sources": [{"type": "location", "contentid": item["contentid"], "title": item["title"]} for item in matches]}


CATEGORY_FILES_KEYS = {"서울", "지역", "정보", "장소", "관광지", "레포츠", "문화시설", "쇼핑", "숙박", "축제", "여행코스"}
