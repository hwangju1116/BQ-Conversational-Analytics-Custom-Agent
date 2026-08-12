#!/bin/bash
set -e

# ==============================================================================
# Cloud Run 배포 스크립트
# .env 파일에서 계정 및 프로젝트 설정을 자동으로 로드합니다.
# ==============================================================================

# 스크립트가 위치한 디렉토리 기준 .env 경로 확인
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="$SCRIPT_DIR/.env"

if [ -f "$ENV_FILE" ]; then
  echo "[*] .env 설정을 로드합니다: $ENV_FILE"
  # 주석(#)과 빈 줄을 제외하고 환경 변수 export
  set -a
  source "$ENV_FILE"
  set +a
else
  echo "[!] .env 파일이 없습니다. 시스템 환경 변수를 확인합니다."
fi

# 필수 환경 변수 매핑
PROJECT_ID="$GCP_PROJECT_ID"
REGION="$GCP_REGION"
LOCATION="$GCP_LOCATION"
AGENT_ID="$DATA_AGENT_ID"
SERVICE="$SERVICE_NAME"

# 필수 환경 변수 검증
if [ -z "$PROJECT_ID" ] || [ -z "$REGION" ] || [ -z "$LOCATION" ] || [ -z "$AGENT_ID" ] || [ -z "$SERVICE" ]; then
  echo "[❌ 오류] 필수 환경 변수가 누락되었습니다."
  echo "         .env 파일 또는 시스템 환경 변수에 아래 항목들이 모두 설정되어 있는지 확인해주세요:"
  echo "         - GCP_PROJECT_ID : '${PROJECT_ID:-<미설정>}'"
  echo "         - GCP_REGION     : '${REGION:-<미설정>}'"
  echo "         - GCP_LOCATION   : '${LOCATION:-<미설정>}'"
  echo "         - DATA_AGENT_ID  : '${AGENT_ID:-<미설정>}'"
  echo "         - SERVICE_NAME   : '${SERVICE:-<미설정>}'"
  echo ""
  echo "         (참고: cp .env.example .env 후 설정을 입력하세요)"
  exit 1
fi

echo "=================================================="
echo "🚀 GCP Cloud Run 배포 시작: $SERVICE"
echo "Project: $PROJECT_ID | Region: $REGION | Location: $LOCATION | Agent: $AGENT_ID"
echo "=================================================="

# 1. 대상 프로젝트 설정
echo "[*] gcloud 활성 프로젝트 설정: $PROJECT_ID"
gcloud config set project "$PROJECT_ID"

# 2. Cloud Run, Cloud Build, Vertex AI API 활성화
echo "[*] 필수 API 활성화 중 (Cloud Run, Cloud Build, Vertex AI)..."
gcloud services enable run.googleapis.com cloudbuild.googleapis.com aiplatform.googleapis.com

# 3. Cloud Run 배포 실행 (소스 코드 직접 빌드 및 배포)
echo "[*] Cloud Run 서비스 배포 중..."
gcloud run deploy "$SERVICE" \
  --source "$SCRIPT_DIR" \
  --region "$REGION" \
  --platform managed \
  --allow-unauthenticated \
  --set-env-vars GCP_PROJECT_ID="$PROJECT_ID",GCP_LOCATION="$LOCATION",DATA_AGENT_ID="$AGENT_ID",GCP_REGION="$REGION",SERVICE_NAME="$SERVICE"

# 4. 배포 완료 후 Cloud Run URL 조회 및 agent.json 자동 생성/갱신
echo "[*] Cloud Run 배포 URL 확인 및 agent.json 갱신 중..."
SERVICE_URL=$(gcloud run services describe "$SERVICE" --region "$REGION" --format='value(status.url)' 2>/dev/null || true)

if [ -n "$SERVICE_URL" ]; then
  python3 -c "
import json, os
target_path = os.path.join('$SCRIPT_DIR', 'agent.json')
try:
    with open(target_path, 'r', encoding='utf-8') as f:
        card = json.load(f)
    card['url'] = '$SERVICE_URL'
    with open(target_path, 'w', encoding='utf-8') as f:
        json.dump(card, f, ensure_ascii=False, indent=2)
    print(f'[*] agent.json 파일이 최신 Cloud Run URL로 갱신되었습니다: $SERVICE_URL')
except Exception as e:
    print('[!] agent.json 갱신 중 오류:', e)
"
fi

echo "=================================================="
echo "🎉 배포가 완료되었습니다!"
echo "📍 Cloud Run URL: $SERVICE_URL"
echo "📄 Gemini Enterprise 등록용 명세서: $SCRIPT_DIR/agent.json"
echo "=================================================="
