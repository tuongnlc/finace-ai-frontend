# Suggestion Button — Nút câu hỏi gợi ý

Tài liệu mô tả component `SuggestionButton`
(`components/chat/chatbot/suggestion_button.py`): các **nút câu hỏi gợi ý** hiển thị
khi user mở một cuộc chat mới, giúp user bấm nhanh thay vì tự gõ.

## 1. Tổng quan

- Mục đích: hiển thị vài câu hỏi mẫu dưới dạng **nút xếp dọc, căn trái** ở đầu khung
  chat. User bấm một nút → câu hỏi tương ứng được **đưa vào hàng chờ** để luồng chính
  xử lý như một câu hỏi gõ tay.
- Component **không tự gọi graph / service**; nó chỉ **đẩy câu hỏi vào session_state**
  rồi để caller (page) xử lý.
- Vì sao cần "hàng chờ": `st.chat_input` **không set được giá trị bằng code**, nên
  không thể nhồi câu hỏi vào ô input. Thay vào đó nút ghi câu hỏi vào `session_state`,
  lần rerun kế tiếp page đọc ra và chạy y như user gõ tay.

## 2. Vị trí & phụ thuộc

```
components/chat/chatbot/suggestion_button.py   # component (file này)
pages/chatbot/financial_chatbot.py             # nơi dùng
```

- Phụ thuộc duy nhất: `streamlit` (`st.button`, `st.container`, `st.markdown`,
  `st.session_state`). Không phụ thuộc tầng `applications/` hay `shared/`.

## 3. API — class `SuggestionButton`

| Thành viên | Kiểu | Ý nghĩa |
| --- | --- | --- |
| `SuggestionButton(questions)` | `__init__` | Nhận `questions: list[str]` — danh sách câu hỏi gợi ý |
| `_queue_prompt(question)` | callback | Ghi câu hỏi vào `st.session_state[PENDING_PROMPT_KEY]` |
| `render()` | render | Vẽ CSS + các nút, mỗi câu hỏi một nút |

```python
class SuggestionButton:
    def __init__(self, questions: list[str]) -> None:
        self.questions = questions

    def _queue_prompt(self, question: str) -> None:
        """Callback của nút: đẩy câu hỏi vào hàng chờ để xử lý ở lần rerun kế tiếp."""
        st.session_state[PENDING_PROMPT_KEY] = question

    def render(self) -> None:
        """Vẽ các nút câu hỏi gợi ý, mỗi câu hỏi một nút xếp dọc, căn trái."""
        st.markdown(STYLES, unsafe_allow_html=True)
        with st.container(key=CONTAINER_KEY):
            for index, question in enumerate(self.questions):
                st.button(
                    question,
                    key=f"suggestion_{index}",
                    on_click=self._queue_prompt,
                    args=(question,),
                )
```

## 4. Hằng số

| Hằng số | Giá trị | Ý nghĩa |
| --- | --- | --- |
| `PENDING_PROMPT_KEY` | `"pending_prompt"` | Khóa session_state giữ câu hỏi đang chờ xử lý. **Được export ra ngoài** để page đọc lại. |
| `CONTAINER_KEY` | `"suggestion_buttons"` | Key của `st.container` bọc các nút, dùng để scope CSS riêng. |
| `STYLES` | chuỗi `<style>` | CSS chỉnh nút: căn trái, hộp vừa text, chữ nhỏ. |

## 5. Styling (CSS)

```css
/* Streamlit gắn class "st-key-<key>" lên container, dùng nó để chỉ style nút gợi ý. */
[class*="st-key-suggestion_buttons"] button {
    width: auto !important;
    font-size: 0.8rem !important;
    padding: 0.25rem 0.7rem !important;
    min-height: 0 !important;
}
```

- **Vấn đề trước đây**: dùng `width="stretch"` khiến nút kéo **full chiều ngang**, mà
  text trong `st.button` luôn **căn giữa** → chữ nằm giữa màn hình.
- **Cách sửa**:
  - Bỏ `width="stretch"` → nút co theo nội dung, tự **căn trái**.
  - `width: auto` + padding gọn `0.25rem 0.7rem` → **hộp ôm vừa text**.
  - `font-size: 0.8rem` → **chữ nhỏ lại**.
- **Phạm vi CSS**: bọc nút trong `st.container(key=CONTAINER_KEY)` → Streamlit sinh class
  `st-key-suggestion_buttons`; selector `[class*="st-key-suggestion_buttons"] button`
  chỉ nhắm đúng nút gợi ý, **không ảnh hưởng** các `st.button` khác trong app.

## 6. Luồng hoạt động khi user bấm nút

```
User bấm nút "Tin tức thị trường..."
   │
   ▼
on_click = _queue_prompt(question)
   │  st.session_state["pending_prompt"] = question
   ▼
Streamlit rerun toàn bộ trang
   │
   ▼
Page đọc: pending_prompt = st.session_state.pop("pending_prompt", None)
   │  (pop → nút biến mất sau khi chọn)
   ▼
if prompt := (pending_prompt or chat_prompt):  →  _handle_prompt(prompt)
```

Điểm cần lưu ý: callback `on_click` chạy **trước** khi script thực thi lại, nên tại thời
điểm bấm nút **chưa có** biến `prompt`. Vì vậy nút **không** lưu DB / gọi graph — nó chỉ
ghi `session_state`, và việc xử lý thật diễn ra ở lần rerun kế tiếp trong `_handle_prompt`.

## 7. Cách dùng trong page

```python
# Câu hỏi gợi ý hiển thị khi bắt đầu một cuộc chat mới.
SUGGESTED_QUESTIONS = [
    "Tin tức thị trường chứng khoán ngày hôm nay?",
    "Tra cứu thông tin mã cổ phiếu PVT",
    "Top doanh nghiệp có chỉ số P/E cao nhất trên thị trường",
    "Doanh thu công ty HSG?",
]

# Lấy câu hỏi do nút gợi ý đẩy vào (nếu có) TRƯỚC khi vẽ nút để nút ẩn ngay sau khi chọn.
pending_prompt = st.session_state.pop(PENDING_PROMPT_KEY, None)

# Hiển thị câu hỏi gợi ý khi chưa có lượt chat nào và chưa có câu hỏi đang chờ.
if not state.messages() and pending_prompt is None:
    SuggestionButton(SUGGESTED_QUESTIONS).render()

chat_prompt = st.chat_input("Nhập câu hỏi của bạn...")

# Cả nút gợi ý và chat_input đi qua cùng một handler.
if prompt := (pending_prompt or chat_prompt):
    _handle_prompt(prompt)
```

- Nút chỉ hiện khi **chat còn trống** (`not state.messages()`) và **không có câu hỏi đang
  chờ** (`pending_prompt is None`) → tránh nhấp nháy nút trong lúc xử lý.
- `pop` (thay cho `get`) đảm bảo câu hỏi chỉ được xử lý **một lần** và khối nút **ẩn ngay**
  sau khi user chọn.

## 8. Ghi chú

- Component này **thuần UI**: chỉ phụ thuộc `st.session_state` qua hằng
  `PENDING_PROMPT_KEY`. Muốn dùng ở màn hình khác chỉ cần truyền danh sách câu hỏi và đọc
  lại cùng khóa đó.
- `key=f"suggestion_{index}"` đảm bảo mỗi nút có key riêng (Streamlit yêu cầu key duy nhất
  khi có nhiều widget cùng loại).
