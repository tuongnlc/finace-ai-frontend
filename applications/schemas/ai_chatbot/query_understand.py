from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, Field

# Tập nhãn HỢP LỆ cho question_type. Dùng Literal để pydantic sinh ``enum`` trong
# JSON schema (gửi kèm ``response_format``) -> ép model chỉ được trả 1 trong các
# giá trị này. Nếu model vẫn trả giá trị khác, bước
# ``QueryUnderstandResult.model_validate_json(...)`` sẽ raise ValidationError
# ngay lập tức.
QuestionType = Literal[
    "tin tức thị trường",
    "kiến thức kinh tế",
    "câu hỏi không liên quan",
    "câu chào hỏi",
]


class QueryUnderstandResult(BaseModel):
    """Kết quả query understand do LLM trả về."""

    original_query: str = Field(description="Câu hỏi gốc của người dùng.")
    vietnamese_with_diacritics: str = Field(
        description="Câu hỏi đã được thêm dấu tiếng Việt."
    )
    question_type: QuestionType = Field(
        description=(
            "Loại câu hỏi: 'tin tức thị trường', 'kiến thức kinh tế', "
            "'câu hỏi không liên quan' hoặc 'câu chào hỏi'."
        )
    )


@dataclass(frozen=True)
class DomainCorpus:
    """Danh mục thực thể đã biết, dùng làm ``question_context`` cho LLM."""

    people: list[str] = field(default_factory=list)       # Tran Hung Huy, Pham Nhat Vuong
    companies: list[str] = field(default_factory=list)    # ACB, HPG, VNM (ticker)
    funds: list[str] = field(default_factory=list)        # quỹ
    commodities: list[str] = field(default_factory=list)  # vàng, dầu mỏ, cà phê, cao su
    topics: list[str] = field(default_factory=list)       # chủ đề kinh tế/chính sách