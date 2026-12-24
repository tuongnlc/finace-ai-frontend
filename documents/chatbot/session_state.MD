# Session State trong Chatbot tài chính

Tài liệu ngắn mô tả `st.session_state` của page chatbot
(`pages/chatbot/financial_chatbot.py` + `components/chat/chatbot/state.py`):
nó được **tạo thế nào** và **thay đổi ra sao mỗi lần chat**.

## 1. `st.session_state` là gì

- Streamlit **chạy lại toàn bộ file** mỗi lần user tương tác → biến thường **bị reset**.
- `st.session_state` là một **dict bền**, giữ giá trị **qua các lần rerun** và **riêng cho
  mỗi user** (mỗi tab là một session độc lập).
- Nó mất sạch khi user **refresh / đóng tab** → phiên mới bắt đầu lại từ đầu.

Trong chatbot, session_state giữ **3 key**:

| Hằng số | Khóa | Lưu gì |
|---|---|---|
| `MESSAGES_KEY` | `messages` | Lịch sử tin nhắn (`list[dict]`) |
| `SESSION_ID_KEY` | `chat_session` | UUID phiên chat |
| `CONVERSATION_ID_KEY` | `conversation_id` | UUID cuộc hội thoại |

## 2. Được tạo thế nào

- **`messages`**: tạo **lazy** trong `ChatState.messages()` — lần đầu truy cập nếu chưa có thì
  tạo `[]`. Được gọi ở đầu mỗi lần render (`render_messages(state.messages())`).
- **`chat_session`** và **`conversation_id`**: **chưa có** khi mở page. Chỉ được tạo khi user
  **ấn Gửi câu hỏi đầu tiên**, trong callback `_on_submit()`:

```python
def _on_submit() -> None:
    # Case 1: User không chọn old conversation -> bắt đầu cuộc chat mới.
    if state.session_id is None:
        session_id = uuid4()
        conversation_id = uuid4()

        # Tạo conversation trước (kèm session_id), tạo chat session sau (kèm conversation_id)
        # Hai bảng tham chiếu chéo nhau.
        _get_conversation_service().create_conversation(
            conversation_id=conversation_id,
            session_id=session_id,
        )
        _get_session_service().create_sessions(
            session_id=session_id,
            conversation_id=conversation_id,
        )

        state.set_session(session_id)           # ghi UUID vào session_state["chat_session"]
        state.set_conversation(conversation_id) # ghi UUID vào session_state["conversation_id"]
```

Tức là: `_on_submit()` sinh sẵn `session_id` + `conversation_id` (bằng `uuid4()`), hỏi service
tạo cả hai bản ghi trong DB với tham chiếu chéo, rồi `set_session()` / `set_conversation()`
lưu UUID vào session_state.

## 3. Thay đổi ra sao mỗi lần chat

Mỗi lần user ấn Gửi, Streamlit chạy lại file và thực hiện **2 bước**:

1. **Callback `_on_submit`** (chạy trước khi dựng UI):
   - Lần gửi **đầu**: `chat_session` và `conversation_id` chưa có → tạo mới cả conversation
     lẫn session và lưu.
   - Các lần **sau**: đã có `chat_session` → **bỏ qua**, không tạo lại.
2. **Render** (khối `if prompt := st.chat_input(...)`):
   - `append_user(prompt)` → thêm tin `user` vào `messages`.
   - stream câu trả lời ra UI.
   - `append_assistant(response)` → thêm tin `assistant` vào `messages`.

Tóm tắt diễn biến:

| Thời điểm | `messages` | `chat_session` | `conversation_id` |
|---|---|---|---|
| Mở page | `[]` (tạo lazy) | chưa có | chưa có |
| Gửi tin 1 | `+ user`, `+ assistant` | **tạo mới** (ghi DB 1 lần) | **tạo mới** (ghi DB 1 lần) |
| Gửi tin 2, 3… | `+ user`, `+ assistant` | giữ nguyên (không tạo lại) | giữ nguyên (không tạo lại) |
| Refresh / đóng tab | mất | mất → phiên mới | mất → phiên mới |

**Vì sao session/conversation chỉ tạo một lần?** Vì session_state **bền qua các rerun**: lần gửi
đầu lưu `chat_session` (và `conversation_id`) lại, các lần sau guard `state.session_id is None`
thấy đã có id nên không tạo nữa. Chỉ khi refresh/đóng tab (mất session_state) thì phiên mới mới
được tạo.

## 4. Ghi chú

- Cũng có **một key cấp toàn app**: `_get_session_service()` và `_get_conversation_service()`
  bọc `@st.cache_resource` để `ChatSessionService` / `ConversationService` chỉ khởi tạo một lần,
  dùng chung mọi user (khác với session_state là per-user).
- `ChatState` chỉ **đọc/ghi session_state**, không chứa nghiệp vụ tạo session/conversation —
  việc tạo nằm ở tầng service/client.
