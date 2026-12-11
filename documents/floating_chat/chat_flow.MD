# Chat Flow — nhận câu hỏi & trả lời user

Tài liệu mô tả **quá trình end-to-end** khi user gửi một câu hỏi trong khung chat nổi:
từ lúc nhận input, qua 2 tầng LLM (Query Understand → Trả lời), tới lúc hiển thị và lưu
lịch sử.

Phạm vi: luồng dữ liệu/LLM. Chi tiết khác xem tài liệu riêng: tổng quan component
(`floating_chat.MD`), render UI (`render.MD`), CSS (`styles.MD`), cache (`cache_process.MD`).

## 1: Chatflow
```
User nhập + bấm "Gửi"
   │
   ▼
Gọi hàm _on_submit()  (callback)                       ── nhận câu hỏi
   ├─ ensure_session()   (lần đầu: tạo conversation + chat_session)
   ├─ ask(user_input)
   │     ├─ append tin user vào lịch sử (session_state)
   │     ├─ _save_user_message()   → POST DB
   │     └─ PENDING_KEY = user_input
   └─ xoá ô nhập
   │
   ▼
Fragment render lại (gọi hàm _render_chat)
   ├─ TẦNG 1: query_understand_answer()          ── hiểu câu hỏi
   │     ├─ QueryUnderstandClient.complete(question, model, api_key)
   │     ├─ load prompt MLflow → render → LiteLLM.completion
   │     └─ parse → QueryUnderstandResult
   │
   └─ TẦNG 2: st.write_stream(stream_answer(...))  ── trả lời
         ├─ LLMClient.stream(user_question, question_type, prompt_template)
         ├─ load prompt MLflow → render → AI Gateway (stream)
         └─ yield từng chunk → hiện dần trên UI
               │
               ▼
         finish_answer(answer)   ── lưu tin assistant vào lịch sử
```

Hệ quả:

- Ở **BƯỚC A** callback cập nhật state (thêm tin user, đặt `PENDING_KEY`) **trước khi** UI
  được vẽ, nên ở **BƯỚC B** khối container đã thấy ngay tin mới và câu hỏi đang chờ.
- Nhờ vậy **không cần gọi `st.rerun()`** thủ công — mọi thứ hoàn tất trong cùng một lần
  rerun (comment tại `floating_chat.py#L87-88`).
- Bấm nút chỉ rerun **riêng fragment** (`_render_chat` bọc `@st.fragment`), không chạy lại
  toàn bộ page.

## 2. Tổng quan — 2 tầng xử lý

Mỗi câu hỏi đi qua **hai tầng LLM độc lập**, dùng hai client khác nhau:

| Tầng | Client | Nhiệm vụ | Model / Provider |
|---|---|---|---|
| 1. Query Understand | `QueryUnderstandClient` | Chuẩn hoá câu hỏi: thêm dấu tiếng Việt, phân loại câu hỏi | `gemini/gemini-3.5-flash-lite` qua **LiteLLM** (Google AI Studio, `GCP_KEY`) |
| 2. Trả lời | `LLMClient` | Sinh câu trả lời cho user, stream dần | `ai_gateway.llm_model.test_qwen` qua **Databricks AI Gateway** (OpenAI-compatible, `DATABRICKS_TOKEN`) |

Lý do tách 2 tầng: câu hỏi của user thường viết không dấu / viết tắt (`"gia vang hom nay"`).
Tầng 1 chuẩn hoá thành câu có dấu + gán `question_type` để tầng 2 sinh câu trả lời đúng
ngữ cảnh.


## 3. Bước nhận câu hỏi — `_on_submit()`

Chạy trong **callback** của nút Gửi (trước render). Tầng này **không gọi LLM**, chỉ chuẩn
bị dữ liệu:

1. Đọc ô nhập (`st.session_state[INPUT_KEY]`), `strip()`; rỗng thì bỏ qua.
2. `ensure_session()` — tạo Conversation + Chat Session ở lần gửi **đầu tiên** (thoát sớm
   nếu đã có).
3. `ask(user_input)`:
   - Append `{"role": "user", "content": user_input}` vào lịch sử (để render).
   - `_save_user_message(user_input)` — ghi 1 row vào `ai_chatbot.messages`.
   - Đặt `PENDING_KEY = user_input` (đánh dấu "câu hỏi đang chờ").
4. Xoá nội dung ô nhập.

Việc gọi mạng thật diễn ra ở bước fragment render ngay sau, nơi có thể hiện "⏳ Đang xử lý...".

## 4. Tầng 1 — Query Understand

