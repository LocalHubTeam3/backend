import json
from math import asin, cos, radians, sin, sqrt

from fastapi import HTTPException

from .schemas import CoursePlace, PlannerAnalysisRequest


BASKET_FEEDBACK_INSTRUCTIONS = (
    "당신은 서울 여행 동선 분석 도우미입니다. 제공된 거리 계산 결과만 근거로 한국어 피드백을 작성하세요. "
    "현재 순서의 장점이나 비효율적인 장거리 구간을 짚고, 추천 순서가 더 짧을 때 변경 이유를 설명하세요. "
    "distance_saved_km가 0.05 이하이면 '현재 순서가 이미 효율적으로 최적화되어 있어 그대로 이동해도 좋습니다'처럼 자연스럽게 칭찬하고, "
    "0km 줄일 수 있다는 표현이나 distance_saved_km 같은 JSON 필드명은 답변에 쓰지 마세요. "
    "weather_forecast가 있으면 각 날짜마다 '- M/D: 준비하거나 주의할 행동' 형식의 글머리표를 정확히 하나씩 작성하세요. "
    "화면에 예보 수치가 따로 표시되므로 날씨 상태, 기온, 강수확률, 습도, 풍속 수치를 답변에 반복하지 말고 해석한 행동 지침만 쓰세요. "
    "각 날짜의 지침은 한 문장으로 간결하게 쓰고 우산, 겉옷, 물처럼 필요한 준비물을 구체적으로 제안하세요. "
    "입력에 없는 비의 강도·지속 시간이나 체감 상태는 추측하지 마세요. "
    "weather_forecast가 비어 있으면 날씨나 준비물을 추측하지 말고 예보 정보가 없다고 짧게 알리세요. "
    "직선거리임을 분명히 하고 실제 도로 이동거리·이동시간·교통수단은 만들어내지 마세요. "
    "'동선 피드백'과 '날씨·준비물' 두 제목으로 나누어 간결한 글머리표로 작성하세요."
)


def _fallback_feedback(current: dict, recommended: dict, saved: float, weather: list) -> str:
    if saved <= 0.05:
        route_feedback = (
            f"- 현재 순서의 직선거리 합계는 {current['total_distance_km']}km이며, 계산된 최적 동선과 같습니다. "
            "장소 배치가 효율적이므로 지금 순서를 유지해도 좋습니다."
        )
    else:
        route_feedback = (
            f"- 현재 순서는 직선거리 {current['total_distance_km']}km이며, 추천 순서는 "
            f"{recommended['total_distance_km']}km입니다. 순서를 바꾸면 약 {saved}km 줄일 수 있습니다."
        )

    if not weather:
        weather_feedback = "- 연결된 예보 정보가 없어 날씨와 준비물을 판단할 수 없습니다."
    else:
        advice_by_day = []
        for item in weather:
            day = item.date.strftime("%m/%d")
            advice = []
            if (item.precipitation_probability or 0) >= 40 or any(word in item.condition for word in ("비", "소나기", "눈", "강수")):
                advice.append("우산이나 가벼운 우비를 준비하세요.")
            if item.temperature_max is not None and item.temperature_max >= 28:
                advice.append("물을 자주 마시고 자외선 차단제를 챙기세요.")
            if item.temperature_min is not None and item.temperature_max is not None and item.temperature_max - item.temperature_min >= 8:
                advice.append("일교차에 대비해 얇은 겉옷을 챙기세요.")
            if item.wind_speed is not None and item.wind_speed >= 7:
                advice.append("바람에 날리지 않는 겉옷과 소지품을 준비하세요.")
            if not advice:
                advice.append("걷기 편하고 통풍이 잘되는 복장을 준비하세요.")
            advice_by_day.append(f"- {day}: {' '.join(advice)}")
        weather_feedback = "\n".join(advice_by_day)

    return f"동선 피드백\n{route_feedback}\n\n날씨·준비물\n{weather_feedback}"


