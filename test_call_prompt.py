import os
from databricks.sdk import WorkspaceClient

# Đọc DATABRICKS_HOST và DATABRICKS_TOKEN từ env (hoặc ~/.databrickscfg)
w = WorkspaceClient(
    host=os.environ.get("DATABRICKS_HOST"),
    token=os.environ.get("DATABRICKS_TOKEN"),
)

AGENT_ID = "01f1dff792cd1da3847df69ce530df02"


def ask_genie(question: str, conversation_id: str | None = None) -> dict:
    # 1. Tạo conversation mới hoặc gửi follow-up vào conversation cũ
    if conversation_id is None:
        msg = w.genie.start_conversation_and_wait(
            space_id=AGENT_ID,
            content=question,
        )
    else:
        msg = w.genie.create_message_and_wait(
            space_id=AGENT_ID,
            conversation_id=conversation_id,
            content=question,
        )

    text_parts: list[str] = []
    sql_query: str | None = None
    rows: list[list] | None = None

    # 2. Duyệt attachments để lấy câu trả lời text, SQL và dữ liệu query
    for att in msg.attachments or []:
        if att.text and att.text.content:
            text_parts.append(att.text.content)

        if att.query:
            sql_query = att.query.query
            q_res = w.genie.get_message_attachment_query_result(
                space_id=AGENT_ID,
                conversation_id=msg.conversation_id,
                message_id=msg.id,
                attachment_id=att.attachment_id,
            )
            if q_res.statement_response and q_res.statement_response.result:
                rows = q_res.statement_response.result.data_array

    return {
        "conversation_id": msg.conversation_id,
        "message_id": msg.id,
        "status": str(msg.status),
        "answer": "\n".join(text_parts),
        "sql": sql_query,
        "rows": rows,
    }


if __name__ == "__main__":
    res = ask_genie("Doanh thu công ty VNM?")
    print("Status:", res["status"])
    print("Answer:", res["answer"])
    print("SQL:", res["sql"])
    print("Rows:", res["rows"])

    # Ví dụ follow-up trong cùng conversation để giữ ngữ cảnh
    follow_up = ask_genie(
        "Chỉ cần thông tin năm 2026",
        conversation_id=res["conversation_id"],
    )
    print("Follow-up answer:", follow_up["answer"])