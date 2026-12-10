# Session State trong Floating Chat

Tài liệu mô tả cách `st.session_state` được dùng trong khung chat nổi
(`components/chat/floating_chat/`): gồm **những key nào**, mỗi key **lưu gì**, **vòng đời**,
và **vai trò** của nó trong luồng chat.

Phạm vi: chỉ `st.session_state`. Các chủ đề khác có tài liệu riêng: luồng chat/LLM
(`chat_flow.MD`), render UI (`render.MD`), cache (`cache_process.MD`), CSS (`styles.MD`).

## 1. `st.session_state` là gì

- Streamlit **chạy lại toàn bộ script mỗi lần user tương tác**. Biến local, biến trong thân
  hàm… đều **bị reset** ở mỗi lần rerun.
- `st.session_state` là một **dict bền**, tồn tại **qua các lần rerun**, và **riêng cho mỗi
  user session** (mỗi tab/trình duyệt là một session độc lập).
- Trong floating chat, đây là **nơi duy nhất giữ trạng thái hội thoại** giữa các rerun:
  id session/conversation, lịch sử tin nhắn, cờ câu hỏi đang chờ, nội dung ô nhập.
- Vòng đời: sống tới khi **user refresh page / đóng tab**; khi đó session_state mất sạch →
  phiên chat mới được tạo lại từ đầu (UUID mới, lịch sử rỗng).

> Phân biệt: `session_state` là **per-user** (mỗi user một bản), khác với
> `@st.cache_resource` / `@st.cache_data` là **toàn app** (dùng chung mọi user). Chi tiết
> xem `cache_process.MD`.

## 2. Tổng quan các key

Định nghĩa tập trung trong `ChatState` (`state.py`) và `floating_chat.py`:

| Hằng số | Chuỗi khóa | Lưu gì | Ai set | Ai đọc | Khi nào bị xoá |
|---|---|---|---|---|---|
| `INPUT_KEY` | `floating_chat_input` | Nội dung user đang gõ trong ô nhập | widget `st.text_input` (tự) | `_on_submit` | Set `""` sau khi submit |
| `MESSAGES_KEY` | `floating_chat_messages` | Lịch sử tin nhắn hiển thị (`list[dict]`) | `messages()` (lazy init) | vòng lặp render | Chỉ khi refresh/tab đóng |
| `SESSION_ID_KEY` | `floating_chat_session_id` | UUID Chat Session | `ensure_session()` | `ensure_session()` (kiểm tra sớm) | Chỉ khi refresh/tab đóng |
| `CONVERSATION_ID_KEY` | `floating_chat_conversation_id` | UUID Conversation | `ensure_session()` | `_save_user_message()` | Chỉ khi refresh/tab đóng |
| `PENDING_KEY` | `floating_chat_pending` | Câu hỏi đang chờ xử lý | `ask()` | `pending_question()` | Pop trong `query_understand_answer()` và `finish_answer()` |
| `HISTORY_KEY` | `floating_chat_history` | Chỉ là key của `st.container` (neo CSS) | Streamlit | CSS / Streamlit | — |
| `FORM_KEY` | `floating_chat_form` | Chỉ là key của `st.form` | Streamlit | Streamlit | — |

**Key cố định, không đổi theo page**: vì mỗi page chỉ có **một** khung chat, nên các tên khóa
là hằng số. Nếu đặt hai `FloatingChat()` trên cùng một page sẽ **trùng key** → xung đột state.

## 3. Chi tiết từng key

### 3.1 `INPUT_KEY` — nội dung ô nhập

- Là `key` của `st.text_input`, đồng thời là key trong `session_state`. Khi widget có `key`,
  Streamlit **tự đồng bộ giá trị vào `session_state[key]`** — nên không cần `on_change` để
  đọc nội dung đang gõ.
- `_on_submit` đọc: `st.session_state.get(self.state.INPUT_KEY) or ""` rồi `strip()`.
- Sau khi gửi, callback **xoá ô nhập** bằng `st.session_state[self.state.INPUT_KEY] = ""`.
- Đây là key **duy nhất vừa là widget key vừa bị code ghi trực tiếp**.

### 3.2 `MESSAGES_KEY` — lịch sử tin nhắn

- Được khởi tạo **lazy** trong `messages()`: nếu chưa có thì tạo list với một tin `assistant`
  = `DEFAULT_GREETING` ("Chào bạn! Tôi có thể giúp gì cho bạn?").
- Mỗi phần tử: `{"role": "user" | "assistant", "content": str}`.
- Là **nguồn hiển thị duy nhất** của lịch sử: render chỉ **đọc lại và vẽ**, không tự thêm.
  Tin được ghi thêm bởi:
  - `ask()` → append tin `user` (trong callback).
  - `finish_answer()` → append tin `assistant` (sau khi stream xong).
- Tồn tại suốt phiên; chỉ mất khi refresh/tab đóng. Tin `assistant` **chưa persist DB** —
  chỉ nằm ở đây (xem `chat_flow.MD`).

### 3.3 `SESSION_ID_KEY` & `CONVERSATION_ID_KEY` — định danh phiên

- Được sinh **một lần** trong `ensure_session()` bằng `uuid4()`, kèm `created_timestamp`.
- `ensure_session()` **thoát sớm** nếu `SESSION_ID_KEY` đã có → nhờ đó Conversation + Chat
  Session chỉ được **tạo đúng một lần cho mỗi phiên** (dù hàm được gọi ở mỗi lần submit).
- `CONVERSATION_ID_KEY` được đọc trong `_save_user_message()` để gắn mỗi tin user vào đúng
  `conversation_id` (một conversation chứa nhiều message).
