# LocalHub Seoul Backend

서울 공공 관광데이터, 장소 리뷰, 코스, 커뮤니티, 날씨 및 AI 연동을 제공하는 FastAPI 백엔드입니다. 프런트엔드는 별도 `frontend` 저장소로 운영합니다.

## 로컬 실행

Python 3.11 이상을 권장합니다.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload
```

- API: `http://localhost:8000`
- API 문서: `http://localhost:8000/docs`
- 상태 확인: `http://localhost:8000/api/health`

## 데이터와 DB

- `data/`: 한국관광공사 서울 관광 JSON 7종
- `localhub.db`: 장소, 합성 샘플 리뷰, 코스 및 커뮤니티 데이터가 담긴 SQLite DB
- `app/data_service.py`: `data/`의 JSON을 UTF-8로 읽어 장소 검색에 사용

장소 리뷰 샘플을 다시 만들려면 서버를 중지한 뒤 실행합니다.

```powershell
.\.venv\Scripts\python.exe scripts\seed_location_reviews.py
```

스크립트는 실행 전 `localhub.before-location-review-seed.*.db` 백업을 만들고, 이 시드가 생성한 합성 리뷰만 교체합니다. 백업 DB는 Git에서 제외됩니다.

## 환경변수

설정 가능한 변수는 `.env.example`을 참고합니다. 실제 키가 들어 있는 `.env`는 Git에서 제외됩니다.

- `OPENAI_API_KEY`, `OPENAI_MODEL`
- `KMA_SERVICE_KEY`, `KMA_SHORT_SERVICE_KEY`, `KMA_MID_SERVICE_KEY`
- `SEOUL_API_KEY`
- `FRONTEND_ORIGINS`
- `DATABASE_URL`
- `DATA_DIR`: 기본값 `data`

## 테스트

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

## Render 배포

저장소 루트의 `render.yaml`을 Blueprint로 사용합니다. `FRONTEND_ORIGINS` 등 `sync: false` 환경변수는 Render 대시보드에서 입력해야 합니다. SQLite를 실제 운영 데이터 저장소로 사용할 경우 persistent disk 또는 관리형 DB 전환을 권장합니다.

## 문서

- `docs/API_정리.md`: API 및 외부 데이터 연동 정리
- `docs/기능_명세서.md`: 전체 서비스 기능과 데이터 명세
- `docs/WBS.md`: 작업 분해 및 진행 상태
