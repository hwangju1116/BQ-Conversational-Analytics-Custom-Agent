import logging
import os
import uuid
from typing import Optional
from google.cloud import geminidataanalytics

import config

logger = logging.getLogger("bq-analytics-client")


class CustomRetailAnalyticsClient:
    def __init__(
        self,
        project_id: Optional[str] = None,
        location: Optional[str] = None,
        agent_id: Optional[str] = None,
    ):
        self.project_id = project_id or config.GCP_PROJECT_ID
        self.location = location or config.GCP_LOCATION
        self.agent_id = agent_id or config.DATA_AGENT_ID
        self._client = None
        self._initialized_conversations = set()

    @property
    def client(self):
        if self._client is None:
            self._client = geminidataanalytics.DataChatServiceClient()
        return self._client

    def _ensure_conversation_exists(self, conv_id: str):
        if conv_id in self._initialized_conversations:
            return
        try:
            conversation = geminidataanalytics.Conversation(
                agents=[
                    self.client.data_agent_path(
                        self.project_id, self.location, self.agent_id
                    )
                ],
            )
            request = geminidataanalytics.CreateConversationRequest(
                parent=f"projects/{self.project_id}/locations/{self.location}",
                conversation_id=conv_id,
                conversation=conversation,
            )
            self.client.create_conversation(request=request)
            logger.info(f"Created new conversation session: {conv_id}")
        except Exception as e:
            # 이미 존재하거나 생성 오류 시 무시
            logger.debug(f"Conversation {conv_id} check: {e}")

        self._initialized_conversations.add(conv_id)

    def ask(self, question: str, conversation_id: Optional[str] = None) -> dict:
        if not conversation_id:
            conversation_id = f"conv_{uuid.uuid4().hex[:12]}"
        else:
            # GCP conversation_id는 영문, 숫자, 밑줄, 하이픈만 허용
            conv_clean = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in str(conversation_id))
            conversation_id = f"sess_{conv_clean[:40]}"

        self._ensure_conversation_exists(conversation_id)

        request = geminidataanalytics.ChatRequest(
            parent=f"projects/{self.project_id}/locations/{self.location}",
            messages=[
                geminidataanalytics.Message(
                    user_message=geminidataanalytics.UserMessage(text=question)
                )
            ],
            conversation_reference=geminidataanalytics.ConversationReference(
                conversation=self.client.conversation_path(
                    self.project_id, self.location, conversation_id
                ),
                data_agent_context=geminidataanalytics.DataAgentContext(
                    data_agent=self.client.data_agent_path(
                        self.project_id, self.location, self.agent_id
                    )
                ),
            ),
        )

        response_text_parts = []
        table_rows = []
        table_columns = []

        logger.info(f"Sending query to Data Agent ({self.agent_id}): '{question}'")
        # BQ에서 조회한 데이터 중 쿼리 제외한 나머지 response
        for chunk in self.client.chat(request=request):
            m = chunk.system_message
            if "text" in m:
                text_type = getattr(m.text, "text_type", None)
                if text_type == geminidataanalytics.TextMessage.TextType.FINAL_RESPONSE:
                    response_text_parts.append("".join(m.text.parts))
            elif "data" in m and "result" in m.data:
                fields = [f.name for f in m.data.result.schema.fields]
                table_columns = fields
                for row in m.data.result.data:
                    table_rows.append({f: row[f] for f in fields})

        final_summary = "".join(response_text_parts).strip()
        logger.info(f"Query completed. Summary length: {len(final_summary)}, Rows: {len(table_rows)}")

        return {
            "status": "success",
            "question": question,
            "summary": final_summary,
            "table": {
                "columns": table_columns,
                "rows": table_rows,
                "row_count": len(table_rows),
            },
        }
