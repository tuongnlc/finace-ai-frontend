# Render Chat trong Floating Chat

Tài liệu tập trung vào **cơ chế render** khung chat nổi: ai gọi ai, thứ tự render,
tại sao dùng `@st.fragment`, và luồng dựng tin nhắn/stream câu trả lời.

Phạm vi: chỉ phần **view/render** trong `components/chat/floating_chat/floating_chat.py`
(+ phần state liên quan trực tiếp tới render ở `state.py`). Các chủ đề khác đã có tài liệu
riêng: tổng quan component, CSS, cache, ghi DB.

## 1. Điểm vào — `FloatingChat.render()`

`render()` là hàm duy nhất được gọi từ entrypoint (`app.py`,
`FloatingChat().render()` sau `pg.run()`). Nó làm 3 việc theo thứ tự:

```python
def render(self) -> None:
    history_class = f"st-key-{HISTORY_KEY}"
    styles = STYLES.replace("FLOATING_CHAT_HISTORY_KEY", history_class)
    st.markdown(styles, unsafe_allow_html=True)     # 1. inject CSS
    st.html(VIEWPORT_SCRIPT, unsafe_allow_javascript=True)  # 2. inject JS
    self._render_chat()                             # 3. dựng UI chat
```

| Bước | Việc | Vì sao |
|---|---|---|
| 1 | Inject `STYLES` (`<style>`) | Nút nổi + layout popover không có sẵn trong Streamlit |
| 2 | Inject `VIEWPORT_SCRIPT` (`<script>`) | Set biến CSS viewport cho mobile (bàn phím ảo) |
| 3 | Gọi `_render_chat()` | Dựng popover + lịch sử + form |

Lưu ý: CSS/JS inject ở `render()` (tầng ngoài fragment), nên **chỉ chạy lại khi cả page
rerun**, không chạy lại mỗi lần tương tác chat. Chi tiết CSS/JS xem `styles.MD`.

## 2. `@st.fragment` — vì sao và ảnh hưởng

`_render_chat()` được bọc:

```python
@st.fragment
def _render_chat(self) -> None:
    ...
```

- Streamlit mặc định **rerun toàn bộ script** mỗi tương tác. Bọc `@st.fragment` giới hạn:
  tương tác trong khung chat (gõ text, bấm Gửi) chỉ **rerun riêng fragment**, không chạy lại
  page → tránh reload cả trang mỗi lần gửi.
- Hệ quả quan trọng: mọi thứ **bên trong** `_render_chat` chạy lại mỗi lần fragment rerun,
  gồm cả phần chạy Query Understand và stream LLM. Vì vậy cần cơ chế `PENDING_KEY` để
  **không gọi LLM lặp lại** (xem mục 5).
- CSS/JS ở `render()` nằm ngoài fragment → không bị inject lại trong các lần fragment rerun.

## 3. Cấu trúc UI được render

```
st.popover("💬")                                   ← nút nổi, bung ra khung chat
├── st.markdown("### {title}")                     ← tiêu đề
├── st.container(height=320, key=HISTORY_KEY)      ← khối lịch sử chat (cuộn dọc)
│     ├── vòng lặp messages()  → st.chat_message(role).write(content)
│     ├── [nếu có câu hỏi chờ] query_understand_answer()
│     └── [nếu có result]  st.chat_message("assistant") + st.write_stream(...)
└── st.form(key=FORM_KEY)
      ├── cột trái : st.text_input(key=INPUT_KEY)
      └── cột phải : st.form_submit_button("Gửi", on_click=self._on_submit)
```

- `HISTORY_KEY = "floating_chat_history"`, `FORM_KEY = "floating_chat_form"` là key **cố định**
  (mỗi page chỉ có một khung chat). `HISTORY_KEY` cũng là neo cho CSS (class `st-key-...`).
- `st.container(height=320, ...)` đặt chiều cao cố định trên desktop; trên mobile CSS ghi đè
  để khối này giãn theo không gian còn lại.

## 4. Render lịch sử tin nhắn

```python
with st.container(height=320, key=HISTORY_KEY):
    for message in self.state.messages():
        with st.chat_message(message["role"]):
            st.write(message["content"])
```

