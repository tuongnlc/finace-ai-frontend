# Query Understand — Danh sách công việc của node

Tài liệu liệt kê **các công việc mà node `query_understand` cần đảm nhiệm** trong luồng
AI Chatbot. Node này chạy **trước** node `agent`, làm nhiệm vụ "hiểu & chuẩn hoá câu hỏi"
để các bước sau (route + gọi tool) có đủ thông tin quyết định.

Phạm vi: **nhiệm vụ của node `query_understand`** (cần làm gì, input/output, ưu tiên).
Chi tiết khác xem tài liệu riêng: cấu trúc graph (`system_design/graph_v1.MD`), luồng
end-to-end (`chat_flow.MD`), cache (`cache_process.MD`).

## 1. Vai trò & vị trí trong graph

```
[START] ─▶ node query_understand ─┬─ (off-topic / chào hỏi) ──▶ [END] (trả lời tĩnh)
                                  └─ (liên quan) ─▶ node agent ─▶ tool_1/2/3 ─▶ [END]
```

Nguyên tắc xuyên suốt:

- **Hiểu bằng prompt — quyết bằng code**: `query_understand` lo phần *hiểu* (chuẩn hoá,
  phân loại, trích xuất); việc rẽ nhánh/định tuyến là *quyết định của code*.
- **Một lời gọi LLM, một structured output**: gói tất cả công việc vào **1 lần gọi** với
  `response_format` (pydantic). Không tách nhiều node trừ khi một bước thật sự cần model khác.
- **Là nguồn sự thật về phân loại**: các bước sau đọc output của node này, **không** phân loại
  lại câu hỏi.

## 2. Danh sách công việc (checklist tổng quan)

| # | Công việc | Nhóm | Ưu tiên | Trạng thái |
|---|---|---|---|---|
| A1 | Thêm dấu tiếng Việt | A. Chuẩn hoá / viết lại | P0 | ✅ đã có |
| A2 | Sửa teencode / viết tắt / lỗi chính tả | A. Chuẩn hoá / viết lại | P1 | ⛔ chưa có |
| A3 | Chuẩn hoá số & đơn vị | A. Chuẩn hoá / viết lại | P1 | ⛔ chưa có |
| A4 | Chuẩn hoá thời gian tương đối → tuyệt đối | A. Chuẩn hoá / viết lại | P0 | ⛔ chưa có |
| A5 | Viết lại câu hỏi đã chuẩn hoá | A. Chuẩn hoá / viết lại | P1 | 🟡 một phần (A1) |
| B1 | Entity extraction | B. Trích xuất / liên kết | P0 | ⛔ chưa có |
| B2 | Entity linking / alias resolution | B. Trích xuất / liên kết | P0 | ⛔ chưa có |
| B3 | Nhận diện dạng câu hỏi (query form) | B. Trích xuất / liên kết | P1 | ⛔ chưa có |
| C1 | Phân loại loại câu hỏi (intent) | C. Phân loại / định tuyến | P0 | 🟡 đã có nhưng cần ràng buộc lại |
| C2 | Gợi ý route / tool | C. Phân loại / định tuyến | P0 | ⛔ chưa có |
| C3 | Gate: off-topic / chào hỏi | C. Phân loại / định tuyến | P0 | ✅ đã có |
| D1 | Phát hiện thiếu thông tin → hỏi lại | D. Guardrail / làm rõ | P1 | ⛔ chưa có |
| D2 | Sinh metadata filter cho retrieval | D. Guardrail / làm rõ | P2 | ⛔ chưa có |
| D3 | Coreference / multi-turn | D. Guardrail / làm rõ | P2 | ⛔ chưa có |
| D4 | Ngôn ngữ trả lời | D. Guardrail / làm rõ | P2 | ⛔ chưa có |

Ưu tiên: **P0** = cần để router chạy đúng · **P1** = rất nên có · **P2** = tùy nhu cầu.

## 3. Chi tiết từng công việc

### Nhóm A — Chuẩn hoá & viết lại câu hỏi

**A1. Thêm dấu tiếng Việt** *(đã có)*
- Mục đích: câu hỏi gõ không dấu/viết tắt được chuyển thành câu có dấu, đúng từ, làm input
  cho các bước sau.
- Input → Output: `"gia vang hom nay the nao"` → `"Giá vàng hôm nay thế nào?"`.
- Ràng buộc: **chỉ thêm dấu, không đổi từ**.

**A2. Sửa teencode / viết tắt / lỗi chính tả** *(P1)*
- Mục đích: chuẩn hoá từ viết tắt ngành và lỗi gõ.
- Ví dụ: `cp` → cổ phiếu, `ln` → lợi nhuận, `dt` → doanh thu, `BCQ3` → báo cáo quý 3.

**A3. Chuẩn hoá số & đơn vị** *(P1)*
- Mục đích: đưa số/đơn vị về dạng máy đọc được để tool phía sau dùng thẳng.
- Ví dụ: `1.5 tỷ` → `1500000000`, `10%`, `nghìn tỷ`, `triệu USD`.

