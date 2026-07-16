# LocalHub 프로젝트별 API 정리

> 조사 대상: `ChoiSunghyun`, `KoTaeHo-master`, `lsh`  
> 조사 기준: 2026-07-15 현재 저장소의 FastAPI 라우트와 프론트엔드 호출 코드

세 프로젝트 모두 백엔드는 FastAPI, 프론트엔드는 Vue 기반이다. 아래의 "프론트 사용"은 API가 백엔드에 존재하는지만이 아니라 현재 프론트엔드 코드에서 실제 호출하는지를 나타낸다.

## 1. ChoiSunghyun

- 백엔드 API 기준 경로: `/api`
- 프론트 기준 URL: `VITE_API_BASE_URL`에 `/api`까지 포함하고 각 함수에서는 `/posts`, `/locations` 같은 상대 경로를 덧붙인다.
- 예: `VITE_API_BASE_URL=https://example.com/api` + `/posts` -> `https://example.com/api/posts`

### 백엔드 및 프론트 사용 API

| Method | 최종 경로 | 요청 데이터 | 설명 | 프론트 사용 |
|---|---|---|---|---|
| GET | `/api/health` | 없음 | 서버 상태와 서비스명을 반환한다. | 미사용 |
| GET | `/api/locations/summary` | 없음 | 전체 장소 수와 카테고리별 장소 수를 반환한다. | 홈 |
| GET | `/api/locations` | Query: `category`, `q`, `page`, `size` | 로컬 관광 JSON에서 장소를 검색·필터링하고 페이지 단위로 반환한다. | 홈, 지역정보, 코스 플래너 |
| GET | `/api/posts` | Query: `q`, `category`, `page`, `size`, `sort` | 커뮤니티 게시글을 검색·분류하고 최신순 또는 인기순으로 조회한다. | 홈, 커뮤니티 |
| GET | `/api/posts/{post_id}` | Path: `post_id` | 게시글 상세를 반환하고 조회수를 1 증가시킨다. | 게시글 상세 |
| POST | `/api/posts` | Body: `title`, `content`, `password`, `category` | 익명 커뮤니티 게시글을 생성한다. | 게시글 작성 |
| PUT | `/api/posts/{post_id}` | Body: `title`, `content`, `password`, `category` | 비밀번호 확인 후 게시글을 수정한다. | 게시글 상세 |
| DELETE | `/api/posts/{post_id}` | Body: `password` | 비밀번호 확인 후 게시글을 삭제한다. 성공 시 `204`이다. | 게시글 상세 |
| GET | `/api/posts/{post_id}/reviews` | Path: `post_id` | 게시글 댓글 목록을 작성순으로 반환한다. | 게시글 상세 |
| POST | `/api/posts/{post_id}/reviews` | Body: `author`, `content`, `password` | 게시글에 댓글을 작성한다. | 게시글 상세 |
| PUT | `/api/reviews/{review_id}` | Body: `author`, `content`, `password` | 비밀번호 확인 후 댓글을 수정한다. | 게시글 상세 |
| POST | `/api/reviews/{review_id}/verify` | Body: `password` | 댓글 수정 전에 비밀번호가 맞는지 검사한다. | 게시글 상세 |
| DELETE | `/api/reviews/{review_id}` | Body: `password` | 비밀번호 확인 후 댓글을 삭제한다. 성공 시 `204`이다. | 게시글 상세 |
| GET | `/api/courses` | Query: `upcoming` | 코스를 조회한다. `upcoming=true`이면 오늘 이후 코스를 날짜순으로, 아니면 인기순으로 최대 50개 반환한다. | 홈, 여행하기 |
| GET | `/api/courses/{course_id}` | Path: `course_id` | 코스 상세를 반환하고 조회수를 1 증가시킨다. | 코스 수정 진입 |
| POST | `/api/courses/{course_id}/verify` | Body: `password` | 코스 수정 전에 비밀번호가 맞는지 검사한다. | 여행하기 |
| POST | `/api/courses` | Body: `title`, `description`, `password`, `start_date`, `duration=1`, `places` | 2~20개 장소로 당일 코스를 저장하고 AI 또는 로컬 규칙으로 코스 평가를 생성한다. | 코스 플래너 |
| PUT | `/api/courses/{course_id}` | 생성 API와 동일한 Body | 비밀번호 확인 후 코스와 평가를 갱신한다. | 코스 플래너 |
| DELETE | `/api/courses/{course_id}` | Body: `password` | 비밀번호 확인 후 코스를 삭제한다. 성공 시 `204`이다. | 여행하기 |
| GET | `/api/weather` | Query: `start_date`, `end_date` | 시작일부터 시작일 포함 최대 5일간 서울 날씨를 반환한다. 기상청 연동 실패 또는 키 미설정 시 예시 데이터를 반환한다. | 코스 플래너 |
| GET | `/api/crowd` | Query: `area` | 서울시 실시간 인구 데이터에서 지역 혼잡도를 조회한다. | 현재 코드에서는 미사용 |
| POST | `/api/chat` | Body: `message` | 로컬 장소·게시글을 검색하고, 설정 시 OpenAI가 검색 결과에 근거한 답변을 생성한다. | 챗봇 |

