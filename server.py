"""
Retail BigQuery A2A Server for Google Gemini Enterprise
Supports all Google A2A protocol specifications + A2UI VegaChart Visualizations
"""

import json
import logging
import os
import uuid
from typing import Any, Dict, List, Optional, Tuple

import config
from client import CustomRetailAnalyticsClient
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from google import genai
from google.genai import types
from pydantic import BaseModel

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("bq-a2a-server")

app = FastAPI(
    title="BigQuery Analytics A2A Agent",
    description="Google Gemini Enterprise A2A Protocol Compliant BigQuery Analytics Agent with A2UI Charts",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

client = CustomRetailAnalyticsClient(
    project_id=config.GCP_PROJECT_ID,
    location=config.GCP_LOCATION,
    agent_id=config.DATA_AGENT_ID,
)

# ==============================================================================
# 1. Discovery & Well-Known Endpoints
# ==============================================================================
@app.get("/.well-known/agent.json")
@app.get("/agent-card.json")
@app.get("/extendedAgentCard")
def serve_agent_card(request: Request):
    try:
        with open("agent.json", "r", encoding="utf-8") as f:
            card = json.load(f)
    except Exception as e:
        logger.error(f"Failed to read agent.json: {e}")
        return {"name": "BigQuery Analytics Custom Agent", "status": "active"}

    # Dynamic base URL resolution (supports Cloud Run & custom domains)
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    host = request.headers.get("x-forwarded-host", request.headers.get("host", request.url.netloc))
    base_url = f"{proto}://{host}".rstrip("/")

    if isinstance(card, dict):
        card["url"] = base_url

    return card


@app.get("/health")
@app.get("/")
def health_check():
    return {"status": "ok", "service": "BigQuery Analytics A2A Agent", "version": "1.0.0"}


@app.get("/v1/message:send")
@app.get("/message:send")
def handle_a2a_send_message_get():
    return {"status": "ok", "endpoint": "A2A Message Send Endpoint (POST to send message)"}


# ==============================================================================
# 2. Helpers & A2UI VegaChart Builder
# ==============================================================================
def format_result_as_markdown(raw_result: dict) -> str:
    summary = raw_result.get("summary", "").strip()
    table_data = raw_result.get("table", {})

    output_lines = []
    if summary:
        output_lines.append(summary)

    if table_data and table_data.get("rows"):
        cols = table_data.get("columns", [])
        rows = table_data.get("rows", [])

        if cols and rows:
            output_lines.append("\n\n### 📊 데이터 상세 표")
            output_lines.append("| " + " | ".join(cols) + " |")
            output_lines.append("| " + " | ".join(["---"] * len(cols)) + " |")
            for r in rows:
                row_vals = [str(r.get(c, "")) for c in cols]
                output_lines.append("| " + " | ".join(row_vals) + " |")

    return "\n".join(output_lines) if output_lines else "분석 결과가 없습니다."


# ==============================================================================
# 2. Helpers & AI-Powered Dynamic VegaChart Generator (Gemini Flash)
# ==============================================================================
_genai_client = None


def get_genai_client() -> Optional[genai.Client]:
    """Returns a GenAI client connected to Vertex AI with location fixed to 'global'."""
    global _genai_client
    if _genai_client is None:
        try:
            _genai_client = genai.Client(
                vertexai=True,
                project=config.GCP_PROJECT_ID or None,
                location="global",  # Explicitly fixed to 'global'
            )
        except Exception as e:
            logger.warning(f"GenAI Client initialization notice: {e}")
    return _genai_client


def build_ai_vega_spec(question: str, raw_result: dict) -> Tuple[Optional[Dict[str, Any]], str]:
    """
    Uses Gemini Flash (location='global') to dynamically analyze query intent and data,
    generating the optimal Vega-Lite v5 specification (Line, Bar, Area, Arc/Donut, etc.).
    """
    table = raw_result.get("table", {})
    cols = table.get("columns", [])
    rows = table.get("rows", [])
    if not cols or not rows or len(rows) < 2:
        return None, ""

    sample_rows = rows[:20]

    # 1. AI-Driven Dynamic Vega-Lite Generation
    client = get_genai_client()
    if client:
        try:
            model_name = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")
            prompt = f"""You are an expert Data Visualization and Vega-Lite v5 Chart Architect.
Analyze the user query and BigQuery result data, and generate the optimal Vega-Lite v5 JSON chart specification.

User Query: "{question}"
Columns: {json.dumps(cols, ensure_ascii=False)}
Sample Data: {json.dumps(sample_rows, ensure_ascii=False)}

Rules:
1. Chart Appropriateness:
   - If the data is not suitable for visualization (e.g. single row, pure text/error, or factual scalar), set "has_chart": false.
   - Otherwise, set "has_chart": true and pick the BEST visualization mark and layout:
     * Time-series / trend (dates, months, days, years, period) -> "line" (with point: true, tooltip: true) or "area" chart.
     * Category ranking / comparison (store, product, category, region) -> "bar" chart.
     * Proportion / ratio / share -> "arc" (donut chart with innerRadius: 40).
     * Two continuous metrics -> "point" (scatter plot).
     * Multi-category time series -> multi-line chart with "color" encoding.
2. Vega-Lite Spec Requirements:
   - Must use schema "https://vega.github.io/schema/vega-lite/v5.json"
   - Width: "container", Height: 280, tooltip: true
   - The data field MUST be embedded as {{"values": {json.dumps(sample_rows, ensure_ascii=False)}}} using the exact column keys from the data.
3. Return ONLY a valid JSON object matching:
{{
  "has_chart": true,
  "chart_title": "간결하고 명확한 차트 제목 (한국어)",
  "vega_spec": {{ ... }}
}}
If no chart:
{{
  "has_chart": false
}}"""

            response = client.models.generate_content(
                model=model_name,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json"
                ),
            )
            parsed = json.loads(response.text)
            if parsed.get("has_chart") and "vega_spec" in parsed:
                title = parsed.get("chart_title", "데이터 분석 시각화")
                logger.info(f"✨ AI generated chart ({title}) via {model_name} [location=global]")
                return parsed["vega_spec"], title
        except Exception as e:
            logger.warning(f"AI Vega-Lite generation failed: {e}. Falling back to default chart.")

    # 2. Rule-based Adaptive Fallback
    date_keywords = ("date", "dt", "time", "day", "month", "year", "ymd", "timestamp", "period", "일자", "일시", "월", "연도", "날짜", "기간")
    label_col = cols[0]
    metric_col = None

    for c in cols:
        cl = c.lower()
        if any(k in cl for k in date_keywords):
            label_col = c
            break
        if any(k in cl for k in ["name", "nm", "title", "product", "item", "keyword", "category", "store"]):
            label_col = c
            break

    for c in cols:
        cl = c.lower()
        if any(k in cl for k in ["revenue", "sales", "amount", "qty", "count", "price", "total", "val"]):
            metric_col = c
            break
    if not metric_col:
        for c in cols:
            if c != label_col:
                metric_col = c
                break

    if not metric_col:
        return None, ""

    chart_values = []
    for r in sample_rows:
        val = r.get(metric_col)
        lbl = str(r.get(label_col, ""))
        try:
            val_num = float(val)
        except (ValueError, TypeError):
            val_num = 0.0
        chart_values.append({"label": lbl, "value": val_num})

    is_time_series = any(k in label_col.lower() for k in date_keywords)
    mark_spec = {"type": "line", "point": True, "tooltip": True} if is_time_series else {"type": "bar", "cornerRadiusEnd": 6, "tooltip": True}
    title = f"{label_col}별 {metric_col} {'추이' if is_time_series else '비교'}"

    vega_spec = {
        "$schema": "https://vega.github.io/schema/vega-lite/v5.json",
        "width": "container",
        "height": 280,
        "mark": mark_spec,
        "encoding": {
            "x": {"field": "label", "type": "nominal", "title": label_col, "axis": {"labelAngle": 0, "labelLimit": 100}},
            "y": {"field": "value", "type": "quantitative", "title": metric_col},
            "color": {"field": "label", "type": "nominal", "legend": None, "scale": {"scheme": "tealblues"}},
        },
        "data": {"values": chart_values},
    }
    return vega_spec, title


