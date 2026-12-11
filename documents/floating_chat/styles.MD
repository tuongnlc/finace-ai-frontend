# Styles trong Floating Chat

Tài liệu mô tả **CSS/JS dựng giao diện** cho khung chat nổi
(`components/chat/floating_chat/`): style cái gì, tại sao cần style theo cách đó, và
cơ chế thay placeholder class giữa Python ↔ CSS.

Nguồn:

- `components/chat/floating_chat/styles.py` — chuỗi `STYLES` (`<style>...</style>`).
- `components/chat/floating_chat/view.py` — chuỗi `VIEWPORT_SCRIPT` (`<script>...</script>`) set biến CSS cho mobile.

## 1. Vì sao phải style thủ công

Streamlit mặc định render mọi widget dưới dạng khối tài liệu theo luồng dọc. Floating
chat cần một **nút tròn cố định ở góc phải-dưới** và một **popover đổi layout theo màn
hình**, những thứ Streamlit không cung cấp sẵn. Vì vậy component tự inject CSS để:

- Ghim (position: fixed) và tạo hình nút tròn.
- Giới hạn kích thước khung chat trên desktop, chuyển thành toàn màn hình trên mobile.
- Đổi popover thành **flex column** trên mobile để vùng lịch sử chat giãn theo không
  gian còn lại, còn form nhập dính ở dưới.

## 2. Cách inject

Trong `FloatingChat.render()` (`floating_chat.py`):

```python
history_class = f"st-key-{HISTORY_KEY}"
styles = STYLES.replace("FLOATING_CHAT_HISTORY_KEY", history_class)
st.markdown(styles, unsafe_allow_html=True)
st.html(VIEWPORT_SCRIPT, unsafe_allow_javascript=True)
```

- `HISTORY_KEY = "floating_chat_history"` → Streamlit tự sinh class `st-key-floating_chat_history`
  cho `st.container(key=...)`.
- `STYLES` chứa token **`FLOATING_CHAT_HISTORY_KEY`**; code thay token này bằng class thật
  lúc runtime. Nhờ vậy CSS và widget luôn khớp nhau, đổi `HISTORY_KEY` là CSS tự đổi theo.
- `st.markdown(..., unsafe_allow_html=True)` để nhúng `<style>` (mặc định Streamlit chặn HTML thô).
- `st.html(..., unsafe_allow_javascript=True)` để chạy `<script>` set biến CSS viewport.

> Token phải được thay **trước khi** inject. Nếu quên, selector `.FLOATING_CHAT_HISTORY_KEY`
> sẽ không khớp class thật và layout mobile vỡ.

## 3. Cấu trúc DOM thật của popover Streamlit

CSS phải bám đúng cây DOM Streamlit sinh ra (không phải HTML ta viết). Với popover:

```
stPopover                                   (div[data-testid="stPopover"])
└── stPopoverButton                         (button tròn hiển thị 💬)
└── stPopoverBody                           (khung bung ra)
    └── stVerticalBlock                     (container chính, con trực tiếp)
        ├── stElementContainer              (title markdown)
        ├── stLayoutWrapper                 ← flex item chứa khối lịch sử
        │   └── .st-key-floating_chat_history   (st.container key=HISTORY_KEY)
        └── form                            (ô nhập + nút Gửi)
```

Điểm quan trọng: class `st-key-...` nằm trên `stVerticalBlock` **bên trong**
`stLayoutWrapper`, **không** nằm trên `stLayoutWrapper`. Nên muốn style wrapper phải dùng
`:has(.st-key-...)` (xem mục 5).

## 4. Styles cho desktop (mặc định)

### Nút nổi

```css
div[data-testid="stPopover"] {
    position: fixed; bottom: 24px; right: 24px;
    left: auto !important; width: auto !important;
    z-index: 9999;
}
```

- Container `stPopover` mặc định có `width: 100%` và trải hết chiều ngang → nếu không reset
  `width: auto` + `left: auto`, nút sẽ bị đẩy về mép trái thay vì nằm góc phải.
