from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, Field

# Tập nhãn HỢP LỆ cho question_type. Dùng Literal để pydantic sinh ``enum`` trong
# JSON schema (gửi kèm ``response_format``) -> ép model chỉ được trả 1 trong các
# giá trị này. Nếu model vẫn trả giá trị khác, bước
# ``QueryUnderstandResult.model_validate_json(...)`` sẽ raise ValidationError
# ngay lập tức.
QuestionType = Literal[
    "news",
    "economy_knowledge",
    "business_financial",
    "irrelevant",
    "greeting",
]


class QueryUnderstandResult(BaseModel):
    """Kết quả query understand do LLM trả về."""

    question_type: QuestionType = Field(
        description=(
            "Loại câu hỏi: 'news' (tin tức thị trường), 'economy_knowledge' "
            "(kiến thức kinh tế), 'business_financial' (số liệu tài chính "
            "của doanh nghiệp), 'irrelevant' (câu hỏi không liên quan) "
            "hoặc 'greeting' (câu chào hỏi)."
        )
    )
    stocks_mention: list[str] = Field(
        default_factory=list,
        description="Mã cổ phiếu/công ty được nhắc tới (viết hoa).",
    )
    person_mention: list[str] = Field(
        default_factory=list,
        description="Tên cá nhân được nhắc tới.",
    )
    vietnamese_with_diacritics: str = Field(
        default="",
        description=(
            "Câu hỏi đã được thêm dấu tiếng Việt. Để rỗng khi question_type "
            "là 'irrelevant' hoặc 'greeting'."
        ),
    )


@dataclass(frozen=True)
class DomainCorpus:
    """Danh mục thực thể đã biết, dùng làm ``question_context`` cho LLM."""

    people: list[str] = field(default_factory=list)       # Tran Hung Huy, Pham Nhat Vuong
    companies: list[str] = field(default_factory=list)    # ACB, HPG, VNM (ticker)
    funds: list[str] = field(default_factory=list)        # quỹ
    commodities: list[str] = field(default_factory=list)  # vàng, dầu mỏ, cà phê, cao su
    topics: list[str] = field(default_factory=list)       # chủ đề kinh tế/chính sách