- `state.messages()` khởi tạo danh sách với một tin `assistant` = `DEFAULT_GREETING`
  ("Chào bạn! Tôi có thể giúp gì cho bạn?") nếu chưa có, rồi trả về list.
- Mỗi phần tử là `{"role": "user" | "assistant", "content": str}` → render bằng
  `st.chat_message(role)` + `st.write(content)`.
- Đây là **nguồn hiển thị duy nhất** của lịch sử: tin user được append trong `_on_submit`,
  tin assistant được append trong `finish_answer`. Render chỉ đọc lại và vẽ, không tự thêm.

## 5. Render câu trả lời: pending → Query Understand → stream

Đây là phần phức tạp nhất của fragment. Sau khi vẽ xong lịch sử, fragment xử lý câu hỏi
đang chờ (nếu có) rồi stream câu trả lời — **tất cả trong cùng một lần render**.

### Bước 1 — Query Understand

```python
result = None
if self.state.pending_question():
    try:
        result = self.state.query_understand_answer()
    except Exception as exc:
        st.error("Xin lỗi, hiện chưa lấy được câu trả lời. "
                 f"Vui lòng thử lại. ({type(exc).__name__}: {exc})")
```

- `pending_question()` đọc `PENDING_KEY` (được `ask()` đặt khi user bấm Gửi).
- `query_understand_answer()` chạy `QueryUnderstandClient.complete(...)` → trả
  `QueryUnderstandResult`, và **pop `PENDING_KEY` trong `finally`** (dù thành công hay lỗi)
  để lần render sau không gọi lại LLM.
- Không hiển thị `result` trực tiếp cho user; nó là dữ liệu trung gian cho bước 2.
- Lỗi (timeout/mạng/model) được bắt tại đây và hiện `st.error` thay vì treo im.

### Bước 2 — Stream câu trả lời

```python
if result:
    user_question = result.vietnamese_with_diacritics
    question_type = result.question_type
    try:
        with st.chat_message("assistant"):
            placeholder = st.empty()
            placeholder.markdown("⏳ Đang xử lý...")
            answer = st.write_stream(
                self.state.stream_answer(
                    user_question=user_question,
                    question_type=question_type,
                )
            )
            placeholder.empty()
        self.state.finish_answer(answer)
    except Exception as exc:
        st.error("Xin lỗi, hiện chưa lấy được câu trả lời. "
                 f"Vui lòng thử lại. ({type(exc).__name__}: {exc})")
```

Thứ tự render trong khối `st.chat_message("assistant")`:

1. Tạo `st.empty()` với text tạm "⏳ Đang xử lý...".
2. `st.write_stream(...)` vừa nhận iterator từ `stream_answer(...)` vừa **render dần** từng
   chunk ra UI, trả về **toàn bộ** text đã ghép khi kết thúc.
3. `placeholder.empty()` xoá text tạm.
4. `finish_answer(answer)` append `{"role": "assistant", "content": answer}` vào lịch sử và
   xoá nốt `PENDING_KEY`.

- `stream_answer` chỉ là cầu nối: `_get_llm_client().stream(user_question, question_type,
  prompt_template=_get_prompt_template())` trả về iterator.
- Sau `finish_answer`, tin assistant nằm trong `session_state` nên nếu fragment rerun lần nữa
  (không có pending), câu trả lời được vẽ lại từ vòng lặp lịch sử ở mục 4.

## 6. Form nhập và callback

```python
with st.form(key=FORM_KEY):
    text_column, button_column = st.columns([4, 1])
    with text_column:
        st.text_input("Tin nhắn", label_visibility="collapsed",
                      key=self.state.INPUT_KEY)
    with button_column:
        st.form_submit_button("Gửi", on_click=self._on_submit)
```

```python
def _on_submit(self) -> None:
    user_input = (st.session_state.get(self.state.INPUT_KEY) or "").strip()
    if not user_input:
        return
    self.state.ensure_session()
    self.state.ask(user_input)
    st.session_state[self.state.INPUT_KEY] = ""
```

- `st.form` gom ô nhập + nút; form chỉ submit khi bấm **Gửi** (không rerun mỗi lần gõ phím).
- `on_click` chạy **trước khi render** trong cùng lần rerun → khung chat cập nhật ngay,
  **không cần** gọi `st.rerun()`.