- `z-index: 9999` để nút nổi trên nội dung page.

```css
div[data-testid="stPopover"] [data-testid="stPopoverButton"] {
    width/height/min-height: 60px !important;
    padding: 0 !important;
    border-radius: 50% !important;
    background-color: #FF4B4B !important;
    color: #FFFFFF !important;
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.25) !important;
    font-size: 24px !important;
    display: flex !important; align-items: center; justify-content: center;
    transition: transform 0.2s ease;
}
```

- Tạo nút tròn 60px, màu đỏ thương hiệu (`#FF4B4B`), đổ bóng.
- `hover`: `transform: scale(1.08)` + đổi màu nền sang `#ff3333`.
- Ẩn mũi tên mặc định: `[data-testid="stPopoverButton"] svg { display: none !important; }`
  (chỉ giữ emoji 💬 do ta truyền vào `st.popover("💬")`).

> Lưu ý từ comment trong `styles.py`: Streamlit render popover dạng
> `stPopover > div > (wrapper) > button[stPopoverButton]`, nên phải style theo
> `data-testid="stPopoverButton"`, **không** dùng selector `> button`.

### Khung chat bung ra

```css
div[data-testid="stPopoverBody"] {
    width: min(380px, calc(100vw - 32px)) !important;
    max-width: calc(100vw - 32px) !important;
    border-radius: 12px;
    box-shadow: 0 8px 24px rgba(0, 0, 0, 0.2);
}
```

- Rộng tối đa 380px, nhưng không vượt quá màn hình (trừ 32px lề) — an toàn cả trên màn nhỏ.

## 5. Styles cho mobile (`@media (max-width: 640px)`)

Dưới 640px, popover chuyển thành **toàn màn hình** và dùng flex để phần lịch sử chat giãn,
form dính đáy.

### Popover body full-screen

```css
div[data-testid="stPopoverBody"] {
    position: fixed !important;
    top/right/bottom/left: 0 !important;
    width: 100vw !important;
    height: var(--floating-chat-viewport-height, 100dvh) !important;
    display: flex !important; flex-direction: column !important;
    overflow: hidden !important; border-radius: 0 !important;
    padding: calc(12px + env(safe-area-inset-top, 0px)) 12px
             calc(12px + env(safe-area-inset-bottom, 0px)) !important;
    z-index: 2147483000 !important;
}
```

- `height` lấy từ biến `--floating-chat-viewport-height` (do JS set, xem mục 6), fallback
  `100dvh`. Mục đích: tránh bàn phím ảo che khung chat.
- `env(safe-area-inset-*)` tránh tai thỏ / thanh home trên iPhone.

### Flex layout bên trong

```css
/* container chính là flex column, lấp đầy popover body */
div[data-testid="stPopoverBody"] > [data-testid="stVerticalBlock"] {
    display: flex; flex-direction: column;
    flex: 1 1 auto; height: 100%; min-height: 0; overflow: hidden;
}

/* wrapper chứa khối lịch sử: là flex item chiếm phần không gian còn lại */
div[data-testid="stPopoverBody"] [data-testid="stLayoutWrapper"]:has(.FLOATING_CHAT_HISTORY_KEY) {
    flex: 1 1 0; height: 0; min-height: 0; overflow: hidden;
}

/* block lịch sử tự cuộn */
div[data-testid="stPopoverBody"] .FLOATING_CHAT_HISTORY_KEY {
    height: 100%; min-height: 0; overflow-y: auto;
    overscroll-behavior: contain;
}

/* form cố định đáy, không co lại */
div[data-testid="stPopoverBody"] form {
    flex: 0 0 auto; margin-top: 8px;
}
```

- `st.container(height=320, key=HISTORY_KEY)` có inline `height: 320px`; để nó **co giãn**
  theo không gian còn lại, ta ghi đè bằng `height: 0` + `flex: 1 1 0` ở wrapper.
- `overscroll-behavior: contain` để cuộn trong khung chat không "lây" sang trang nền.

### Ô nhập liệu

