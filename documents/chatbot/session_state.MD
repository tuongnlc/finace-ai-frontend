# Session State trong Chatbot tài chính

Tài liệu ngắn mô tả `st.session_state` của page chatbot
(`pages/chatbot/financial_chatbot.py` + `components/chat/chatbot/state.py`):
nó được **tạo thế nào** và **thay đổi ra sao mỗi lần chat**.

## 1. `st.session_state` là gì

- Streamlit **chạy lại toàn bộ file** mỗi lần user tương tác → biến thường **bị reset**.
- `st.session_state` là một **dict bền**, giữ giá trị **qua các lần rerun** và **riêng cho
  mỗi user** (mỗi tab là một session độc lập).
- Nó mất sạch khi user **refresh / đóng tab** → phiên mới bắt đầu lại từ đầu.

Trong chatbot, session_state chỉ giữ **2 key**:

| Hằng số | Khóa | Lưu gì |
|---|---|---|
| `MESSAGES_KEY` | `messages` | Lịch sử tin nhắn (`list[dict]`) |
| `SESSION_ID_KEY` | `chat_session` | UUID phiên chat |

## 2. Được tạo thế nào

- **`messages`**: tạo **lazy** trong `ChatState.messages()` — lần đầu truy cập nếu chưa có thì
  tạo `[]`. Được gọi ở đầu mỗi lần render (`render_messages(state.messages())`).
- **`chat_session`**: **chưa có** khi mở page. Chỉ được tạo khi user **ấn Gửi câu hỏi đầu tiên**,
  trong callback `_on_submit()`:

```python
def _on_submit() -> None:
    if state.session_id is None:          # lần gửi đầu → chưa có session
        session = _get_session_service().create_sessions()
        state.set_session(session.id)     # ghi UUID vào session_state["chat_session"]
```

Tức là: `_on_submit()` hỏi service tạo session (ghi DB), rồi `set_session()` lưu UUID trả về
vào session_state.

## 3. Thay đổi ra sao mỗi lần chat

Mỗi lần user ấn Gửi, Streamlit chạy lại file và thực hiện **2 bước**:

1. **Callback `_on_submit`** (chạy trước khi dựng UI):
   - Lần gửi **đầu**: `chat_session` chưa có → tạo session mới và lưu.
   - Các lần **sau**: đã có `chat_session` → **bỏ qua**, không tạo lại.
2. **Render** (khối `if prompt := st.chat_input(...)`):
   - `append_user(prompt)` → thêm tin `user` vào `messages`.
   - stream câu trả lời ra UI.
   - `append_assistant(response)` → thêm tin `assistant` vào `messages`.

Tóm tắt diễn biến:

| Thời điểm | `messages` | `chat_session` |
|---|---|---|
| Mở page | `[]` (tạo lazy) | chưa có |
| Gửi tin 1 | `+ user`, `+ assistant` | **tạo mới** (ghi DB 1 lần) |
| Gửi tin 2, 3… | `+ user`, `+ assistant` | giữ nguyên (không tạo lại) |
| Refresh / đóng tab | mất | mất → phiên mới |

**Vì sao session chỉ tạo một lần?** Vì session_state **bền qua các rerun**: lần gửi đầu lưu
`chat_session` lại, các lần sau guard `state.session_id is None` thấy đã có id nên không tạo
nữa. Chỉ khi refresh/đóng tab (mất session_state) thì phiên mới mới được tạo.

## 4. Ghi chú

- Cũng có **một key cấp toàn app**: `_get_session_service()` bọc `@st.cache_resource` để
  `ChatSessionService` chỉ khởi tạo một lần, dùng chung mọi user (khác với session_state
  là per-user).
- `ChatState` chỉ **đọc/ghi session_state**, không chứa nghiệp vụ tạo session — việc tạo
  session nằm ở tầng service/client.
