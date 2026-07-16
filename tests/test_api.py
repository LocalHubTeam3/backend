import json
import unittest
from datetime import date, timedelta
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.database import SessionLocal
from app.main import app
from app.models import Course, LocationReview


class ApiSmokeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client_context = TestClient(app)
        cls.client = cls.client_context.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client_context.__exit__(None, None, None)

    def test_health_and_seeded_locations(self):
        self.assertEqual(self.client.get("/api/health").status_code, 200)
        summary = self.client.get("/api/locations/summary").json()
        self.assertEqual(summary["total"], 6518)
        self.assertEqual(summary["categories"]["관광지"], 783)

    def test_location_filter_and_weather(self):
        result = self.client.get("/api/locations", params={"category": "숙박", "size": 5}).json()
        self.assertEqual(result["total"], 423)
        self.assertTrue(all(item["category"] == "숙박" for item in result["items"]))
        self.assertTrue(all("popularity" in item for item in result["items"]))
        self.assertEqual(
            [item["popularity"] for item in result["items"]],
            sorted((item["popularity"] for item in result["items"]), reverse=True),
        )
        self.assertEqual(len(self.client.get("/api/weather").json()["items"]), 3)

    def test_location_popularity_sums_course_views(self):
        with SessionLocal() as db:
            courses = db.scalars(select(Course)).all()
            course = next(item for item in courses if item.views > 0 and json.loads(item.places_json))
            target = json.loads(course.places_json)[0]
            expected = sum(
                item.views
                for item in courses
                if any(str(place["contentid"]) == str(target["contentid"]) for place in json.loads(item.places_json))
            )
        locations = self.client.get("/api/locations", params={"q": target["title"], "size": 1000}).json()["items"]
        matched = next(item for item in locations if str(item["contentid"]) == str(target["contentid"]))
        self.assertEqual(matched["popularity"], expected)

    def test_location_reviews_are_loaded_per_place(self):
        place = self.client.get("/api/locations", params={"category": "관광지", "size": 1}).json()["items"][0]
        response = self.client.get(f"/api/locations/{place['contentid']}/reviews")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["content_id"], place["contentid"])
        self.assertGreaterEqual(payload["review_count"], 2)
        self.assertLessEqual(payload["review_count"], 4)
        self.assertGreaterEqual(payload["average_rating"], 3)
        self.assertLessEqual(len(payload["recent_reviews"]), 3)
        self.assertTrue(all(review["is_synthetic"] for review in payload["recent_reviews"]))
        self.assertEqual(self.client.get("/api/locations/not-a-real-content-id/reviews").status_code, 404)

    def test_all_locations_have_sample_reviews_with_expected_distribution(self):
        with SessionLocal() as db:
            total = db.scalar(select(func.count(LocationReview.id))) or 0
            covered = db.scalar(select(func.count(func.distinct(LocationReview.content_id)))) or 0
            positive = db.scalar(select(func.count(LocationReview.id)).where(LocationReview.rating >= 4)) or 0
            per_location = db.execute(
                select(LocationReview.content_id, func.count(LocationReview.id))
                .group_by(LocationReview.content_id)
            ).all()
        self.assertGreaterEqual(total, 18000)
        self.assertLessEqual(total, 20000)
        self.assertEqual(covered, 6518)
        self.assertTrue(all(2 <= count <= 4 for _, count in per_location))
        self.assertGreaterEqual(positive / total, 0.85)
        self.assertLessEqual(positive / total, 0.90)

    def test_post_crud_and_password(self):
        created = self.client.post("/api/posts", json={"title": "API 테스트 글", "content": "CRUD 검증용 내용", "password": "test12", "category": "관광지"})
        self.assertEqual(created.status_code, 201)
        post_id = created.json()["id"]
        self.addCleanup(lambda: self.client.request("DELETE", f"/api/posts/{post_id}", json={"password": "test12"}))
        denied = self.client.put(f"/api/posts/{post_id}", json={"title": "수정 제목", "content": "수정 내용", "password": "wrong", "category": "관광지"})
        self.assertEqual(denied.status_code, 403)
        updated = self.client.put(f"/api/posts/{post_id}", json={"title": "수정 제목", "content": "수정 내용", "password": "test12", "category": "문화시설"})
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["title"], "수정 제목")
        deleted = self.client.request("DELETE", f"/api/posts/{post_id}", json={"password": "test12"})
        self.assertEqual(deleted.status_code, 204)

    def test_chat_and_seeded_course(self):
        chat = self.client.post("/api/chat", json={"message": "서울 문화시설 추천"})
        self.assertEqual(chat.status_code, 200)
        self.assertTrue(chat.json()["sources"])
        courses = self.client.get("/api/courses", params={"upcoming": True})
        self.assertEqual(courses.status_code, 200)
        self.assertTrue(courses.json())

    def test_post_review_password_crud_and_views(self):
        created = self.client.post("/api/posts", json={"title": "댓글 기능 테스트", "content": "댓글과 조회수 검증", "password": "post12", "category": "관광지"})
        self.assertEqual(created.status_code, 201)
        post_id = created.json()["id"]

        viewed = self.client.get(f"/api/posts/{post_id}")
        self.assertEqual(viewed.status_code, 200)
        self.assertEqual(viewed.json()["views"], 1)

        review = self.client.post(f"/api/posts/{post_id}/reviews", json={"author": "서울여행자", "content": "도움이 되는 글이에요.", "password": "review12"})
        self.assertEqual(review.status_code, 201)
        review_id = review.json()["id"]
        self.addCleanup(lambda: self.client.request("DELETE", f"/api/reviews/{review_id}", json={"password": "review12"}))
        self.assertNotIn("password", review.json())

        self.assertEqual(self.client.post(f"/api/reviews/{review_id}/verify", json={"password": "wrong"}).status_code, 403)
        self.assertEqual(self.client.post(f"/api/reviews/{review_id}/verify", json={"password": "review12"}).status_code, 200)
        denied = self.client.put(f"/api/reviews/{review_id}", json={"author": "서울여행자", "content": "수정 리뷰", "password": "wrong"})
        self.assertEqual(denied.status_code, 403)
        updated = self.client.put(f"/api/reviews/{review_id}", json={"author": "서울여행자", "content": "수정 리뷰", "password": "review12"})
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["content"], "수정 리뷰")

        self.assertEqual(self.client.request("DELETE", f"/api/reviews/{review_id}", json={"password": "review12"}).status_code, 204)
        self.assertEqual(self.client.request("DELETE", f"/api/posts/{post_id}", json={"password": "post12"}).status_code, 204)

    @patch("app.main.openai_text", return_value=None)
    def test_course_password_update_and_delete(self, _):
        payload = {
            "title": "수정할 서울 코스", "description": "코스 수정 테스트", "password": "course12",
            "start_date": str(date.today() + timedelta(days=10)), "duration": 1,
            "places": [
                {"contentid": "test-place-1", "title": "첫 장소", "category": "관광지"},
                {"contentid": "test-place-2", "title": "둘째 장소", "category": "문화시설"},
            ],
        }
        created = self.client.post("/api/courses", json=payload)
        self.assertEqual(created.status_code, 201)
        course_id = created.json()["id"]
        self.addCleanup(lambda: self.client.request("DELETE", f"/api/courses/{course_id}", json={"password": "course12"}))

        initial_views = created.json()["views"]
        self.assertEqual(self.client.get(f"/api/courses/{course_id}").json()["views"], initial_views)
        self.assertEqual(self.client.get(f"/api/courses/{course_id}").json()["views"], initial_views)
        viewed = self.client.post(f"/api/courses/{course_id}/view")
        self.assertEqual(viewed.status_code, 200)
        self.assertEqual(viewed.json()["views"], initial_views + 1)

        self.assertEqual(self.client.post(f"/api/courses/{course_id}/verify", json={"password": "wrong"}).status_code, 403)
        self.assertEqual(self.client.post(f"/api/courses/{course_id}/verify", json={"password": "course12"}).status_code, 200)
        payload["title"] = "수정된 서울 코스"
        updated = self.client.put(f"/api/courses/{course_id}", json=payload)
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["title"], "수정된 서울 코스")
        self.assertEqual(self.client.request("DELETE", f"/api/courses/{course_id}", json={"password": "wrong"}).status_code, 403)
        self.assertEqual(self.client.request("DELETE", f"/api/courses/{course_id}", json={"password": "course12"}).status_code, 204)

    @patch("app.main.openai_text", return_value=None)
    def test_course_keeps_places_separated_by_date(self, _):
        first = date.today() + timedelta(days=6)
        second = first + timedelta(days=1)
        payload = {
            "title": "이틀 서울 코스", "description": "날짜별 코스 테스트", "password": "course12",
            "start_date": str(first), "duration": 2,
            "places": [],
            "daily_places": {
                str(first): [{"contentid": "day-1", "title": "첫날 장소", "category": "관광지"}],
                str(second): [{"contentid": "day-2", "title": "둘째 날 장소", "category": "문화시설"}],
            },
        }
        created = self.client.post("/api/courses", json=payload)
        self.assertEqual(created.status_code, 201)
        course_id = created.json()["id"]
        self.addCleanup(lambda: self.client.request("DELETE", f"/api/courses/{course_id}", json={"password": "course12"}))
        self.assertEqual(created.json()["daily_places"][str(first)][0]["title"], "첫날 장소")
        self.assertEqual(created.json()["daily_places"][str(second)][0]["title"], "둘째 날 장소")
        self.assertEqual(len(created.json()["places"]), 2)

        payload["duration"] = 6
        self.assertEqual(self.client.post("/api/courses", json=payload).status_code, 422)

    @patch("app.main.openai_text", return_value="자연 속에서 여유롭게 걷고 싶은 분에게 어울리는 코스예요. 서울의 산과 공원을 함께 즐기고 싶은 여행자에게 추천해요.")
    def test_ai_course_description(self, mocked_openai):
        payload = {
            "places": [
                {"contentid": "mountain-1", "title": "북한산", "category": "관광지", "addr1": "서울특별시 강북구"},
                {"contentid": "park-2", "title": "북서울꿈의숲", "category": "관광지", "addr1": "서울특별시 강북구"},
            ]
        }
        response = self.client.post("/api/ai/course-description", json=payload)
        self.assertEqual(response.status_code, 200)
        self.assertIn("자연", response.json()["description"])
        self.assertIn("북한산", mocked_openai.call_args.args[1])

    @patch("app.main.openai_text", return_value=None)
    def test_ai_course_description_has_no_fallback(self, _):
        payload = {
            "places": [
                {"contentid": "history-1", "title": "경복궁", "category": "관광지"},
                {"contentid": "history-2", "title": "서대문형무소역사관", "category": "문화시설"},
            ]
        }
        response = self.client.post("/api/ai/course-description", json=payload)
        self.assertEqual(response.status_code, 503)
        self.assertIn("직접 작성", response.json()["detail"])


if __name__ == "__main__":
    unittest.main()
