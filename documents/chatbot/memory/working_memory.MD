# Working Memory trong Chatbot tài chính

Tài liệu mô tả **working memory** (bộ nhớ làm việc / bộ nhớ ngắn hạn) của
chatbot tài chính: nó là gì, được giữ ở đâu, được build thế nào và đi qua
graph ra sao trước khi tới bước sinh câu trả lời.

Phạm vi: chỉ nói về **lịch sử hội thoại trong phiên** — phần state sống trong
một phiên chat. Chi tiết `st.session_state` (id phiên, vòng đời ghi DB) xem
`documents/chatbot/session_state.MD`; chi tiết cấu trúc agent xem
`documents/chatbot/agent.MD`.

## 1. Working memory là gì

Working memory là **lịch sử các lượt trao đổi user ↔ assistant trong phiên chat
hiện tại**. Đây là bộ nhớ ngắn hạn giúp model hiểu câu hỏi nối tiếp (follow-up):
câu hỏi mới được trả lời dựa trên ngữ cảnh các lượt trước.

- Phạm vi: **một phiên chat**, riêng cho từng user (mỗi tab là một phiên độc lập).
- Vòng đời: sống tới khi user **refresh / đóng tab** → mất sạch, phiên mới bắt đầu lại.
- Dữ liệu **được lưu xuống DB**: mỗi lượt, message của user và response của
  assistant đều được ghi DB (xem mục 7). Cái **chưa** có là luồng **nạp lại** từ
  DB theo `conversation_id` để khôi phục working memory khi mở lại phiên.

Working memory có **2 dạng biểu diễn** khác nhau, phục vụ 2 mục đích khác nhau:

| Dạng | Kiểu | Nơi giữ | Dùng cho |
|---|---|---|---|
| `messages` | `list[dict]` (`{"role", "content"}`) | `st.session_state["messages"]` | Render UI + nguồn chân lý của lịch sử |
| `chat_historical` | `str` (JSON đã serialize) | Truyền 1 lần vào `run_graph` → `ChatState.chat_historical` | Render prompt ở node `generate_answer` |

## 2. Nơi giữ — `ChatState` (components/chat/chatbot/state.py)

`messages` là **nguồn chân lý** của working memory, nằm trong `st.session_state`
dưới khoá `messages`:

```python
def messages(self) -> list[dict]:
    """Trả về lịch sử tin nhắn; khởi tạo danh sách rỗng ở lần render đầu."""
    if self.MESSAGES_KEY not in st.session_state:
        st.session_state[self.MESSAGES_KEY] = []
    return st.session_state[self.MESSAGES_KEY]

def append_user(self, content: str) -> None:
    self.messages().append({"role": "user", "content": content})

def append_assistant(self, content: str) -> None:
    self.messages().append({"role": "assistant", "content": content})
```

Đặc điểm:

- Tạo **lazy**: lần đầu truy cập tạo `[]`; các lần sau trả về đúng list cũ.
- **Per-user**: mỗi session Streamlit có `st.session_state` riêng → lịch sử không
  lẫn giữa các user.
- Chỉ chứa **nội dung**: `[{"role": "user"|"assistant", "content": "..."}]`.

## 3. Build `chat_historical` — pages/chatbot/financial_chatbot.py

`chat_historical` là bản **serialize JSON** của `messages`, được build ở khối
`if prompt := st.chat_input(...)`:

```python
# Build ``chat_historical`` lấy từ session_state, gồm các lượt TRƯỚC câu hỏi hiện tại
# (câu hỏi hiện tại đã có riêng ở ``message``).
chat_historical = json.dumps(state.messages(), ensure_ascii=False)

# ... lưu message user vào DB, append_user(prompt) để hiển thị ...

graph_state = run_graph(
    build_graph(),
    prompt,
    on_node=_on_node,
    chat_historical=chat_historical,
)
```

Điểm quan trọng: dòng build `chat_historical` **nằm TRƯỚC `state.append_user(prompt)`**.

- Vì Streamlit chạy lại script mỗi lần gửi, tại thời điểm build thì `state.messages()`
  mới chỉ có **các lượt trước đó**.
- Câu hỏi hiện tại **không** nằm trong `chat_historical` (nó đã có riêng ở tham số
  `prompt` / `state["question"]`) → tránh lặp câu hỏi hiện tại trong prompt.
- `ensure_ascii=False`: giữ nguyên tiếng Việt có dấu trong chuỗi JSON.

## 4. Truyền qua graph — shared/chat_agent/runner.py

`run_graph` nhận thêm tham số `chat_historical` (mặc định `""`) và đẩy vào input
của graph:

```python
def run_graph(
    graph, question, on_node=None, chat_historical: str = "",
) -> dict[str, Any]:
    ...
    for chunk in graph.stream(
        {"question": question, "chat_historical": chat_historical},
        stream_mode="updates",
    ):
        ...
```