```css
div[data-testid="stPopoverBody"] input,
div[data-testid="stPopoverBody"] textarea {
    font-size: 16px !important;
}
```

- Bắt buộc ≥ 16px, nếu không **iOS Safari tự zoom trang** khi focus, làm khung chat phình to
  và che mất nội dung phía trên.

## 6. Biến CSS do JS set (viewport)

`VIEWPORT_SCRIPT` (`view.py`) dùng `window.visualViewport` để tính chiều cao/cao độ thật
của vùng nhìn (khi bàn phím ảo mở, `visualViewport` nhỏ hơn `innerHeight`) rồi ghi vào biến CSS:

| Biến CSS | Ý nghĩa |
|---|---|
| `--floating-chat-viewport-height` | Chiều cao vùng nhìn thật (px) → dùng cho `height` của popover mobile |
| `--floating-chat-viewport-top` | Offset top của vùng nhìn (px) |

Chi tiết trong script:

- Thêm `interactive-widget=resizes-content` vào `<meta name="viewport">` để Chrome Android
  co layout viewport khi bàn phím mở (nếu không, bàn phím sẽ đè lên phần tử `position: fixed`).
- `updateViewport()` được bọc trong `requestAnimationFrame` (hủy RAF cũ nếu gọi liên tiếp) để
  tránh layout thrash khi resize liên tục.
- Lắng nghe: `visualViewport.resize/scroll`, `window.resize`, `orientationchange`.
- Khi ô nhập được focus (`focusin` trên `INPUT`/`TEXTAREA`), gọi lại `updateViewport` sau 100ms
  và 350ms vì một số trình duyệt cập nhật `visualViewport` trễ.
- Cờ `window.__floatingChatInited` đảm bảo các event listener **chỉ gắn một lần** dù script
  được inject lại ở mỗi lần rerun.

> CSS và JS ràng buộc nhau: nếu đổi tên biến CSS trong `styles.py` thì phải đổi tương ứng
> trong `view.py` (và ngược lại).

## 7. Bảng tra nhanh selector → mục đích

| Selector | Mục đích |
|---|---|
| `div[data-testid="stPopover"]` | Ghim container popover vào góc phải-dưới, fix width/left |
| `[data-testid="stPopoverButton"]` | Tạo nút tròn đỏ, hover scale, ẩn svg mũi tên |
| `div[data-testid="stPopoverBody"]` | Giới hạn kích thước khung chat (desktop) / full-screen (mobile) |
| `stPopoverBody > [data-testid="stVerticalBlock"]` | Container flex column lấp đầy popover (mobile) |
| `[data-testid="stLayoutWrapper"]:has(.st-key-floating_chat_history)` | Wrapper lịch sử chat giãn theo không gian còn lại |
| `.st-key-floating_chat_history` | Khối `st.container` lịch sử, tự cuộn dọc |
| `form` | Form nhập dính đáy, không co |
| `input, textarea` | Font ≥ 16px chống auto-zoom iOS |

## 8. Ghi chú kỹ thuật

- **`!important` diện rộng**: cần thiết vì Streamlit inject inline style / style mặc định có
  độ ưu tiên cao; các thuộc tính layout quan trọng đều dùng `!important` để ghi đè ổn định.
- **`:has()`**: chỉ dùng để target `stLayoutWrapper` từ class bên trong. Đây là CSS selector
  hiện đại, cần trình duyệt tương đối mới (Chrome/Safari/Edge gần đây).
- **Placeholder `FLOATING_CHAT_HISTORY_KEY`** là điểm nối duy nhất giữa Python và CSS; mọi
  tham chiếu tới khối lịch sử trong CSS đều đi qua token này.
- **Đổi breakpoint**: hiện là `640px`. Đổi ở cả media query và cân nhắc lại các giá trị
  `100vw` / padding an toàn.
- **Không hard-code chiều cao khung chat trên mobile**: chiều cao do JS (`visualViewport`) và
  biến `--floating-chat-viewport-height` quyết định, CSS chỉ viết fallback `100dvh`.