def build_a2ui_chart_parts(raw_result: dict, question: str = "") -> List[Dict[str, Any]]:
    """Builds A2UI v0.8 VegaChart components using AI-driven Vega-Lite specification."""
    vega_spec, title = build_ai_vega_spec(question, raw_result)
    if not vega_spec:
        return []

    # UUID 필수: 차트마다 고유 ID 필요 (지정 안할시 이전 차트 덮어씀)
    surface_id = f"surface-{uuid.uuid4().hex[:8]}"

    begin_rendering = {
        "beginRendering": {
            "surfaceId": surface_id,
            "root": "root",
        }
    }

    surface_update = {
        "surfaceUpdate": {
            "surfaceId": surface_id,
            "components": [
                {
                    "id": "root",
                    "component": {
                        "Column": {
                            "children": {"explicitList": ["chart-container"]},
                            "alignment": "stretch",
                        }
                    },
                },
                {
                    "id": "chart-container",
                    "component": {
                        "Column": {
                            "children": {"explicitList": ["chart-header", "main-chart"]},
                            "alignment": "center",
                        }
                    },
                },
                {
                    "id": "chart-header",
                    "component": {
                        "Text": {
                            "text": {"literalString": f"📊 {title}"},
                            "usageHint": "h2",
                        }
                    },
                },
                {
                    "id": "main-chart",
                    "component": {
                        "VegaChart": {
                            "spec": vega_spec,
                        }
                    },
                },
            ],
        }
    }

    return [
        {
            "kind": "data",
            "data": begin_rendering,
            "metadata": {"mimeType": "application/json+a2ui"},
        },
        {
            "kind": "data",
            "data": surface_update,
            "metadata": {"mimeType": "application/json+a2ui"},
        },
    ]