`chat_historical` được khai báo trong state của graph, dạng optional:

```python
class ChatState(TypedDict):
    question: str
    chat_historical: NotRequired[str]  # lịch sử hội thoại (Step 1)
    result: NotRequired[QueryUnderstandResult]
    question_context: NotRequired[str]  # ngữ cảnh lấy từ tool (Step 3.2)
    answer: NotRequired[str]
```

## 5. Tiêu thụ — node `generate_answer`

`chat_historical` **chỉ** được dùng ở bước sinh câu trả lời cuối, khi render
prompt `final_answer` (load từ MLflow Prompt Registry):

```python
def generate_answer(state: ChatState) -> dict[str, Any]:
    messages = _load_final_answer_prompt_template().format(
        question=state["question"],
        question_context=state.get("question_context", ""),
        chat_historical=state.get("chat_historical", ""),
    )
    ...
```

Prompt `finance_agent_2026.finance_agent_2026_prompt.final_answer` có placeholder
`{{chat_historical}}` → được thay bằng chuỗi JSON của lịch sử.

Lưu ý: node `query_understand` và các node tool **không** dùng `chat_historical`;
chúng chỉ thấy `question` (và `question_context` lấy từ tool). Nhờ vậy working
memory không làm nặng các bước trung gian.

## 6. Vòng đời tổng thể

```
Mở page
  └─ state.messages()  → [] (tạo lazy trong session_state)

Gửi câu hỏi lần 1
  ├─ chat_historical = json.dumps(messages=[])                    # rỗng (chưa có lượt nào)
  ├─ append_user(prompt)                                          # messages = [user]
  ├─ run_graph(graph, prompt, chat_historical=...)                # graph chạy
  │     └─ generate_answer: prompt.format(chat_historical=<rỗng>)
  └─ append_assistant(response)                                   # messages = [user, assistant]

Gửi câu hỏi lần 2
  ├─ chat_historical = json.dumps(messages=[user, assistant])     # 1 lượt trước
  ├─ append_user(prompt)                                          # messages = [..., user]
  ├─ run_graph(...)  → generate_answer dùng chat_historical ở trên
  └─ append_assistant(response)

Refresh / đóng tab
  └─ session_state mất → messages mất → working memory reset
       (dữ liệu đã ghi DB vẫn còn, nhưng chưa có luồng nạp lại)
```

Trong mỗi lượt gửi, song song với việc cập nhật `messages`, chatbot **ghi DB**:
message của user (`create_message`) và response của assistant (`create_response`).

So sánh giá trị `chat_historical` theo từng lượt gửi:

| Thời điểm | `messages` (nguồn) | `chat_historical` truyền vào graph |
|---|---|---|
| Gửi tin 1 | `[]` | `[]` (rỗng) |
| Gửi tin 2 | `[u1, a1]` | `[u1, a1]` |
| Gửi tin 3 | `[u1, a1, u2, a2]` | `[u1, a1, u2, a2]` |
| Refresh tab | mất | phiên mới, bắt đầu lại |

Tức là: **mỗi lượt gửi, `chat_historical` = toàn bộ các lượt trước đó** (không
bao gồm câu hỏi hiện tại).

## 7. Ghi chú kỹ thuật & hiện trạng

- **Đã ghi DB mỗi lượt**: message của user lưu qua
  `MessageService.create_message(...)` và response của assistant lưu qua
  `ResponseService.create_response(...)` trong `pages/chatbot/financial_chatbot.py`
  → dữ liệu **có trong DB**, gắn với `conversation_id`.
- **Chưa nạp lại từ DB**: hiện chưa có luồng đọc lịch sử từ DB vào
  `session_state["messages"]` theo `conversation_id`. Vì vậy khi mở lại phiên
  (refresh / mở lại conversation cũ) thì working memory **không được khôi phục**,
  dù dữ liệu vẫn nằm trong DB.
- **`chat_historical` là dạng serialize tạm**: chuỗi JSON này bản thân nó **không**
  được ghi DB, chỉ dựng trong phiên từ `session_state` để render prompt ở bước
  generate (khác với `messages`/`response` là có persist).
- **Nguồn duy nhất là `session_state["messages"]`**: mọi thay đổi working memory
  đều đi qua `append_user` / `append_assistant`; UI render lại từ chính list này
  (`render_messages(state.messages())`).
- **Serialize 1 lần/lượt**: `chat_historical` được `json.dumps` đúng một lần mỗi
  lượt gửi (không rebuild trong graph), tránh chi phí lặp.
- **Đồng bộ với session_state.MD**: khoá `messages` ở đây chính là 1 trong 3 key
  của `st.session_state` được mô tả ở `documents/chatbot/session_state.MD`.