Vào từ `ChatState.query_understand_answer()` (trong `state.py`):

```python
def query_understand_answer(self) -> QueryUnderstandResult | None:
    question = self.pending_question()
    if not question:
        return None
    try:
        return _get_llm_query_understand().complete(
            question=question,
            model_name=QUERY_UNDERSTAND_MODEL,   # "gemini/gemini-3.5-flash-lite"
            api_key=_gcp_project_key(),          # GCP_KEY
        )
    finally:
        st.session_state.pop(self.PENDING_KEY, None)
```

### 4.1 Bên trong `QueryUnderstandClient.complete()`

1. **Load prompt** (nếu chưa truyền template): `load_prompt_template()` → `PromptRegister.load_prompt_template(prompt_name)`.
   - Prompt: `finance_agent_2026.finance_agent_2026_prompt.query_understand` (từ MLflow Prompt Registry).
2. **Render prompt** với 2 biến:
   - `question` = câu hỏi user.
   - `question_context` = danh mục thực thể (`DomainCorpus`) → render thành chuỗi qua
     `DomainContextService().build(...)`. Mặc định nạp từ `data/domain_corpus.json`.
3. **Gọi LLM** qua LiteLLM `completion(...)`:
   - `response_format=QueryUnderstandResult` → ép model trả JSON đúng schema.
   - `timeout=15`, `num_retries=2` (tự thử lại lỗi tạm thời như 503).
   - Model ghép provider prefix nếu thiếu dấu `/` (vd `gemini/...` giữ nguyên).
   - Với provider Gemini (Google AI Studio) thì **không** truyền `base_url`.
4. **Parse kết quả**: `QueryUnderstandResult.model_validate_json(_extract_text(...))`.
   - `_extract_text()` bỏ block `reasoning`, chỉ giữ phần `text` thật.

### 4.2 `QueryUnderstandResult` (output)

| Field | Ý nghĩa |
|---|---|
| `original_query` | Câu hỏi gốc của user |
| `vietnamese_with_diacritics` | Câu hỏi đã thêm dấu tiếng Việt (dùng làm input tầng 2) |
| `question_type` | `'tin tức thị trường'` / `'kiến thức kinh tế'` / `'câu hỏi không liên quan'` |

> `PENDING_KEY` bị pop trong `finally` — dù thành công hay lỗi — để fragment render lại
> không gọi LLM lần nữa (chống loop).

## 5. Tầng 2 — Trả lời

Vào từ `ChatState.stream_answer(...)` (trong `state.py`):

```python
def stream_answer(self, user_question: str, question_type: str) -> Iterator[str]:
    yield from _get_llm_client().stream(
        user_question=user_question,                 # result.vietnamese_with_diacritics
        question_type=question_type,                  # result.question_type
        prompt_template=_get_prompt_template(),       # cache_data(ttl=300)
    )
```

Phía view (`floating_chat.py`), nếu có `result`:

```python
with st.chat_message("assistant"):
    placeholder = st.empty()
    placeholder.markdown("⏳ Đang xử lý...")
    answer = st.write_stream(self.state.stream_answer(user_question, question_type))
    placeholder.empty()
self.state.finish_answer(answer)
```

### 5.1 Bên trong `LLMClient.stream()`

1. **Render prompt**: `build_messages(...)` ghép `prompt_template.format(...)` với các biến:
   - `user_question` = câu hỏi đã có dấu (từ tầng 1).
   - `question_type` = loại câu hỏi (từ tầng 1).
   - `question_context` = mặc định `""` trong luồng này.
   - `format_instructions` = "Trả lời trực tiếp bằng văn bản thuần, không bọc JSON hay code block."
   - Prompt: `finance_agent_2026.finance_agent_2026_prompt.floating_chat`.
2. **Gọi AI Gateway**: `chat.completions.create(model, messages, stream=True, max_tokens=2048)`.
   - `max_tokens=2048` chặn model reasoning lặp vô hạn.
   - Client `OpenAI` khởi tạo **lazy** (lần gọi đầu), `timeout=60`.
3. **Stream từng chunk**: mỗi `chunk.choices[0].delta.content` → `_extract_text()` → `yield`.
   - `_extract_text()` bỏ block `reasoning`, chỉ phát ra text thật.
4. `st.write_stream(...)` **render dần** từng chunk ra UI và trả về **toàn bộ** text đã ghép.

## 6. Bước hiển thị & lưu lịch sử

1. `st.write_stream` trả về `answer` (full text) → hiển thị trong `st.chat_message("assistant")`.
2. `finish_answer(answer)`:
   - Append `{"role": "assistant", "content": answer}` vào lịch sử (`session_state`).
   - Xoá nốt `PENDING_KEY` (nếu còn).
