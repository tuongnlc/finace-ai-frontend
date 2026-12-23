# Chatbot tài chính — Code structure

Tài liệu mô tả cấu trúc code của **page chatbot toàn trang** ("Hỏi đáp kinh tế,
thị trường Việt Nam"). Đây là một page độc lập, KHÁC với nút chat nổi
(`components/chat/floating_chat/`, xem `documents/FLOATING_CHAT.MD`).

Trạng thái hiện tại: **mock** — câu trả lời do một generator sinh cứng, chưa nối
LLM/graph và chưa ghi database.

## 1. Tổng quan

Page chatbot dùng mô hình multi-page của Streamlit (`st.navigation`). Entrypoint
`app.py` đăng ký page; page `pages/chatbot/financial_chatbot.py` chỉ orchestrate:
đọc state → render lịch sử → nhận input → stream câu trả lời → lưu state. UI chi
tiết gom vào `components/chat/chatbot/`; logic sinh câu trả lời nằm ở tầng
`applications/` (integrations).

Nguyên tắc tách lớp:

- **Page** (`pages/chatbot/financial_chatbot.py`): ghép component + điều phối, không chứa UI chi tiết.
- **Component** (`components/chat/chatbot/`): state + view + asset của khung chat.
- **Integration** (`applications/financial_chatbot/integrations/`): sinh/stream câu trả lời (hiện là mock).

## 2. Cây thư mục (các file liên quan)

```
finace-ai-frontend/
├── app.py                                       # Entrypoint: đăng ký page + FloatingChat
├── pages/
│   └── chatbot/
│       └── financial_chatbot.py                 # Page chatbot toàn trang
├── components/
│   ├── chat/
│   │   └── chatbot/                             # Component khung chat toàn trang
│   │       ├── __init__.py                      # Export: ChatState
│   │       ├── state.py                         # State: class ChatState
│   │       ├── view.py                          # Render: render_messages()
│   │       └── styles.py                        # Asset CSS (hiện đang rỗng)
│   └── markdown/
│       └── markdown.py                          # MarkDown (tiêu đề có style)
└── applications/
    └── financial_chatbot/
        └── integrations/
            └── text_generator.py                # response_generator() (mock stream)
```

## 3. Đăng ký page & navigation — `app.py`

Page được khai báo bằng `st.Page` và đưa vào nhóm menu `"TRỢ LÝ AI KINH TẾ TÀI CHÍNH"`:

```python
chatbot_page = st.Page(
    "pages/chatbot/financial_chatbot.py",
    title="Chatbot tài chính",
    icon="💬",
    url_path="financial_chatbot",
)

pg = st.navigation({
    "TRỢ LÝ AI KINH TẾ TÀI CHÍNH": [chatbot_page],
    "THÔNG TIN KINH TẾ": [market_news_page],
}, position="sidebar")

pg.run()

# Bỏ qua nút chat nổi trên page chatbot (tránh 2 khung chat chồng nhau).
if pg.url_path != chatbot_page.url_path:
    FloatingChat().render()
```

Điểm cần lưu ý:

- `url_path="financial_chatbot"` là định danh route; dùng nó để so sánh khi quyết
  định render `FloatingChat`.
- `FloatingChat().render()` render cho **mọi page**, nên phải có guard
  `pg.url_path != chatbot_page.url_path` để ẩn nút nổi trên page chatbot.

## 4. Page — `pages/chatbot/financial_chatbot.py`

Luồng render theo thứ tự trong file:

| Dòng | Việc làm |
|---|---|
| 10 | `MarkDown("Hỏi đáp kinh tế, thị trường Việt Nam", font_size="20px").render()` — tiêu đề |
| 13 | `state = ChatState()` — tạo đối tượng state |
| 16 | `render_messages(state.messages())` — vẽ lịch sử hội thoại |
| 19 | `if prompt := st.chat_input(...)` — nhận input |
| 21 | `state.append_user(prompt)` — lưu tin user vào history |
| 22-23 | Vẽ bong bóng `user` cho câu vừa gửi |
| 26-27 | Vẽ bong bóng `assistant` + `st.write_stream(response_generator())` |
| 30 | `state.append_assistant(response)` — lưu câu trả lời vào history |

Page **không** tự render bong bóng chat hay tự sinh câu trả lời — việc vẽ giao cho
`render_messages`, việc sinh chữ giao cho `response_generator`.

## 5. Component — `components/chat/chatbot/`

### 5.1 `state.py` — `ChatState`

Bọc state khung chat trong `st.session_state`.

| Phương thức | Trách nhiệm |
|---|---|
| `messages()` | Trả về danh sách tin nhắn; tạo list rỗng ở lần render đầu |
| `append_user(content)` | Thêm tin `{"role": "user", ...}` vào lịch sử |
| `append_assistant(content)` | Thêm tin `{"role": "assistant", ...}` vào lịch sử |

Khóa `session_state` dùng chung: `MESSAGES_KEY = "messages"` (một khung chat duy
nhất nên không cần tiền tố theo `key` như `floating_chat`).

### 5.2 `view.py` — `render_messages()`

```python
def render_messages(messages: list[dict]) -> None:
    for message in messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
```

Nhận `messages` làm tham số (không tự đọc state) → chỉ vẽ. Vì Streamlit xoá sạch
UI rồi chạy lại toàn file mỗi rerun, hàm này phải vẽ lại toàn bộ lịch sử ở đầu mỗi
lần chạy.

### 5.3 `styles.py` & `__init__.py`

- `styles.py` — asset CSS của khung chat (hiện đang rỗng, chưa dùng).
- `__init__.py` — re-export `ChatState` để `from components.chat.chatbot import ChatState` hoạt động.

## 6. Integration — `applications/financial_chatbot/integrations/text_generator.py`

```python
def response_generator():
    response = "Xin chào, bạn có thể hỏi tôi về kinh tế, tài chính Việt Nam?"
    for word in response.split():
        yield word + " "
        time.sleep(0.05)
```

- Là **generator**: `yield` từng từ → `st.write_stream` đẩy ra UI theo kiểu chạy chữ.
- Hiện là **mock**: câu trả lời cố định, **không** phụ thuộc `prompt` người dùng.
- Thuộc tầng `integrations` (sinh câu trả lời), không phải `components` (UI).

## 7. Mô hình rerun (luồng tương tác)

Streamlit **chạy lại toàn bộ file** mỗi lần có tương tác widget (ở đây là gõ Enter
vào `st.chat_input`), rồi gửi kết quả render về browser.

Một lượt gửi tin:

1. Rerun toàn file.
2. Dòng 16 vẽ lại **lịch sử cũ** (chưa gồm câu mới, vì `append` ở dòng 21 chạy sau).
3. `st.chat_input` trả về câu vừa gõ → khối `if` chạy.
4. Dòng 21 thêm câu mới vào history.
5. Dòng 22-23 vẽ bong bóng `user` cho câu mới.
6. Dòng 26-27 mở bong bóng `assistant`, stream câu trả lời; `st.write_stream` trả về
   text đầy đủ (gán `response`).
7. Dòng 30 lưu câu trả lời vào history.
8. Hết file → Streamlit chờ tương tác kế tiếp.

Vì sao **không** hiện trùng tin nhắn:

- Trong cùng một rerun, `render_messages` (dòng 16) chạy **trước** `append_user`
  (dòng 21) → hai chỗ vẽ không giao nhau (dòng 16 lo lịch sử cũ, dòng 22-23 lo câu mới).
- Giữa các rerun, UI bị xoá và vẽ lại từ đầu → không cộng dồn.

Nếu đảo thứ tự (append trước render) thì câu mới sẽ bị vẽ 2 lần trong cùng rerun.

## 8. Trạng thái hiện tại & TODO

- **Mock**: `response_generator()` trả câu cố định, chưa dùng `prompt`, chưa nối
  graph/`LLMClient`.
- **Chưa persist**: page không ghi `conversation` / `chat_session` / `messages`
  xuống Lakebase (khác `floating_chat`).
- **Chưa tách controller**: `st.chat_input` + stream + lưu state còn nằm trong page.
- **Import thừa**: `import random` và `import time` trong page hiện không còn dùng
  (logic dùng `time` đã chuyển vào `text_generator.py`).
- **`styles.py`** đang rỗng, chưa có asset CSS.
