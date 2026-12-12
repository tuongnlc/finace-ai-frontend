"""Chạy thử agent: đưa danh sách câu hỏi và xem router chọn tool nào.

Chạy từ thư mục gốc repo:
    python -m test_agent.demo
"""

from __future__ import annotations

from test_agent.graph import run

# Câu hỏi mẫu, phủ cả 3 nhánh của router + vài case biên (cùng ticker khác intent).
SAMPLE_QUESTIONS = [
    # -> tool 1: financial_data (hỏi giá trị chỉ tiêu tài chính)
    "Doanh thu của VNM năm 2024 là bao nhiêu?",
    "Lợi nhuận sau thuế của HPG quý 3 là bao nhiêu?",
    # -> tool 2: news (hỏi sự kiện/diễn biến thị trường)
    "VN-Index hôm nay tăng hay giảm?",
    "Có thay đổi nhân sự nào ở ACB gần đây không?",
    "Công ty nào vừa công bố dự án mới?",
    # case biên: cùng ticker ACB nhưng intent khác nhau
    "Lợi nhuận của ACB năm 2024 là bao nhiêu?",
    "ACB vừa bổ nhiệm ai làm CEO?",
    # -> tool 3: llm (câu hỏi còn lại)
    "Chỉ số P/E là gì?",
    "Giải thích cho tôi cách đọc báo cáo tài chính.",
]


def main() -> None:
    for question in SAMPLE_QUESTIONS:
        print("-" * 70)
        print(f"Câu hỏi: {question}")
        state = run(question)
        print(f"-> intent: {state.get('intent')} | tool: {state.get('tool')}")
        print(
            "-> entities: "
            f"tickers={state.get('tickers')} metrics={state.get('metrics')} "
            f"period={state.get('period')} topics={state.get('topics')}"
        )
        print(f"-> Kết quả: {state.get('tool_result')}")


if __name__ == "__main__":
    main()