`places`의 각 항목은 `contentid`, `title`, `category`, `addr1`, `firstimage`, `mapx`, `mapy`를 가진다. API 공통 응답 오류는 FastAPI의 `detail` 값을 프론트에서 사용자 메시지로 표시한다.

### 외부 API 및 서비스

| 사용 위치 | 외부 API/서비스 | 용도 | 설정 |
|---|---|---|---|
| 백엔드 | OpenAI Responses API (`POST /v1/responses`) | 코스 평가와 챗봇 답변 생성. 실패 시 로컬 결과로 대체한다. | `OPENAI_API_KEY`, `OPENAI_MODEL` |
| 백엔드 | 기상청 단기예보 조회서비스 | 서울 격자 `(60, 127)`의 3일 예보 조회 | `KMA_SERVICE_KEY` |
| 백엔드 | 서울 열린데이터광장 `citydata_ppltn` | 지역별 실시간 인구·혼잡도 조회 | `SEOUL_API_KEY` |
| 프론트 | OpenStreetMap 타일 + Leaflet | 코스 플래너 지도 표시 | 별도 키 없음 |

한국관광공사 TourAPI 데이터는 실행 중 외부 API로 조회하지 않고 저장소의 서울 관광 JSON 7종을 로컬에서 읽는다.

## 2. KoTaeHo-master

- 백엔드 API 기준 경로: `/api`
- 프론트 기준 URL: `VITE_API_BASE_URL`이며 기본값은 `http://localhost:8000/api`이다.

### 백엔드 및 프론트 사용 API

| Method | 최종 경로 | 요청 데이터 | 설명 | 프론트 사용 |
|---|---|---|---|---|
| GET | `/api/health` | 없음 | 서버 상태, 적재된 장소 수, 서버 시각을 반환한다. | 미사용 |
| GET | `/api/regions` | 없음 | 서울 권역별 자치구, 소개 문구, 장소 수를 반환한다. | 탐색 지도 |
| GET | `/api/map/explore` | Query: `level`, `south`, `west`, `north`, `east`, `q`, `category` | 지도 줌과 경계에 따라 권역·자치구·동네 집계 또는 개별 장소 마커를 반환한다. | 탐색 지도 |
| GET | `/api/categories` | Query: `region` | 전체 또는 선택 권역의 카테고리별 장소 수를 반환한다. | 탐색 지도 |
| GET | `/api/places` | Query: `q`, `category`, `region`, `exclude_category`, `page`, `limit` | 장소 검색, 필터링, 페이지네이션을 제공한다. | 현재 코드에서는 직접 미사용 |
| GET | `/api/places/{place_id}` | Path: `place_id` | 장소 상세와 등록된 리뷰를 반환한다. | 장소 상세 |
| GET | `/api/places/{place_id}/context` | Path: `place_id` | 장소 좌표의 날씨와 장소명에 대응하는 실시간 혼잡도를 반환한다. | 장소·게시글 상세, AI 평가 내부 |
| POST | `/api/places/{place_id}/reviews` | Body: `nickname`, `rating`(1~5), `body` | 장소 리뷰를 등록한다. | 장소 상세 |
| GET | `/api/recommendations` | Query: `limit`, `q`, `category`, `region`, `area` | 리뷰 평점·리뷰 수·콘텐츠 품질을 기준으로 장소 추천 순위를 반환한다. | 홈, 탐색 지도 |
| GET | `/api/posts` | Query: `sort` (`popular` 또는 최신순 값) | 사용자가 공유한 여행 코스 게시글을 인기순 또는 최신순으로 반환한다. | 홈, 커뮤니티 |
| POST | `/api/posts` | Body: `title`, `description`, `nickname`, `password`, `stops` | 2~20개의 장소와 체류시간·메모를 포함한 여행 코스를 공유한다. | 코스 서랍 |
| GET | `/api/posts/{post_id}` | Path: `post_id` | 코스 게시글 상세를 반환하고 조회수를 1 증가시킨다. | 게시글 상세 |
| PUT | `/api/posts/{post_id}` | 생성 API와 동일한 Body | 해시된 비밀번호를 확인한 뒤 코스 게시글과 경유지를 수정한다. | 코스 서랍 |
| DELETE | `/api/posts/{post_id}` | Body: `password` | 비밀번호 확인 후 코스 게시글을 삭제한다. | 게시글 상세 |
| POST | `/api/ai/evaluate` | Body: `stops`, `travel_date`, `preference` | 코스의 거리·테마·체류시간·날씨·혼잡도를 평가하고 순서 개선안을 반환한다. | AI 코스 평가 |
| POST | `/api/chat` | Body: `message` | 메시지에서 검색어를 추출해 최대 4개 장소와 안내 답변을 반환한다. | 챗봇 |