- Hai id này là **cầu nối giữa session_state và DB**; mất khi refresh → phiên mới, id mới.

### 3.4 `PENDING_KEY` — cờ "câu hỏi đang chờ"

- Đặt trong `ask()`: `st.session_state[self.PENDING_KEY] = user_input`.
- Đọc trong render qua `pending_question()` (`return st.session_state.get(PENDING_KEY)`).
- Là **cờ "một lần"**: bị `pop` trong `query_understand_answer()` (khối `finally`, dù thành
  công hay lỗi) và trong `finish_answer()` → fragment rerun nhiều lần cũng **không gọi LLM
  lặp**.
- Đây là **cơ chế bàn giao giữa callback và render** — xem mục 4.

### 3.5 `HISTORY_KEY` & `FORM_KEY` — widget key (không lưu dữ liệu chat)

- `HISTORY_KEY` là `key` của `st.container(height=320, ...)`. Chủ yếu dùng làm **neo CSS**
  (Streamlit sinh class `st-key-<key>`, ghép vào `STYLES` qua token `FLOATING_CHAT_HISTORY_KEY`).
- `FORM_KEY` là `key` của `st.form` → định danh form để Streamlit scope widget state bên trong.
- Cả hai **không lưu** trạng thái hội thoại (id, tin nhắn, pending).

## 4. `session_state` là cầu nối callback → render

Điểm quan trọng: **callback `on_click` không gọi LLM** (callback chạy trước khi UI dựng, không
hiển thị được spinner/stream). Vì vậy app dùng `session_state` để **chuyển việc** sang bước
render — chủ yếu qua `PENDING_KEY`.

```
[Callback] _on_submit()            → ghi vào session_state
   ├─ ask(): MESSAGES_KEY += tin user, PENDING_KEY = user_input
   └─ INPUT_KEY = ""               (xoá ô nhập)
        │
        ▼  (cùng một lần rerun, Streamlit chạy lại _render_chat)
[Render] _render_chat()            → đọc từ session_state
   ├─ for m in MESSAGES_KEY         (đã có tin user)
   ├─ pending_question() != None → query_understand_answer()  (pop PENDING_KEY)
   └─ stream final_answer() → finish_answer(): MESSAGES_KEY += tin assistant
```

- Nếu không có `session_state`, các giá trị (câu hỏi chờ, tin vừa gửi) sẽ **mất** giữa
  callback và render vì chúng là hai lần thực thi khác nhau của thân hàm.
- Ngoài chat, `SESSION_ID_KEY` / `CONVERSATION_ID_KEY` cũng là dữ liệu session_state được
  callback đọc (trong `ask` → `_save_user_message`) lúc ghi DB.

## 5. Vòng đời một phiên chat

```
User mở app / refresh (session mới, session_state rỗng)
  └─ render lần đầu: messages() tạo MESSAGES_KEY = [greeting]

User gửi tin nhắn lần 1 → _on_submit
  ├─ ensure_session(): chưa có SESSION_ID_KEY
  │     → tạo CONVERSATION_ID_KEY + SESSION_ID_KEY (UUID mới, ghi DB 1 lần)
  ├─ ask(): MESSAGES_KEY += tin user ; PENDING_KEY = user_input
  └─ INPUT_KEY = ""

Render → query_understand_answer() pop PENDING_KEY → stream → finish_answer()
  └─ MESSAGES_KEY += tin assistant

User gửi tin nhắn lần 2, 3…
  ├─ ensure_session() thoát sớm (đã có SESSION_ID_KEY → không ghi DB lại)
  ├─ ask(): tái dùng cùng CONVERSATION_ID_KEY → ghi message vào cùng conversation
  └─ PENDING_KEY lại được set/đọc/pop như trên

User refresh / đóng tab → session_state mất sạch
  → phiên sau: UUID mới, MESSAGES_KEY khởi tạo lại từ greeting
```

## 6. Phạm vi & tính cô lập

| Đối tượng | Phạm vi | Ảnh hưởng |
|---|---|---|
| `st.session_state` | **Riêng từng user** | Mỗi user có lịch sử/id riêng; không rò rỉ sang user khác |
| Key tên cố định | Theo **session** | Một khung chat mỗi page; đặt 2 khung cùng page sẽ trùng key |
| Resource/data cache | **Toàn app** | Dùng chung mọi user (xem `cache_process.MD`) |

Nhờ tách hai phạm vi: **service/client dùng chung (cache toàn app)**, còn **trạng thái hội
thoại tách biệt per-user (session_state)**.

## 7. Ghi chú kỹ thuật

- **`INPUT_KEY` là widget key kiêm state**: ghi `""` vào nó sẽ **clear ô nhập** trên UI lần
  render kế tiếp — không cần thao tác DOM.
- **Khởi tạo lazy**: `MESSAGES_KEY` (và giá trị mặc định của `INPUT_KEY`) chỉ được tạo khi
  truy cập lần đầu → tránh đụng key không tồn tại.
- **`PENDING_KEY` "một lần"**: luôn được `pop` sau khi dùng (kể cả khi lỗi) → chống gọi LLM
  lặp khi fragment tự rerun.
- **Đổi tên key phải đồng bộ**: `HISTORY_KEY` khớp token `FLOATING_CHAT_HISTORY_KEY` trong
  `styles.py`; đổi tên mà không cập nhật CSS sẽ mất style của khối lịch sử.
- **Không nhầm với cache**: session_state **không** tự hết hạn theo thời gian và **không**
  chia sẻ giữa các user; nó chỉ mất khi session kết thúc.
- **Thanh lọc thủ công**: ngoài cơ chế `pop` của `PENDING_KEY`, code hiện không dùng
  `st.session_state.clear()` hay xoá key nào khác.
