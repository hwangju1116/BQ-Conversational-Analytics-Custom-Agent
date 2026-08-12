# 📊 BigQuery Analytics Custom Agent (Google A2A & A2UI)

기업의 BigQuery 비즈니스 데이터(실적, 통계, 운영, 마스터, 고객 데이터 등)를 실시간 대화형으로 분석하고, **Google Gemini Enterprise**에 **A2UI 시각화 차트(VegaChart)**와 **데이터 표**를 함께 제공하는 Google A2A(Agent-to-Agent) 표준 기반 전문 분석 서비스입니다.

---

## 🏗️ 아키텍처 (Architecture)

```mermaid
flowchart LR
    User["Gemini Enterprise 웹 화면"] -->|"POST /v1/message:send\n(Google A2A v1.0)"| CloudRun["Cloud Run (FastAPI Server)\nserver.py"]
    CloudRun -->|"gRPC ChatRequest\n(Service Account ADC)"| DataAgent["Gemini Data Analytics API\n(Data Agent)"]
    DataAgent -->|"GoogleSQL Query & Dry-Run"| BQ[("BigQuery Dataset")]
    BQ -->|"Query Result Table"| DataAgent
    DataAgent -->|"AI 요약문 + 결과 데이터"| CloudRun
    CloudRun -->|"A2A Task (텍스트 요약 + A2UI VegaChart + 표)"| User
```

---

## ✨ 핵심 기능

1. **Google A2A 표준 프로토콜 완벽 지원**:
   * `POST /v1/message:send`, `POST /message:send`, `POST /` 등 Gemini Enterprise의 모든 호출 규격 지원
   * `GET /.well-known/agent.json`, `GET /extendedAgentCard` 에이전트 명세(Discovery) 제공
2. **A2UI v0.8 AI 지능형 시각화 차트 (VegaChart)**:
   * Gemini Flash AI 모델(`location="global"`)을 활용하여 질문 의도와 데이터에 맞는 **인터랙티브 꺾은선(Line), 막대(Bar), 도넛(Donut)** 등 최적의 차트를 동적으로 자동 생성
   * 턴마다 고유한 `surfaceId`를 동적 발급하여 이전 대화의 차트가 덮어씌워지지 않고 독립적으로 보존
3. **완전 관리형 Text-to-SQL 및 보안 가드레일**:
   * 자연어 질의 ➔ BigQuery 표준 SQL 변환 ➔ DML/DDL 차단 및 읽기 전용(`SELECT`) 검증 ➔ 자동 실행
4. **동적 세션 관리**:
   * 요청별 컨텍스트 ID를 기반으로 대화 세션을 생성/관리하여 세션 충돌 없는 멀티턴 대화 지원

---

## 📂 프로젝트 파일 구조

| 파일명 | 역할 및 설명 |
| :--- | :--- |
| **`.env.example`** | 환경 변수 설정 템플릿 파일 |
| **`config.py`** | `.env` 및 시스템 환경 변수를 로드하여 제공하는 중앙 설정 모듈 |
| **`agent.json`** | Google A2A 표준 에이전트 명세서 (Cloud Run 배포 시 최신 URL 자동 반영) |
| **`server.py`** | FastAPI 기반 A2A 게이트웨이 웹 서버 (질문 파싱, A2UI 차트 빌더, 응답 포맷팅) |
| **`client.py`** | Google Cloud Gemini Data Analytics API 연동 클라이언트 (동적 세션 관리, 스트리밍 파싱) |
| **`Dockerfile`** | Cloud Run 배포용 컨테이너 빌드 파일 |
| **`requirements.txt`** | Python 경량 필수 의존성 패키지 목록 (FastAPI, Uvicorn, Data Analytics SDK) |
| **`deploy.sh`** | Cloud Run 배포 및 `agent.json` 배포 URL 자동 생성 스크립트 |

---

## 🚀 빠른 시작 및 배포 가이드

### 1. 사전 요구사항 및 Google Cloud 인증
* **Google Cloud SDK (`gcloud`) 설치 및 계정 로그인**:
  ```bash
  # 1) gcloud CLI 계정 로그인 (브라우저 창이 열리며 계정 인증)
  gcloud auth login

  # 2) Application Default Credentials (ADC) 로그인 (로컬 실행 및 Google Cloud SDK/BigQuery 연동 권한)
  gcloud auth application-default login
  ```

* **환경 변수 파일 (`.env`) 설정**:
  ```bash
  # 템플릿 파일을 복사하여 .env 생성
  cp .env.example .env
  ```
  생성된 `.env` 파일에 대상 GCP 프로젝트 ID, 리전, 에이전트 ID 등을 입력합니다.

### 2. 로컬 실행 및 테스트
```bash
# 1) 가상환경 생성 및 패키지 설치
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 2) 로컬 FastAPI 서버 실행 (포트 8080)
uvicorn server:app --host 0.0.0.0 --port 8080 --reload
```

### 3. Google Cloud Run 배포
제공된 `deploy.sh` 스크립트를 실행하면 `.env` 파일의 설정을 자동으로 읽어 Cloud Run에 배포합니다:
```bash
chmod +x deploy.sh
./deploy.sh
```

또는 `gcloud` 명령어로 직접 배포:
```bash
gcloud builds submit --tag gcr.io/<PROJECT_ID>/<SERVICE_NAME>:latest

gcloud run deploy <SERVICE_NAME> \
  --image gcr.io/<PROJECT_ID>/<SERVICE_NAME>:latest \
  --region <REGION> \
  --platform managed \
  --allow-unauthenticated \
  --set-env-vars GCP_PROJECT_ID="<PROJECT_ID>",GCP_REGION="<REGION>",GCP_LOCATION="<LOCATION>",DATA_AGENT_ID="<DATA_AGENT_ID>",SERVICE_NAME="<SERVICE_NAME>"
```

---

## 🔗 Gemini Enterprise 연동 방법

1. **Gemini Enterprise 콘솔** 접속 (`Assistants` > `Agents` 메뉴)
2. `+ Add Agent` ➔ `Custom Agent (A2A)` 선택
3. `agent.json` 내용을 Agent Card에 복사 붙여넣기 (또는 배포된 Cloud Run URL 등록)

---

## ⚠️ 면책 조항 (Disclaimer)

> [!WARNING]
> 본 저장소의 코드는 **데모 및 테스트(PoC) 목적**으로 제공됩니다. 실제 운영(Production) 환경 적용 시 발생하는 모든 문제(보안, 장애, 비용 등)에 대해 작성자는 책임을 지지 않으며, 실운영 적용 전 반드시 자체적인 보안 및 기능 검증을 거쳐야 합니다.

