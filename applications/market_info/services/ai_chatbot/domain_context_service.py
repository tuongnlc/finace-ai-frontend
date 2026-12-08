from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from applications.schemas.ai_chatbot.query_understand import DomainCorpus

# data/domain_corpus.json nằm ở gốc repo (ngang cấp thư mục applications/).
DEFAULT_CORPUS_PATH = Path(__file__).resolve().parents[4] / "data" / "domain_corpus.json"


@lru_cache(maxsize=1)
def load_domain_corpus(path: str | Path = DEFAULT_CORPUS_PATH) -> DomainCorpus:
    """Đọc ``domain_corpus.json`` và dựng ``DomainCorpus`` (cache lại 1 lần)."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return DomainCorpus(**data)


class DomainContextService:
    """Render ``question_context`` từ danh mục thực thể do người dùng nhập tay."""

    def build(self, corpus: DomainCorpus) -> str:
        """Render ``corpus`` thành chuỗi để truyền vào ``question_context``."""
        groups = (
            ("người liên quan", corpus.people),
            ("doanh nghiệp liên quan", corpus.companies),
            ("quỹ liên quan", corpus.funds),
            ("hàng hoá liên quan", corpus.commodities),
            ("chủ đề liên quan", corpus.topics),
        )
        return "\n".join(
            f"{label}: [{', '.join(items)}]" for label, items in groups if items
        )
