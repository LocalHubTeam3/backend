from datetime import datetime, timezone

from app.config import Settings, get_settings
from app.models import CrowdCache, Location


def locations(db):
    values = [
        Location(content_id="1", title="서울숲", address="서울 성동구", longitude=127.0, latitude=37.5, category1="관광", content_type_id="12", image_url="https://example.com/forest.jpg"),
        Location(content_id="2", title="경복궁", address="서울 종로구", longitude=126.9, latitude=37.6, category1="역사", content_type_id="12"),
        Location(content_id="3", title="광화문광장", address="서울 종로구", longitude=126.97, latitude=37.57, category1="관광", content_type_id="14"),
    ]
    db.add_all(values); db.commit()
    return values


def test_health_and_openapi(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/").json()["service"] == "LocalHub API"
    paths = client.get("/openapi.json").json()["paths"]
    assert {"/api/locations", "/api/posts", "/api/courses", "/api/chat"} <= set(paths)


def test_feature_status_does_not_expose_keys(client, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "openai_api_key", "secret-openai")
    monkeypatch.setattr(settings, "seoul_api_key", "secret-seoul")
    response = client.get("/api/features")
    assert response.json() == {"openai_api_configured": True, "seoul_api_configured": True}
    assert "secret" not in response.text


def test_map_page_and_map_locations(client, db):
    locations(db)
    response = client.get("/api/map/locations", params={"content_type": "12"})
    assert response.status_code == 200
    assert response.json()["total"] == 2
    assert response.json()["items"][0]["image_url"] == "https://example.com/forest.jpg"
    assert client.get("/api/map/locations", params={"content_type": "39"}).status_code == 422


def test_comma_separated_cors_origins(monkeypatch):
    monkeypatch.setenv("FRONTEND_ORIGINS", "https://one.example,https://two.example")
    assert Settings().frontend_origins == ["https://one.example", "https://two.example"]


def test_location_search_pagination_and_404(client, db):
    locations(db)
    response = client.get("/api/locations", params={"search": "서울", "category": "관광", "size": 1})
    assert response.status_code == 200
    assert response.json()["total"] == 2
    assert response.json()["items"][0]["longitude"] == 127.0
    assert client.get("/api/locations/999").status_code == 404
    assert client.get("/api/locations", params={"size": 101}).status_code == 422
    assert client.get("/api/locations", params={"content_type": "999"}).json()["total"] == 0


def test_post_crud_password_and_views(client):
    payload = {"category": "질문", "title": "서울숲 질문", "content": "어디로 가나요", "password": "1234"}
    created = client.post("/api/posts", json=payload)
    assert created.status_code == 201
    post_id = created.json()["id"]
    assert "edit_password" not in created.text and "password" not in created.json()
    assert client.get(f"/api/posts/{post_id}").json()["views"] == 1
    wrong = {**payload, "title": "수정", "password": "wrong"}
    assert client.put(f"/api/posts/{post_id}", json=wrong).status_code == 403
    updated = client.put(f"/api/posts/{post_id}", json={**payload, "title": "수정"})
    assert updated.json()["title"] == "수정"
    assert client.request("DELETE", f"/api/posts/{post_id}", json={"password": "wrong"}).status_code == 403
    assert client.request("DELETE", f"/api/posts/{post_id}", json={"password": "1234"}).status_code == 204


def test_course_crud_order_and_validation(client, db):
    ids = [item.id for item in locations(db)]
    base = {"title": "나들이", "description": "서울 코스", "password": "1234", "location_ids": ids[:2]}
    assert client.post("/api/courses", json={**base, "location_ids": [ids[0], ids[0]]}).status_code == 400
    assert client.post("/api/courses", json={**base, "location_ids": [ids[0], 999]}).status_code == 400
    created = client.post("/api/courses", json=base)
    assert created.status_code == 201
    course_id = created.json()["id"]
    assert [item["id"] for item in created.json()["locations"]] == ids[:2]
    changed = {**base, "location_ids": list(reversed(ids[1:])), "description": "변경"}
    updated = client.put(f"/api/courses/{course_id}", json=changed)
    assert [item["id"] for item in updated.json()["locations"]] == list(reversed(ids[1:]))
    assert "password" not in updated.text
    assert client.request("DELETE", f"/api/courses/{course_id}", json={"password": "1234"}).status_code == 204


def test_crowd_unmapped_and_cached(client, db):
    place = Location(content_id="10", title="일반 장소", address=None)
    mapped = Location(content_id="11", title="경복궁", address=None, crowd_area_code="POI009", crowd_area_name="경복궁")
    db.add_all([place, mapped]); db.commit()
    db.add(CrowdCache(area_code="POI009", area_name="경복궁", congestion_level="보통", population_min=1000, population_max=2000, source_updated_at=datetime.now(timezone.utc), cached_at=datetime.now(timezone.utc)))
    db.commit()
    assert client.get(f"/api/locations/{place.id}/crowd").json()["available"] is False
    result = client.get(f"/api/locations/{mapped.id}/crowd")
    assert result.status_code == 200
    assert result.json()["population_estimate"] == 1500


def test_crowd_missing_api_key_has_friendly_message(client, db, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "seoul_api_key", "")
    place = Location(content_id="20", title="서울숲", address=None, crowd_area_code="POI013", crowd_area_name="서울숲공원")
    db.add(place); db.commit()
    response = client.get(f"/api/locations/{place.id}/crowd")
    assert response.status_code == 503
    assert response.json()["detail"] == "서울시 API 키를 적어야 해요."
