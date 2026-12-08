from dataclasses import dataclass, field

from pydantic import BaseModel, Field


class QueryUnderstandResult(BaseModel):
    """Kết quả query understand do LLM trả về."""

    original_query: str = Field(description="Câu hỏi gốc của người dùng.")
    vietnamese_with_diacritics: str = Field(
        description="Câu hỏi đã được thêm dấu tiếng Việt."
    )
    question_type: str = Field(
        description=(
            "Loại câu hỏi: 'tin tức thị trường', 'kiến thức kinh tế' "
            "hoặc 'câu hỏi không liên quan'."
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