**A4. Chuẩn hoá thời gian tương đối → tuyệt đối** *(P0)*
- Mục đích: "hôm nay", "gần đây", "quý trước", "năm nay" phải thành mốc cụ thể, vì **cả**
  news (độ mới) **và** số liệu tài chính (kỳ báo cáo) đều phụ thuộc thời gian.
- Ví dụ: `"quý trước"` → `"Q3/2025"` (theo ngày chạy).

**A5. Viết lại câu hỏi đã chuẩn hoá** *(P1)*
- Mục đích: tạo một câu hỏi sạch, rõ nghĩa để truyền xuống tool/retrieval.
- Ghi chú: hiện đã có `vietnamese_with_diacritics`; đây là bước mở rộng của A1.

### Nhóm B — Trích xuất & liên kết ngữ nghĩa

**B1. Entity extraction** *(P0)*
- Mục đích: nhận diện các thực thể trong câu hỏi.
- Trường đề xuất: `tickers` (VNM, HPG, ACB), `metrics` (doanh thu, lợi nhuận sau thuế),
  `period` (2024, Q3/2024), `topics` (nhân sự, dự án mới, VN-Index); mở rộng: `persons`,
  `commodities` (vàng, dầu mỏ), `policies` (luật, nghị định).

**B2. Entity linking / alias resolution** *(P0)*
- Mục đích: map thực thể free-text về **mã chuẩn** dùng được trong DB/retrieval.
- Ví dụ: `vinamilk` / `sữa việt nam` → `VNM`; `hoà phát` → `HPG`; `lợi nhuận sau thuế`
  → mã chỉ tiêu chuẩn.
- Ghi chú: Tool 1 (PostgreSQL) gần như **bắt buộc** cần bước này vì DB lưu mã chuẩn.

**B3. Nhận diện dạng câu hỏi (query form)** *(P1)*
- Mục đích: phân biệt *cách hỏi* để tool sinh truy vấn phù hợp.
- Giá trị đề xuất: `tra_giá_trị` (một giá trị), `so_sánh`, `xếp_hạng` (top), `xu_hướng`
  (theo thời gian), `nguyên_nhân`, `dự_báo`, `định_nghĩa/cách_tính`.
- Ví dụ: cùng "doanh thu VNM" nhưng `so_sánh(VNM, HPG)` khác SQL với `tra_giá_trị(VNM, 2024)`.

### Nhóm C — Phân loại & định tuyến

**C1. Phân loại loại câu hỏi (intent)** *(P0 — cần ràng buộc lại)*
- Mục đích: xác định câu hỏi thuộc loại nào để chọn tool.
- **Vấn đề hiện tại**: nhãn `"tin tức thị trường"` đang **gộp cả** câu hỏi *số liệu tài chính*
  (vd "doanh thu VNM 2024") **và** *tin tức* (vd "VNM công bố dự án mới"). Router do đó
  **không tách được Tool 1 (postgresql) và Tool 2 (vector_db)**.
- **Cần làm**: tách nhãn, ví dụ thêm `"số liệu tài chính"` (→ Tool 1) bên cạnh
  `"tin tức thị trường"` (→ Tool 2). B1/B2 chính là tín hiệu giúp việc tách này ổn định.
- Nhãn tham chiếu: `số liệu tài chính`, `tin tức thị trường`, `kiến thức kinh tế`,
  `câu hỏi không liên quan`, `câu chào hỏi`.

**C2. Gợi ý route / tool (route hint)** *(P0)*
- Mục đích: ánh xạ `question_type`/`intent` → tool để node `agent` route **bằng code**
  (map cố định, không hỏi lại LLM).
- Ánh xạ dự kiến: `số liệu tài chính` → Tool 1 · `tin tức thị trường` → Tool 2 ·
  `kiến thức kinh tế` → Tool 3.
- Ghi chú: bước này **không** cần lời gọi LLM thêm; chỉ là bảng tra.

**C3. Gate: off-topic / chào hỏi** *(đã có)*
- Mục đích: các câu ngoài phạm vi / chào hỏi dừng ngay, trả câu tĩnh, không vào agent.
- Ghi chú: `IMMEDIATE_REPLIES` đã xử lý trong `graph_v2.py`; giữ nguyên pattern này.

### Nhóm D — Guardrail & làm rõ

**D1. Phát hiện thiếu thông tin → hỏi lại** *(P1)*
- Mục đích: câu hỏi thiếu dữ liệu bắt buộc (vd hỏi "lợi nhuận bao nhiêu" mà **không có**
  ticker/kỳ) → sinh câu hỏi làm rõ thay vì để tool fail.
- Output đề xuất: cờ `needs_clarification` + `clarification_question`.

**D2. Sinh metadata filter cho retrieval** *(P2)*
- Mục đích: tạo filter (`ticker`, khoảng thời gian, nguồn) để truyền cho Tool 2 (vector DB).
- Chỉ thêm khi retrieval hay miss vì lọc metadata.

