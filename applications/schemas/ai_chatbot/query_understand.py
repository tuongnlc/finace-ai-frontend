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