# 축의금 정리 v2 초기 골격

v1 기능을 이벤트별로 독립 실행할 수 있게 만들기 위한 Flask/Jinja 기반 초기 구조입니다.

## 방향

- 시스템 관리자만 이벤트 생성/관리
- 입력자는 이벤트별 입력 PIN + 입력자 이름으로 입장
- 입력자는 해당 이벤트 안에서 v1 수준 기능 사용
- 여러 이벤트가 같은 서버/DB 안에서 `event_id`로 완전 분리
- 봉투번호는 사용자가 직접 입력하고, 서버는 중복을 방지
- 저장 성공 후 각 기기에서 봉투번호 +1을 제안

## 주요 테이블

- `admin_users`: 시스템 관리자 계정
- `events`: 이벤트 정보, 이벤트 코드, 입력 PIN, 구분 라벨
- `gifts`: 축의금 내역
- `relationship_categories`: 이벤트별 사용자 관계
- `audit_logs`: 입력/수정/삭제/이벤트 변경 로그

## 로컬 실행

Windows PowerShell 기준:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

copy .env.example .env

flask --app app db upgrade
flask --app app create-admin --username admin

python app.py
```

관리자 화면:

```text
http://127.0.0.1:5000/admin/login
```

## 배포 방향

초기 후보:

- App: Vercel 또는 Flask 실행 가능 플랫폼
- DB: Neon Postgres

`DATABASE_URL`에 Postgres URL을 설정하면 됩니다. `postgres://` 또는
`postgresql://` 형식은 앱 설정에서 `postgresql+psycopg://` 형식으로
보정됩니다.

예시:

```env
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST/DBNAME?sslmode=require
```

## DB 마이그레이션

신규 개발/배포 흐름은 Flask-Migrate 기준입니다.

```powershell
flask --app app db upgrade
```

모델 변경 후에는 다음 순서로 migration을 생성하고 적용합니다.

```powershell
flask --app app db migrate -m "describe change"
flask --app app db upgrade
```

초기 개발용 `flask --app app init-db` 명령은 남겨두었지만, 새 환경에서는
`flask db upgrade`를 우선 사용하세요.

## 현재 범위

이 압축본은 완성 앱이 아니라 v2 초기 골격입니다.

들어간 것:

- 관리자 로그인
- 이벤트 생성/수정/보관
- 이벤트별 입력 PIN 로그인
- 이벤트별 입력/내역/수정/삭제/통계/엑셀 기본 구조
- 이벤트별 데이터 분리
- 감사 로그 기본 구조
- 모바일 기본 + 태블릿 2열 대응 CSS 초안

추가 예정:

- 관리자 화면 정리
- 태블릿/PC 레이아웃 대응
- 더 강한 삭제 보관/복구 정책
- 테스트 코드
- 배포 설정 세부화