`stops`의 각 항목은 `place_id`, `note`, `stay_minutes`를 가진다. 수정·삭제용 비밀번호는 PBKDF2 기반 해시로 저장된다.

### 외부 API 및 서비스

| 사용 위치 | 외부 API/서비스 | 용도 | 설정 |
|---|---|---|---|
| 프론트 | Kakao Maps JavaScript SDK (`libraries=clusterer`) | 실제 지도, 마커 및 클러스터 표시 | `VITE_KAKAO_MAP_KEY` |
| 백엔드 | Open-Meteo Forecast API | 장소 좌표의 현재 날씨와 3일 예보 조회 | API 키 없음 |
| 백엔드 | 서울 열린데이터광장 `citydata_ppltn` | 지원 장소의 실시간 인구·혼잡도 조회 | `SEOUL_OPEN_DATA_KEY` |
| 백엔드 | OpenAI Responses API (`POST /v1/responses`) | 코스 AI 평가 생성. 키가 없거나 실패하면 로컬 평가를 반환한다. | `OPENAI_API_KEY`, `OPENAI_MODEL` |

챗봇은 OpenAI를 호출하지 않고 로컬 DB 검색 결과를 반환한다. 관광 장소 원본은 로컬 TourAPI JSON에서 초기 적재한다.

## 3. lsh

- 백엔드 API 기준 경로: `/api`
- Vue 프론트 기준 URL: `VITE_API_BASE_URL`이며 기본값은 `http://localhost:8000`이다. 호출 함수가 `/api/...` 전체 경로를 덧붙인다.
- 저장소에는 Vue 앱 외에 독립 HTML용 `frontend/api.js`, `frontend/map/map-api.js`, `frontend/shared/chat-widget.js` 어댑터도 있다.

### 백엔드 및 프론트 사용 API

| Method | 최종 경로 | 요청 데이터 | 설명 | 프론트 사용 |
|---|---|---|---|---|
| GET | `/` | 없음 | 서비스명, Swagger 문서 경로(`/docs`), 상태 확인 경로를 안내한다. | 미사용 |
| GET | `/api/health` | 없음 | 서버 상태를 반환한다. | 미사용 |
| GET | `/api/features` | 없음 | OpenAI·서울시 API 키 설정 여부를 반환한다. | 독립 HTML 챗봇 위젯 |
| GET | `/api/locations` | Query: `search`, `category`, `content_type`, `page`, `size` | 장소를 검색·분류하고 페이지 단위로 반환한다. | 홈, 장소 목록, 글 작성, 상세, 코스 상세 |
| GET | `/api/locations/{location_id}` | Path: `location_id` | 장소 상세를 반환한다. | 장소 상세, 글 작성 |
| GET | `/api/locations/{location_id}/crowd` | Path: `location_id` | 장소명과 정확히 일치하는 서울시 실시간 혼잡도를 조회하고 5분간 캐시한다. | 장소 상세, 지도 |
| GET | `/api/map/locations` | Query: `content_type` (`12`, `14`, `15`, `25`, `28`, `32`, `38`) | 선택한 TourAPI 콘텐츠 유형의 좌표 보유 장소를 지도용 형식으로 반환한다. | 지도 |
| GET | `/api/map/search` | Query: `query`, `limit` | 장소명 부분 일치 검색 결과를 지도용 형식으로 반환한다. | 지도 |
| GET | `/api/posts` | Query: `search`, `search_field`, `category`, `location_id`, `sort`, `page`, `size` | 커뮤니티 게시글을 검색·필터링·정렬해 반환한다. | 커뮤니티, 장소 상세 |
| GET | `/api/posts/{post_id}` | Path: `post_id` | 게시글 상세를 반환한다. 조회수는 별도 API로 처리한다. | 게시글 상세·수정 |
| POST | `/api/posts` | Body: `category`, `nickname`, `title`, `content`, `password`, `location_id?` | 선택적으로 장소를 연결한 커뮤니티 게시글을 생성한다. | 글 작성 |
| POST | `/api/posts/{post_id}/view` | Path: `post_id` | 게시글 조회수를 1 증가시키고 현재 조회수를 반환한다. | 게시글 상세 |
| PUT | `/api/posts/{post_id}` | 생성 API와 동일한 Body | 비밀번호 확인 후 게시글을 수정한다. | 글 수정 |
| DELETE | `/api/posts/{post_id}` | Body: `password` | 비밀번호 확인 후 게시글을 삭제한다. 성공 시 `204`이다. | 게시글 상세 |
| GET | `/api/courses` | Query: `sort` (`latest`, `popular`), `page`, `size` | 저장된 여행 코스 목록을 정렬·페이지네이션해 반환한다. | 코스 목록 |
| GET | `/api/courses/{course_id}` | Path: `course_id` | 장소 상세 목록을 포함한 코스를 반환한다. | 코스 상세 |
| POST | `/api/courses` | Body: `title`, `description`, `password`, `location_ids` | 2개 이상의 장소로 코스를 생성한다. | 지도 여행 바구니 |
| POST | `/api/courses/{course_id}/view` | Path: `course_id` | 코스 조회수를 1 증가시키고 현재 조회수를 반환한다. | 코스 상세 |
| PUT | `/api/courses/{course_id}` | 생성 API와 동일한 Body | 비밀번호 확인 후 코스와 장소 순서를 수정한다. | 코스 상세 |
| DELETE | `/api/courses/{course_id}` | Body: `password` | 비밀번호 확인 후 코스를 삭제한다. 성공 시 `204`이다. | 코스 상세 |
| POST | `/api/chat` | Body: `message`, `history`(최대 20개) | 로컬 장소·코스·게시글을 문맥으로 구성하고 OpenAI 챗봇 답변과 참조 목록을 반환한다. | Vue 챗봇, 독립 HTML 위젯 |
| POST | `/api/ai/travel-basket-feedback` | Body: `location_ids`, `request?`, `weather` | 여행 바구니의 현재 순서와 추천 순서를 거리로 비교하고 AI 피드백을 반환한다. | 지도 여행 바구니 |
| GET | `/api/weather/seoul` | Query: `start_date`, `end_date` | 최대 10일 범위의 서울 단기·중기예보를 합쳐 반환한다. | 지도 여행 일정 |

