# Code structure — Streamlit Frontend

Tài liệu mô tả cấu trúc phần **frontend** của Streamlit application hiện tại
(entrypoint, page, component, config). Các package backend-facing mà frontend gọi
tới (`applications/integrations`, `applications/services`) chỉ được liệt kê ở
phần ranh giới, không đi sâu chi tiết.

## 1. Tổng quan

App dùng mô hình **multi-page của Streamlit** (`st.navigation`) với một entrypoint
duy nhất là `app.py`. Toàn bộ UI tái sử dụng được gom vào `components/`, mỗi page
trong `pages/` chỉ việc lắp ghép component + gọi tầng dữ liệu.

Nguyên tắc tách lớp trong frontend:

- **Entrypoint** (`app.py`): khai báo navigation và render các thành phần chung toàn app.
- **Page** (`pages/`): cấu hình page + ghép component; không chứa UI chi tiết.
- **Component** (`components/`): khối UI tái sử dụng, tự quản state/asset riêng.
- **Config** (`config.py` + `.streamlit/`): nạp secrets/theme.

## 2. Cây thư mục (chỉ frontend)

```
finace-ai-frontend/
├── app.py                          # Entrypoint: navigation + FloatingChat
├── config.py                       # Nạp secrets (local + Streamlit)
├── .streamlit/
│   ├── config.toml                 # Theme (màu, font)
│   └── secrets.toml                # Secrets khi chạy local
├── pages/
│   └── market_info/
│       └── market_news.py          # Page "Tin tức thị trường"
└── components/
    ├── chat/
    │   └── floating_chat/          # Nút chat nổi toàn app
    │       ├── __init__.py
    │       ├── floating_chat.py    # View + wiring
    │       ├── state.py            # State + service cache
    │       ├── styles.py           # Asset CSS
    │       └── view.py             # Asset JS
    ├── filter/
    │   ├── date_filter.py          # Bộ lọc khoảng ngày
    │   └── multi_select_dropdown_filter.py  # Multiselect + "Select All"
    ├── markdown/
    │   └── markdown.py             # Tiêu đề markdown có style
    └── news/
        └── news_list.py            # Danh sách card tin tức + filter tầng
```

## 3. Entrypoint — `app.py`

Chịu trách nhiệm duy nhất: dựng khung điều hướng và render component dùng chung.

| Bước | Việc làm |
|---|---|
| 1 | `sys.path.insert(...)` để import được package `applications` / `components` khi chạy Streamlit |
| 2 | `warm_up()` — mở sẵn kết nối Lakebase ở luồng nền (best-effort) |
| 3 | Khai báo `st.Page("pages/market_info/market_news.py", ...)` |
| 4 | `st.navigation({"THÔNG TIN KINH TẾ": [...]})` → `pg.run()` |
| 5 | `FloatingChat().render()` — render **sau** `pg.run()` |

Điểm cần lưu ý: `FloatingChat().render()` **phải** đặt sau `pg.run()`, vì
`st.set_page_config()` trong page phải là lệnh đầu tiên của page.

## 4. Page — `pages/market_info/market_news.py`

Mẫu một page tối giản, chỉ orchestrate:

1. `st.set_page_config(page_title=..., layout="wide")`.
2. `render_date_range_filter()` — lấy `start_date`, `end_date`.
3. `NewsList(load_summaries(...), ...).render(show_actions=True)`.

Page không render UI chi tiết; mọi phần hiển thị nằm trong component.

## 5. Components

### 5.1 `components/news/news_list.py` — `NewsList`

Khối danh sách tin tức dùng chung cho nhiều page.

| Thành phần | Trách nhiệm |
|---|---|
| `load_summaries(start, end)` | Gọi `NewspaperSummaryService`, cache `@st.cache_data(ttl=300)` |
| `clear_summaries_cache()` | Xóa cache sau khi thêm/xóa tin |
| `render_date_range_filter(days=10)` | Bọc `DateFilter` trong cột, trả `(start, end)` |
| `NewsList` | Render tiêu đề, filter tầng, danh sách card, nút "Xem thêm" |

Chi tiết `NewsList`:

- `_to_dataframe()`: chuyển danh sách summary (pydantic) → `polars.DataFrame`
  theo `NEWS_SCHEMA`, sort `publish_date` giảm dần.
- `_apply_cascading_filters()`: filter **tầng** theo `CASCADING_FILTERS`
  (Công ty liên quan → Trạng thái → Chủ đề); options của filter sau lấy từ kết
  quả filter trước. Trả về `(df đã lọc, filter_signature)`.
- `_resolve_visible_count()`: phân trang client-side (`PAGE_SIZE=10`); đổi bộ lọc
  thì reset về trang đầu (so sánh `filter_signature`).
- `_render_card()` / `_render_card_actions()`: card tin tức + nút "Xóa" (gọi
  `delete_summaries` rồi `clear_summaries_cache()` + `st.rerun()`).

### 5.2 `components/filter/`

- `date_filter.py` — `DateFilter.render()`: `st.date_input` khoảng ngày, trả tuple
  ngày đã chọn.
- `multi_select_dropdown_filter.py` — `MultiSelectDropdownFilter.render()`:
  `st.multiselect` có sẵn lựa chọn "Select All"; khi chọn "Select All" thì trả về
  toàn bộ options thực tế.

### 5.3 `components/markdown/markdown.py`

- `MarkDown` — render `<p>` với `font_size`, `font_weight`, `color` tùy chỉnh
  (`unsafe_allow_html=True`). Dùng cho các tiêu đề cần style riêng.

### 5.4 `components/chat/floating_chat/` — `FloatingChat`