**D3. Coreference / multi-turn** *(P2)*
- Mục đích: resolve "nó", "công ty đó", "còn năm ngoái thì sao" dựa vào lịch sử hội thoại.
- Chỉ cần khi chatbot có multi-turn (hiện graph là single-turn, chưa có checkpointer).

**D4. Ngôn ngữ trả lời** *(P2)*
- Mục đích: nhận diện ngôn ngữ câu hỏi (vi/en) để chọn ngôn ngữ trả lời.

## 4. Output schema đề xuất

Bổ sung vào `applications/schemas/ai_chatbot/query_understand.py` (giữ tên field cũ để
không phá vỡ luồng `floating_chat`):

```python
QuestionType = Literal[
    "số liệu tài chính",        # -> Tool 1 (postgresql)   [MỚI]
    "tin tức thị trường",       # -> Tool 2 (vector_db)
    "kiến thức kinh tế",        # -> Tool 3 (llm)
    "câu hỏi không liên quan",  # gate -> trả lời tĩnh
    "câu chào hỏi",             # gate -> trả lời tĩnh
]

QueryForm = Literal[
    "tra_giá_trị", "so_sánh", "xếp_hạng",
    "xu_hướng", "nguyên_nhân", "dự_báo", "định_nghĩa",
]

class QueryUnderstandResult(BaseModel):
    # --- giữ nguyên ---
    original_query: str
    vietnamese_with_diacritics: str
    question_type: QuestionType
    # --- bổ sung ---
    query_form: QueryForm | None = None
    tickers: list[str] = []
    metrics: list[str] = []
    period: str | None = None
    topics: list[str] = []
    needs_clarification: bool = False
    clarification_question: str | None = None
    reason: str = ""
```

Khuyến nghị: **giữ `question_type` cũ** và **thêm giá trị mới**, tránh đổi tên để luồng
`floating_chat` hiện tại (đọc `question_type`) không bị ảnh hưởng.

## 5. Hiện trạng vs cần bổ sung

| Việc | Hiện tại | Cần bổ sung |
|---|---|---|
| A1 thêm dấu | ✅ prompt làm | — |
| A2/A3 chuẩn hoá từ & số | ⛔ | thêm vào prompt |
| A4 chuẩn hoá thời gian | ⛔ | thêm vào prompt |
| B1 entity extraction | ⛔ | thêm field + hướng dẫn trong prompt |
| B2 entity linking | ⛔ | cần danh mục alias (tận dụng `data/domain_corpus.json`) |
| B3 query form | ⛔ | thêm field `query_form` |
| C1 phân loại | 🟡 4 nhãn, gộp Tool 1+2 | **tách `"số liệu tài chính"`** |
| C2 route hint | ⛔ | bảng map `question_type → tool` ở node `agent` |
| C3 gate | ✅ | — |
| D1 clarify | ⛔ | thêm cờ + câu hỏi làm rõ |

## 6. Thứ tự ưu tiên triển khai

1. **C1** — ràng buộc taxonomy (tách Tool 1 vs Tool 2). Không có bước này router không chạy đúng.
2. **B1 + B2** — entity extraction + entity linking (vừa hỗ trợ C1, vừa cấp dữ liệu cho tool).
3. **A4** — chuẩn hoá thời gian tương đối → tuyệt đối.
4. **B3** — nhận diện dạng câu hỏi.
5. **C2** — bảng map route → tool ở `agent`.
6. **D1** — hỏi lại khi thiếu thông tin.
7. Còn lại (D2/D3/D4, A2/A3) — thêm khi có nhu cầu thực tế.

## 7. Ghi chú kỹ thuật

- **Đồng bộ 3 nơi** khi thêm nhãn/thực thể: prompt (MLflow Prompt Registry) — schema
  (`QueryUnderstandResult`, đưa vào JSON schema của `response_format`) — và code route.
  Lệch một trong ba sẽ lỗi parse hoặc route sai.
- **`question_type` phải khớp đúng chuỗi** với nhãn trong prompt/schema.
- **Một lời gọi LLM**: tránh để node `agent` phân loại lại — sẽ tốn thêm lời gọi và có thể
  mâu thuẫn với kết quả ở node này.
- **Tránh over-engineering**: D2/D3/D4, HyDE/query expansion, confidence scoring chỉ nên
  thêm khi có nhu cầu rõ (retrieval miss, multi-turn, đa ngôn ngữ).
- **Prompt hiện tại cần dọn**: sửa lỗi chính tả (`ảnh huỏng tớit` → `ảnh hưởng tới`, `cuả`
  → `của`, `Ví du` → `Ví dụ`) và câu "rơi vào **ba** trường hợp" nhưng liệt kê **bốn**; đồng
  thời có thể bỏ phần tự mô tả format JSON trong prompt vì đã ép bằng `response_format`.
