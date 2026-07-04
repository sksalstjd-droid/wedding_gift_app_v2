# Wedding Gift Manager v2

## 개요

Wedding Gift Manager v2는 결혼식이나 행사 당일 축의금 입력과 사후 정리를 돕는 Flask 기반 웹앱입니다.

현장에서는 모바일 입력 화면으로 빠르게 봉투 내역을 기록하고, 운영자는 관리자 화면에서 이벤트 생성, 설정, 통계, 로그, 마감 상태를 관리합니다. 장기 SaaS보다는 특정 행사 단위로 짧게 운영하는 도구를 목표로 합니다.

## 주요 기능

- 다중 이벤트 관리
- 이벤트 코드 기반 사용자 접근
- 이벤트별 입력 PIN
- 관리자 로그인
- 모바일 축의금 빠른 입력
- 신부측/신랑측 봉투번호 관리
- 봉투번호 중복 방지
- 관계 선택, 추가, 삭제
- 사용 중인 관계 삭제 시 기존 내역 미분류 처리
- 내역 검색, 필터, 정렬
- 내역 수정 및 삭제
- 입력자 통계와 관리자 통계
- 관리자 활동 로그
- 엑셀 다운로드
- 입력 마감 및 마감 해제
- 삭제 내역 soft delete
- Flask-Limiter 기반 관리자 로그인 / 이벤트 PIN 시도 제한

## 기술 스택

- Python
- Flask
- Flask-SQLAlchemy
- Flask-Migrate / Alembic
- PostgreSQL 또는 SQLite
- Jinja2
- HTML / CSS / Vanilla JS
- openpyxl
- Flask-Limiter
- gunicorn

## 로컬 개발 실행

Windows PowerShell 기준:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

copy .env.example .env

flask --app app db upgrade
flask --app app create-admin --username admin

flask --app app run
```

관리자 화면:

```text
http://127.0.0.1:5000/admin/login
```

## 환경변수

`.env.example`을 복사해 `.env`를 만들고 환경에 맞게 수정합니다.

| 이름 | 설명 |
| --- | --- |
| `APP_ENV` | 기본값은 `development`입니다. `production` 또는 `prod`이면 운영 모드로 동작합니다. |
| `SECRET_KEY` | Flask 세션 서명에 사용합니다. 운영 모드에서는 반드시 강한 값으로 설정해야 합니다. |
| `DATABASE_URL` | DB 연결 문자열입니다. 로컬 개발에서는 비워두면 SQLite fallback을 사용할 수 있지만, 운영 모드에서는 필수입니다. |
| `SESSION_COOKIE_SECURE` | HTTPS 환경에서 세션 쿠키를 secure로 보낼지 설정합니다. 운영 모드 기본값은 `true`입니다. |
| `ENABLE_PROXY_FIX` | Render/Railway 등 reverse proxy 뒤에서 실제 IP/HTTPS 정보를 신뢰해야 할 때만 `true`로 설정합니다. |
| `PROXY_FIX_X_FOR` | ProxyFix의 `x_for` 값입니다. 기본값은 `1`입니다. |
| `PROXY_FIX_X_PROTO` | ProxyFix의 `x_proto` 값입니다. 기본값은 `1`입니다. |
| `PROXY_FIX_X_HOST` | ProxyFix의 `x_host` 값입니다. 기본값은 `1`입니다. |
| `RATELIMIT_STORAGE_URI` | Flask-Limiter 저장소입니다. 기본값은 `memory://`입니다. |
| `RATELIMIT_HEADERS_ENABLED` | rate limit 관련 응답 헤더 표시 여부입니다. 기본값은 `true`입니다. |
| `AUTO_CREATE_TABLES` | 초기 개발용 보조 옵션입니다. 신규 환경에서는 migration 사용을 우선합니다. |
| `FLASK_DEBUG` | Flask 개발 서버 디버그 설정입니다. 운영에서는 사용하지 않습니다. |

운영용 `SECRET_KEY` 생성 예:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

PostgreSQL 예:

```env
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST/DBNAME?sslmode=require
```

`postgres://` 또는 `postgresql://` 형식은 앱 설정에서 `postgresql+psycopg://` 형식으로 보정합니다.

## DB 마이그레이션

이 프로젝트는 Flask-Migrate를 기준으로 DB 스키마를 관리합니다.

새 환경이나 배포 환경에서는 다음 명령으로 migration을 적용합니다.

```powershell
flask --app app db upgrade
```

모델 변경 후 migration을 만들 때는 다음 순서로 진행합니다.

```powershell
flask --app app db migrate -m "describe change"
flask --app app db upgrade
```

`flask --app app init-db` 명령은 초기 개발용 보조 명령으로 남아 있습니다. 새 환경에서는 `db upgrade`를 우선 사용하세요.

## 관리자 계정 생성

관리자 기본 계정과 비밀번호는 코드에 들어 있지 않습니다. 배포 후 직접 관리자 계정을 생성해야 합니다.

```powershell
flask --app app create-admin --username admin
```

명령을 실행하면 비밀번호를 입력하고 확인합니다. 운영 환경에서는 강한 비밀번호를 사용하세요.

## 운영 배포 메모

운영 배포 전 최소 확인 항목:

1. `APP_ENV=production` 설정
2. 강한 `SECRET_KEY` 설정
3. 운영 DB `DATABASE_URL` 설정
4. `flask --app app db upgrade` 실행
5. `flask --app app create-admin --username ...` 실행
6. HTTPS 환경에서 `SESSION_COOKIE_SECURE=true` 확인
7. reverse proxy 환경이면 `ENABLE_PROXY_FIX=true` 필요 여부 확인
8. 관리자 로그인과 이벤트 PIN 시도 제한 동작 확인

운영 DB는 PostgreSQL 사용을 권장합니다. Render/Railway 같은 플랫폼에서는 sleep/cold start, persistent storage, migration 실행 방식을 별도로 확인하세요.

## Rate limit / 보안 메모

Flask-Limiter로 로그인 시도 횟수를 제한합니다.

- 관리자 로그인 POST: `5 per minute;20 per hour`
- 이벤트 PIN 로그인 POST: `10 per minute;50 per hour`
- 로그인 화면 GET 요청은 제한하지 않습니다.
- 제한 초과 시 `시도 횟수가 많습니다. 잠시 후 다시 시도해 주세요.` 안내를 표시합니다.

기본 저장소는 `memory://`입니다. 단일 인스턴스의 단기 운영에는 간단히 사용할 수 있지만, 장기 운영이나 멀티 인스턴스 환경에서는 Redis 같은 외부 저장소를 권장합니다.

Redis로 전환할 때는 `RATELIMIT_STORAGE_URI`를 `redis://...` 형태로 바꾸는 방향을 사용합니다. 현재 requirements에는 Redis용 추가 의존성이 포함되어 있지 않으므로, Redis 사용 시 필요한 의존성을 별도로 확인해야 합니다.

## 데이터 규칙

- 봉투번호는 DB id와 별개입니다.
- 봉투번호 중복 기준은 `event_id + side + envelope_no`입니다.
- 신부측 `#1`과 신랑측 `#1`은 동시에 사용할 수 있습니다.
- 삭제된 내역은 soft delete 처리합니다.
- 삭제된 내역은 목록, 검색, 통계, 엑셀, 중복검사에서 제외합니다.
- `미분류`는 화면 표시 문구입니다. `Gift.relation`에 `"미분류"` 문자열을 저장하지 않습니다.
- 관계 삭제 시 기존 내역은 관계 없음 상태로 바뀌며, 화면에서는 `미분류`로 표시합니다.
- 입력 화면 봉투번호 추천은 기기별 마지막 저장 번호 흐름을 우선합니다.
- 봉투번호 중복은 서버 저장 시 최종 차단합니다.

## 이미지 / 아이콘 출처

- Diamond ring icon designed by [Umeicon](https://www.flaticon.com/authors/umeicon) from [Flaticon](https://www.flaticon.com/).