Nút chat nổi góc phải-dưới, dùng chung toàn app. Chi tiết đầy đủ xem
[FLOATING_CHAT.MD](../FLOATING_CHAT.MD).

```
components/chat/floating_chat/
├── __init__.py         # Export: FloatingChat
├── floating_chat.py    # View + wiring: class FloatingChat
├── state.py            # State: class ChatState (+ service/client cache)
├── styles.py           # Asset CSS: STYLES
└── view.py             # Asset JS: VIEWPORT_SCRIPT
```

Nguyên tắc tách: **view logic** ở `floating_chat.py`, **state** ở `state.py`,
**asset CSS/JS** tách riêng ra `styles.py` / `view.py`.

| File | Trách nhiệm | Nội dung chính |
|---|---|---|
| `__init__.py` | Điểm vào package | Re-export `FloatingChat` |
| `floating_chat.py` | View + wiring | `FloatingChat`, `DEFAULT_TITLE`, `_render_chat`, `_on_submit` |
| `state.py` | State + cache | `ChatState`, `DEFAULT_GREETING`, `QUERY_UNDERSTAND_MODEL`, các hàm `_get_*` cache service/client |
| `styles.py` | CSS | `STYLES` (inject, có placeholder key lúc runtime) |
| `view.py` | JS | `VIEWPORT_SCRIPT` (xử lý bàn phím ảo / viewport mobile) |

Luồng render: `render()` dựng class CSS động → inject `STYLES` + `VIEWPORT_SCRIPT`
→ `_render_chat()` (bọc `@st.fragment` để chỉ rerun riêng khung chat). Submit qua
`on_click` callback (`_on_submit`) → `state.ensure_session()` + `state.ask()`.

State & dữ liệu (`ChatState`):

- Khóa `session_state` theo `key`: `{key}__input`, `{key}__messages`,
  `{key}__session_id`, `{key}__conversation_id`, `{key}__pending`.
- `ensure_session()`: tạo Conversation + Chat Session **một lần** rồi tái sử dụng.
- `ask()` → lưu tin user + đặt câu hỏi "pending"; lúc fragment render gọi
  `query_understand_answer()` (bước Query Understand) rồi `stream_answer()` để
  stream câu trả lời LLM.
- Các service/client (`ChatSessionService`, `ConversationService`, `MessageService`,
  `LLMClient`, `QueryUnderstandClient`) cache bằng `@st.cache_resource`; prompt
  template cache bằng `@st.cache_data(ttl=300)`.

## 6. Config & secrets

- `config.py`:
  - `get_secrets()` — gộp secrets local (`.streamlit/secrets.toml`) với
    `st.secrets`.
  - `get_secret(key, default)` / `get_secret_section(section)`.
  - `get_backend_base_url()` — lấy URL backend từ section `backend`.
- `.streamlit/config.toml` — theme (màu primary, background, font).
- `.streamlit/secrets.toml` — secrets khi chạy local (env `GCP_KEY`, `backend`...).
- `app.yaml` — cấu hình deploy Databricks App (`streamlit run app.py`, env).

## 7. Luồng tương tác (mẫu)

```
app.py
  ├─ warm_up()                       # mở sẵn kết nối (background)
  ├─ st.navigation(...).run()
  │     └─ pages/market_info/market_news.py
  │           ├─ st.set_page_config(...)
  │           ├─ render_date_range_filter() → (start, end)
  │           └─ NewsList(...).render()
  │                 ├─ MultiSelectDropdownFilter (filter tầng)
  │                 └─ card tin tức + nút Xóa / Xem thêm
  └─ FloatingChat().render()         # sau pg.run(), chung cho mọi page
        ├─ @st.fragment → popover khung chat
        └─ on_submit → Query Understand → stream LLM
```

## 8. Ranh giới với backend

Frontend **import trực tiếp** các package backend-facing sau (không qua HTTP layer
riêng của frontend):

- `applications.market_info.integrations.databricks_lakebase` — `warm_up`.
- `applications.market_info.services.newspaper_summary.newspaper_summary_service`
  — `NewspaperSummaryService` (list/delete summaries).
- `applications.market_info.services.ai_chatbot.*` — `ConversationService`,
  `MessageService`, `ChatSessionService`.
- `applications.market_info.integrations.ai_chatbot.*` — `LLMClient`,
  `QueryUnderstandClient`.
- `applications.schemas.*` — data contract dùng trong frontend:
  - `newspaper_summary` (`CreateNewspaperSummaryRequest/Response`, `GetNewspaperSummaryResponse`...).
  - `ai_chatbot.query_understand` (`QueryUnderstandResult`).

Mọi truy cập dữ liệu (Lakebase qua Databricks Data API/PostgREST, LLM Gateway) nằm
trong tầng `integrations`/`services`; component chỉ gọi service/client và cache lại.

## 9. Quy ước

- **Cache**: dữ liệu đọc cache bằng `@st.cache_data` (có TTL); service/client cache
  bằng `@st.cache_resource` để tái sử dụng kết nối.
- **State**: mọi key/value UI đều gắn tiền tố theo `key` của component để có thể
  render nhiều instance độc lập trên cùng page.
- **Asset tách riêng**: CSS/JS để trong module riêng (`styles.py`/`view.py`), không
  nhúng thẳng vào file view.
- **`@st.fragment`**: dùng cho tương tác cục bộ (như khung chat) để tránh rerun
  toàn trang.
- **Tái sử dụng**: logic danh sách tin tức gom vào `NewsList` để page chỉ ghép
  component, hạn chế trùng lặp UI.
