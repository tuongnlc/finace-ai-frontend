"""Router: trích xuất thực thể + phân loại intent bằng LLM (LiteLLM), rồi map
sang tool phù hợp.

Trong CÙNG một lời gọi LLM ta làm 2 việc:
    1. Trích xuất thực thể: tickers, metrics, period, topics.
    2. Phân loại ``intent`` theo BẢN CHẤT câu hỏi (không bám từ khóa).
Mapping ``intent -> tool`` được làm bằng code (deterministic), không để model
đoán lại, nên dễ test và dễ debug.
"""

from __future__ import annotations

import os
from typing import Literal

from litellm import completion
from pydantic import BaseModel, Field

# Model mặc định cho bước router (giống model query_understand của repo).
DEFAULT_MODEL = "gemini/gemini-3.5-flash-lite"

# Intent theo bản chất câu hỏi.
Intent = Literal["financial_data", "news", "general"]

# Mapping intent -> tool. Đây là code deterministic; chỉ đổi ở đây nếu cần.
INTENT_TO_TOOL = {
    "financial_data": "financial_data",  # Tool 1: query postgresql
    "news": "news",  # Tool 2: query vector_db
    "general": "llm",  # Tool 3: call llm
}


class QueryUnderstanding(BaseModel):
    """Kết quả router trả về: intent + thực thể trích xuất + lý do."""

    intent: Intent = Field(
        description=(
            "Bản chất câu hỏi: 'financial_data' (hỏi giá trị chỉ tiêu tài chính), "
            "'news' (hỏi sự kiện/diễn biến thị trường), "
            "'general' (định nghĩa/giải thích/kiến thức chung)."
        )
    )
    tickers: list[str] = Field(
        default_factory=list,
        description="Mã cổ phiếu/công ty được nhắc tới (vd VNM, HPG, ACB).",
    )
    metrics: list[str] = Field(
        default_factory=list,
        description="Chỉ tiêu tài chính được hỏi (vd doanh thu, lợi nhuận sau thuế).",
    )
    period: str | None = Field(
        default=None,
        description="Kỳ/thời gian (vd '2024', 'Q3/2024', 'hôm nay'). Null nếu không có.",
    )
    topics: list[str] = Field(
        default_factory=list,
        description="Chủ đề/sự kiện (vd nhân sự, dự án mới, VN-Index).",
    )
    reason: str = Field(description="Lý do ngắn gọn vì sao chọn intent này.")


ROUTER_PROMPT = """Bạn là router của một trợ lý tài chính. Đọc câu hỏi, trích xuất \
thực thể và phân loại intent để chọn tool.

Phân loại intent theo BẢN CHẤT câu hỏi (không bám từ khóa):
- "financial_data": hỏi GIÁ TRỊ một chỉ tiêu tài chính cụ thể của doanh nghiệp \
tại một kỳ (doanh thu, lợi nhuận, tài sản, nợ, EPS, ROE ...). Câu trả lời là một \
số liệu có sẵn trong cơ sở dữ liệu.
- "news": hỏi về SỰ KIỆN / diễn biến thị trường (VN-Index tăng giảm, biến động \
giá, thay đổi nhân sự, dự án mới, sự kiện doanh nghiệp ...). Câu trả lời là một \
bản tin/văn bản.
- "general": định nghĩa, giải thích, kiến thức chung, tư vấn — không cần dữ \
liệu riêng.

Trích xuất thực thể:
- tickers: mã cổ phiếu/công ty được nhắc (vd VNM, HPG, ACB).
- metrics: chỉ tiêu tài chính được hỏi (vd doanh thu, lợi nhuận sau thuế).
- period: kỳ/thời gian (vd "2024", "Q3/2024", "hôm nay").
- topics: chủ đề/sự kiện (vd nhân sự, dự án mới, VN-Index).

Nguyên tắc khi mơ hồ:
- Cùng có ticker nhưng hỏi GIÁ TRỊ chỉ tiêu -> "financial_data".
- Cùng có ticker nhưng hỏi SỰ KIỆN/diễn biến -> "news".
- Có yếu tố thời gian gần đây ("hôm nay", "gần đây", "mới") kèm sự kiện -> "news".

Ví dụ:
- "Lợi nhuận của ACB năm 2024 là bao nhiêu?" -> financial_data \
(tickers=["ACB"], metrics=["lợi nhuận"], period="2024")
- "ACB vừa bổ nhiệm ai làm CEO?" -> news (tickers=["ACB"], topics=["nhân sự"])
- "VN-Index hôm nay tăng hay giảm?" -> news (topics=["VN-Index"], period="hôm nay")
- "Chỉ số P/E là gì?" -> general

Câu hỏi người dùng: {question}"""


def _extract_text(content) -> str:
    """Lấy phần text từ nội dung model trả về (bỏ block reasoning nếu có)."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            part.get("text", "")
            for part in content
            if isinstance(part, dict) and part.get("type") == "text"
        )
    return ""


def _api_key() -> str:
    """Lấy API key: ưu tiên biến môi trường, fallback .streamlit/secrets.toml."""
    key = os.environ.get("ROUTER_API_KEY") or os.environ.get("GCP_KEY")
    if not key:
        try:
            from config import get_secret

            key = get_secret("ROUTER_API_KEY") or get_secret("GCP_KEY")
        except Exception:
            key = None
    if not key:
        raise RuntimeError(
            "Thiếu API key cho router. Đặt biến môi trường ROUTER_API_KEY "
            "(hoặc GCP_KEY)."
        )
    return key


def understand_question(
    question: str,
    *,
    model: str = DEFAULT_MODEL,
    api_key: str | None = None,
    base_url: str | None = None,
) -> QueryUnderstanding:
    """Gọi LLM để trích xuất thực thể + intent cho ``question``."""
    response = completion(
        model=model,
        api_base=base_url,
        api_key=api_key or _api_key(),
        messages=[{"role": "user", "content": ROUTER_PROMPT.format(question=question)}],
        response_format=QueryUnderstanding,
        timeout=15.0,
        num_retries=2,
    )
    return QueryUnderstanding.model_validate_json(
        _extract_text(response.choices[0].message.content)
    )