`search_field`는 `all`, `title`, `content`, `nickname` 중 하나이고 게시글 `sort`는 `latest` 또는 `views`이다. 게시글과 코스의 수정 비밀번호는 이 프로젝트 명세상 평문으로 DB에 저장되지만 API 응답에는 포함되지 않는다.

### 외부 API 및 서비스

| 사용 위치 | 외부 API/서비스 | 용도 | 설정 |
|---|---|---|---|
| 백엔드 | OpenAI Responses API (공식 Python SDK) | 챗봇 답변과 여행 바구니 피드백 생성 | `OPENAI_API_KEY`, `OPENAI_MODEL` |
| 백엔드 | 기상청 단기예보·중기육상예보·중기기온조회 | 서울의 최대 10일 날씨 구성 | `KMA_SERVICE_KEY` 또는 단기·중기별 키 |
| 백엔드 | 서울 실시간 도시데이터 | 장소별 실시간 인구·혼잡도 조회 및 캐시 | 공개 HTTPS 조회를 우선 사용하고, 설정 시 `SEOUL_API_KEY` 기반 공식 API를 대체 경로로 사용 |
| 프론트 | OpenStreetMap 타일·링크 + Leaflet | 지도 표시와 외부 위치 링크 | 별도 키 없음 |

관광 장소는 저장소의 서울 TourAPI JSON을 SQLite에 초기 적재하며, 실행 중 한국관광공사 API를 직접 호출하지 않는다.

## 4. 프로젝트 간 핵심 차이

| 항목 | ChoiSunghyun | KoTaeHo-master | lsh |
|---|---|---|---|
| 장소 API 이름 | `/locations` | `/places`, `/map/explore` | `/locations`, `/map/locations` |
| 커뮤니티 성격 | 일반 게시글 + 댓글 | 여행 코스 공유 게시글 | 일반 게시글 + 장소 연결 |
| 별도 코스 리소스 | `/courses` | 없음 (`/posts`가 코스 역할) | `/courses` |
| 지도 | Leaflet + OSM | Kakao Maps SDK | Leaflet + OSM |
| 날씨 | 기상청 3일, fallback 제공 | Open-Meteo 3일 | 기상청 단기·중기 최대 10일 |
| AI | 코스 저장 평가 + 챗봇 | 코스 평가만 OpenAI, 챗봇은 로컬 검색 | 여행 바구니 피드백 + 챗봇 |
| 조회수 처리 | 상세 GET에서 증가 | 상세 GET에서 증가 | 별도 `/view` POST |
| 프론트 Base URL 형태 | `/api` 포함 | `/api` 포함 | origin만 포함 |