3. Lần fragment render sau (không có pending): câu trả lời được vẽ lại từ vòng lặp lịch sử —
   không gọi lại LLM.

> Tin assistant hiện **chưa persist vào DB**; chỉ nằm trong `session_state` (xem mục 9).

## 7. Ví dụ minh hoạ

Input user: `"gia vang hom nay the nao"`

```
TẦNG 1 (Query Understand)
  QueryUnderstandResult(
    original_query="gia vang hom nay the nao",
    vietnamese_with_diacritics="Giá vàng hôm nay thế nào?",
    question_type="tin tức thị trường",
  )

TẦNG 2 (Trả lời)
  user_question = "Giá vàng hôm nay thế nào?"
  question_type = "tin tức thị trường"
  → LLM stream câu trả lời → hiển thị dần → finish_answer()
```

## 8. Cấu hình & biến môi trường

| Thành phần | Biến / hằng | Ghi chú |
|---|---|---|
| Query Understand model | `QUERY_UNDERSTAND_MODEL` (`state.py`) | `gemini/gemini-3.5-flash-lite` |
| Query Understand API key | `GCP_KEY` | Ưu tiên env, fallback `.streamlit/secrets.toml`; thiếu → `RuntimeError` |
| Trả lời model | `DEFAULT_MODEL` (`call_llm.py`) | `ai_gateway.llm_model.test_qwen` |
| AI Gateway token | `DATABRICKS_TOKEN` | |
| AI Gateway base URL | `DATABRICKS_AI_GATEWAY_BASE_URL` hoặc `{DATABRICKS_HOST}/ai-gateway/mlflow/v1` | |
| Prompt Query Understand | `DEFAULT_PROMPT_NAME` (`call_llm_query_understand.py`) | MLflow Prompt Registry |
| Prompt trả lời | `DEFAULT_PROMPT_NAME` (`call_llm.py`) | MLflow Prompt Registry |

Prompt template tải từ MLflow được cache bằng `@st.cache_data(ttl=300)` (`_get_prompt_template`),
còn các client cache bằng `@st.cache_resource` — chi tiết xem `cache_process.MD`.

## 9. Lỗi, retry & trạng thái rỗng

| Tình huống | Xử lý |
|---|---|
| Lỗi Query Understand (timeout/mạng/model) | Bọc `try/except` ở view → `st.error`; `PENDING_KEY` vẫn bị pop |
| Lỗi khi stream LLM | `st.error`; `answer` không được lưu vào lịch sử |
| Query Understand trả `None` (không có câu hỏi chờ) | Nhánh `else` render "Chúng tôi tạm thời không thể hiểu câu trả lời của bạn" (xem lưu ý bên dưới) |
| `num_retries=2` (tầng 1) | LiteLLM tự thử lại lỗi tạm thời |
| `timeout` | Tầng 1: 15s; tầng 2: 60s (client-level) |

> Lưu ý: nhánh `else` khi `result is None` **không** có điều kiện "đang có câu hỏi chờ", nên
> thông báo "không thể hiểu" cũng xuất hiện ở mọi lần render không có câu hỏi mới. Cần phân
> biệt "không có câu hỏi chờ" với "hiểu thất bại" khi chỉnh sửa.

> Tin của assistant **chưa persist** vào `ai_chatbot.messages` — chỉ tin của user được ghi DB.
> Bảng `messages` không có cột `role`, cần thống nhất convention trước khi thêm.

## 10. Ghi chú kỹ thuật

- **Tách 2 tầng để chuẩn hoá ngôn ngữ**: câu hỏi không dấu/viết tắt được thêm dấu + phân loại
  ở tầng 1, giúp tầng 2 trả lời chính xác hơn.
- **Tầng 1 ép JSON schema** (`response_format=QueryUnderstandResult`) nên output luôn parse
  được thành pydantic model; tầng 2 trả text thuần và stream.
- **`_extract_text()` ở cả 2 client**: model reasoning trả `content` dạng list block; hàm này
  bỏ block `reasoning`, chỉ giữ `text` thật — tránh hiển thị phần suy luận nội bộ cho user.
- **`PENDING_KEY` là cơ chế "một lần"**: đặt khi bấm Gửi, bị pop sau khi Query Understand chạy
  (và trong `finish_answer`) → fragment rerun không gọi lại LLM.
- **Ordering**: tin user được thêm trước, câu trả lời stream sau → luôn hiển thị đúng thứ tự.