def _coordinates(place: CoursePlace) -> tuple[float, float]:
    try:
        latitude, longitude = float(place.mapy), float(place.mapx)
    except (TypeError, ValueError):
        raise HTTPException(400, f"{place.title}의 좌표 정보가 없어 동선을 분석할 수 없습니다.") from None
    if not 37.3 <= latitude <= 37.8 or not 126.7 <= longitude <= 127.3:
        raise HTTPException(400, f"{place.title}의 좌표가 서울 범위를 벗어납니다.")
    return latitude, longitude


def distance_km(first: CoursePlace, second: CoursePlace) -> float:
    lat1, lon1 = map(radians, _coordinates(first))
    lat2, lon2 = map(radians, _coordinates(second))
    delta_lat, delta_lon = lat2 - lat1, lon2 - lon1
    value = sin(delta_lat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(delta_lon / 2) ** 2
    return 6371.0088 * 2 * asin(sqrt(value))


def route_distance(places: list[CoursePlace]) -> float:
    return sum(distance_km(first, second) for first, second in zip(places, places[1:]))


def _improve_route(route: list[CoursePlace]) -> list[CoursePlace]:
    best, best_distance = route[:], route_distance(route)
    improved = True
    while improved:
        improved = False
        for start in range(len(best) - 1):
            for end in range(start + 1, len(best)):
                candidate = best[:start] + list(reversed(best[start:end + 1])) + best[end + 1:]
                candidate_distance = route_distance(candidate)
                if candidate_distance + 1e-9 < best_distance:
                    best, best_distance = candidate, candidate_distance
                    improved = True
    return best


def recommend_route(places: list[CoursePlace]) -> list[CoursePlace]:
    if len(places) < 3:
        return places[:]
    candidates = [places[:]]
    for first in places:
        remaining, route = [place for place in places if place.contentid != first.contentid], [first]
        while remaining:
            next_place = min(remaining, key=lambda place: (distance_km(route[-1], place), place.contentid))
            route.append(next_place)
            remaining.remove(next_place)
        candidates.append(_improve_route(route))
    return min(candidates, key=lambda route: (route_distance(route), [place.contentid for place in route]))


def route_analysis(places: list[CoursePlace]) -> dict:
    legs = [
        {
            "from_id": first.contentid, "from_title": first.title,
            "to_id": second.contentid, "to_title": second.title,
            "distance_km": round(distance_km(first, second), 2),
        }
        for first, second in zip(places, places[1:])
    ]
    return {
        "location_ids": [place.contentid for place in places],
        "total_distance_km": round(sum(leg["distance_km"] for leg in legs), 2),
        "legs": legs,
    }


def analyze_request(payload: PlannerAnalysisRequest, text_generator) -> dict:
    ids = [place.contentid for place in payload.places]
    if len(ids) != len(set(ids)):
        raise HTTPException(400, "중복된 장소가 있습니다.")
    current = route_analysis(payload.places)
    recommended_places = recommend_route(payload.places)
    recommended = route_analysis(recommended_places)
    saved = round(max(0, current["total_distance_km"] - recommended["total_distance_km"]), 2)
    context = {
        "user_request": payload.request or "선택한 장소 조합을 검토해 주세요.",
        "selected_locations_in_order": [place.model_dump() for place in payload.places],
        "distance_basis": "장소 좌표 사이의 대권 직선거리(km). 실제 도로 거리나 이동시간이 아님.",
        "current_route": current,
        "recommended_route": recommended,
        "distance_saved_km": saved,
        "weather_forecast": [item.model_dump(mode="json") for item in payload.weather],
    }
    generated_feedback = text_generator(BASKET_FEEDBACK_INSTRUCTIONS, json.dumps(context, ensure_ascii=False))
    feedback = generated_feedback or _fallback_feedback(current, recommended, saved, payload.weather)
    return {
        "feedback": feedback,
        "feedback_source": "llm" if generated_feedback else "local",
        "references": [{"id": place.contentid, "title": place.title} for place in payload.places],
        "current_route": current,
        "recommended_route": recommended,
        "distance_saved_km": saved,
    }