- Callback **không gọi LLM** (callback không hiển thị được spinner) — chỉ:
  1. `ensure_session()`: tạo Conversation + Chat Session ở lần gửi đầu (thoát sớm nếu đã có).
  2. `ask(user_input)`: append tin user vào lịch sử + ghi message vào DB + đặt `PENDING_KEY`.
  3. Xoá ô nhập.
- Việc gọi mạng thật (Query Understand + LLM) diễn ra ở **bước render fragment** ngay sau đó.

## 7. Trình tự tổng hợp

```
[User gõ + bấm Gửi]
        │
        ▼
_on_submit()  (callback, chạy TRƯỚC render)
  ├─ đọc + strip ô nhập (rỗng → bỏ qua)
  ├─ ensure_session()        # lần đầu: tạo conversation + chat_session
  ├─ ask(user_input)
  │    ├─ append {"role":"user", ...}   # vào session_state (để render)
  │    ├─ _save_user_message()          # POST DB
  │    └─ PENDING_KEY = user_input
  └─ xoá ô nhập
        │
        ▼
_render_chat()  (@st.fragment, cùng lần rerun)
  ├─ inject đã có sẵn ở render() (không lặp lại)
  ├─ vẽ st.popover + tiêu đề
  ├─ st.container(HISTORY_KEY)
  │    ├─ vẽ toàn bộ messages()  (gồm tin user vừa append)
  │    ├─ pending? → query_understand_answer() → result   (pop PENDING_KEY)
  │    └─ result? → st.chat_message("assistant") + st.write_stream(...)
  │                 → finish_answer(answer)  (append tin assistant)
  └─ st.form (ô nhập đã được xoá)
```

## 8. Xử lý lỗi và nhánh rỗng

| Tình huống | Xử lý |
|---|---|
| Lỗi Query Understand | `st.error` với tên exception + message; `PENDING_KEY` vẫn bị pop |
| Lỗi stream LLM | `st.error` tương tự; không append tin assistant |
| Ô nhập rỗng | `_on_submit` thoát sớm, không làm gì |
| `result` là `None` | nhánh `else` render `st.write("Chúng tôi tạm thời không thể hiểu câu trả lời của bạn")` |

> Lưu ý: nhánh `else` (`result` là `None`) **không có điều kiện "đang có câu hỏi chờ"**.
> Nghĩa là ở mọi lần render không có câu hỏi mới (kể cả lần đầu mở khung chat), dòng
> "Chúng tôi tạm thời không thể hiểu câu trả lời của bạn" cũng được ghi vào khối lịch sử.
> Đây là hành vi hiện tại của code cần lưu ý khi chỉnh sửa luồng render (xem mục 9).

## 9. Ghi chú kỹ thuật

- **Thứ tự render quan trọng**: lịch sử được vẽ **trước**, câu trả lời mới được stream
  **sau**, nên câu trả lời luôn xuất hiện dưới cùng, sau tin user.
- **`PENDING_KEY` là "cờ một lần"**: đặt khi bấm Gửi, bị pop trong `query_understand_answer`
  (finally) và trong `finish_answer`. Nhờ vậy fragment rerun nhiều lần cũng không gọi LLM
  lặp — chống "loop" gọi LLM khi fragment tự rerun.
- **Callback vs render**: `on_click` chạy trước render cùng lần rerun → không cần `st.rerun()`;
  nhưng vì callback không có spinner, mọi việc chờ mạng được đẩy sang bước render để hiển thị
  "⏳ Đang xử lý...".
- **`st.write_stream` trả về text đã ghép**: giá trị đó chính là nội dung được
  `finish_answer` lưu vào lịch sử, đảm bảo hiển thị và lưu trữ khớp nhau.
- **Nhánh `else` khi `result is None`**: như ghi ở mục 8, hiện luôn render thông báo
  "không thể hiểu". Khi sửa, cần phân biệt "không có câu hỏi chờ" với "hiểu thất bại".
- **Render một lần ở entrypoint**: `_render_chat` nằm ngoài `pg.run()` nên khung chat phủ
  lên mọi page; đổi `HISTORY_KEY` phải đồng bộ với CSS (token `FLOATING_CHAT_HISTORY_KEY`).