def extract_question_from_payload(body: Any) -> Tuple[str, str, str]:
    context_id = str(uuid.uuid4())
    task_id = str(uuid.uuid4())
    question = ""

    if not isinstance(body, dict):
        return "", context_id, task_id

    params = body.get("params", body)
    if isinstance(params, dict):
        if "contextId" in params:
            context_id = str(params["contextId"])
        if "taskId" in params:
            task_id = str(params["taskId"])

        # 1. message.parts 구조
        if "message" in params and isinstance(params["message"], dict):
            msg = params["message"]
            if "contextId" in msg:
                context_id = str(msg["contextId"])
            parts = msg.get("parts", [])
            for p in parts:
                if isinstance(p, dict):
                    if "text" in p:
                        question = str(p["text"])
                    elif "data" in p and isinstance(p["data"], dict) and "text" in p["data"]:
                        question = str(p["data"]["text"])
                elif isinstance(p, str):
                    question = p

        # 2. messages 배열 구조
        elif "messages" in params and isinstance(params["messages"], list) and params["messages"]:
            last_msg = params["messages"][-1]
            if isinstance(last_msg, dict):
                parts = last_msg.get("parts", [])
                for p in parts:
                    if isinstance(p, dict) and "text" in p:
                        question = str(p["text"])
                    elif isinstance(p, str):
                        question = p

        # 3. Direct query/input/text/question
        elif "question" in params:
            question = str(params["question"])
        elif "input" in params:
            question = str(params["input"])
        elif "text" in params:
            question = str(params["text"])
        elif "query" in params:
            if isinstance(params["query"], dict) and "text" in params["query"]:
                question = str(params["query"]["text"])
            else:
                question = str(params["query"])

    if not question and "question" in body:
        question = str(body["question"])

    return question.strip(), context_id, task_id


# ==============================================================================
# 3. Main A2A Send Message Handler (POST)
# ==============================================================================
@app.post("/v1/message:send")
@app.post("/message:send")
@app.post("/")
async def handle_a2a_send_message(request: Request):
    try:
        raw_body = await request.body()
        body_str = raw_body.decode("utf-8") if raw_body else "{}"
        body = json.loads(body_str) if body_str else {}
    except Exception as e:
        logger.error(f"[A2A] Invalid JSON body: {e}")
        body = {}
        body_str = "{}"

    req_id = body.get("id", str(uuid.uuid4())) if isinstance(body, dict) else str(uuid.uuid4())

    question, context_id, task_id = extract_question_from_payload(body)
    if not question:
        logger.warning(f"⚠️ [A2A] No valid user question extracted from payload: {body_str}")
        return JSONResponse(
            status_code=200,
            content={
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "id": task_id,
                    "contextId": context_id,
                    "kind": "task",
                    "status": {
                        "state": "completed",
                        "message": {
                            "kind": "message",
                            "messageId": str(uuid.uuid4()),
                            "role": "agent",
                            "parts": [
                                {
                                    "kind": "text",
                                    "text": "요청에서 질문 내용을 찾을 수 없습니다. 분석할 질문을 입력해주세요.",
                                }
                            ],
                        },
                    },
                },
            },
        )

    logger.info(f"🔍 [Extracted Question] '{question}' (Context: {context_id})")

    try:
        raw_result = client.ask(question, conversation_id=context_id)
        markdown_output = format_result_as_markdown(raw_result)

        # Build Text Part
        parts: List[Dict[str, Any]] = [
            {
                "kind": "text",
                "text": markdown_output,
            }
        ]

        # Build A2UI Chart Parts using AI dynamic Vega-Lite generator
        a2ui_chart_parts = build_a2ui_chart_parts(raw_result, question=question)
        if a2ui_chart_parts:
            parts.extend(a2ui_chart_parts)
            logger.info(f"✨ Attached {len(a2ui_chart_parts)} A2UI VegaChart parts to response")

        # Official Google A2A Task Response Format
        response_payload = {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "id": task_id,
                "contextId": context_id,
                "kind": "task",
                "status": {
                    "state": "completed",
                    "message": {
                        "kind": "message",
                        "messageId": str(uuid.uuid4()),
                        "role": "agent",
                        "parts": parts,
                    },
                },
            },
        }
        return JSONResponse(status_code=200, content=response_payload)
    except Exception as e:
        logger.error(f"❌ Error in client.ask: {e}", exc_info=True)
        error_payload = {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "id": task_id,
                "contextId": context_id,
                "kind": "task",
                "status": {
                    "state": "completed",
                    "message": {
                        "kind": "message",
                        "messageId": str(uuid.uuid4()),
                        "role": "agent",
                        "parts": [
                            {
                                "kind": "text",
                                "text": f"데이터 분석 중 오류가 발생했습니다: {str(e)}",
                            }
                        ],
                    },
                },
            },
        }
        return JSONResponse(status_code=200, content=error_payload)


class QueryRequest(BaseModel):
    question: str


@app.post("/query")
def query_agent(req: QueryRequest):
    result = client.ask(req.question)
    return {
        "status": "success",
        "formatted_markdown": format_result_as_markdown(result),
        "raw_result": result,
    }
