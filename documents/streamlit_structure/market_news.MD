# Market News Page — `pages/market_info/market_news.py`

Page **"Tin tức thị trường"**: hiển thị danh sách bản tóm tắt tin tức thị trường theo
khoảng ngày, có bộ lọc tầng, phân trang client-side và thao tác xóa tin.

Đường dẫn page: `pages/market_info/market_news.py`
Khai báo trong `app.py` qua `st.Page(...)` và gắn vào nhóm menu `"THÔNG TIN KINH TẾ"`.

## 1. File liên quan

| File | Vai trò |
|---|---|
| `pages/market_info/market_news.py` | Page — chỉ orchestrate, không dựng UI chi tiết |
| `components/news/news_list.py` | `NewsList` — danh sách tin, filter tầng, phân trang, nút Xóa |
| `components/filter/date_filter.py` | `DateFilter` — chọn khoảng ngày |
| `components/filter/multi_select_dropdown_filter.py` | `MultiSelectDropdownFilter` — multiselect + "Select All" |
| `components/markdown/markdown.py` | `MarkDown` — tiêu đề có style |
| `applications/market_info/services/newspaper_summary/newspaper_summary_service.py` | `NewspaperSummaryService` — list/delete tin |

## 2. Nội dung page

```python
def market_news():
    st.set_page_config(page_title="Market News", layout="wide")

    start_date, end_date = render_date_range_filter()

    NewsList(
        load_summaries(start_date, end_date),
        start_date=start_date,
        end_date=end_date,
        key="market_news",
    ).render(show_actions=True)

market_news()
```

Việc của page gói gọn trong 3 bước:

1. `st.set_page_config(...)` — cấu hình tiêu đề tab + layout rộng.
2. `render_date_range_filter()` — lấy `(start_date, end_date)`.
3. Dựng `NewsList` với dữ liệu đã load và `key="market_news"`, bật `show_actions=True`
   để hiện nút "Xóa".

> Lưu ý: `st.set_page_config()` phải là lệnh Streamlit đầu tiên của page.

## 3. Luồng render

```
market_news()
  ├─ st.set_page_config(page_title="Market News", layout="wide")
  ├─ render_date_range_filter()          # components/news/news_list.py
  │     └─ DateFilter(min_date, max_date).render()   # st.date_input
  │            └─ return (start_date, end_date)
  └─ NewsList(load_summaries(start, end), key="market_news").render(show_actions=True)
        ├─ _to_dataframe()               # list[NewspaperSummary] → polars.DataFrame
        ├─ _apply_cascading_filters()    # 3 filter tầng → (df đã lọc, filter_signature)
        ├─ MarkDown(title).render()      # tiêu đề "TIN TỨC THỊ TRƯỜNG"
        ├─ _resolve_visible_count()      # số card hiển thị (mặc định PAGE_SIZE)
        ├─ _render_card()  × visible     # từng card tin + nút Xóa
        └─ _render_show_more()           # nút "Xem thêm" nếu còn tin
```

## 4. Lấy dữ liệu

`render_date_range_filter(days=10)` tạo khoảng `[today - 10 ngày, today]`, render
`DateFilter` (dùng `st.date_input`) và trả về tuple ngày đã chọn.

`load_summaries(start_date, end_date)` (trong `news_list.py`) gọi
`NewspaperSummaryService().list_summaries(...)` và được cache bằng
`@st.cache_data(ttl=300, show_spinner=False)` để không gọi lại backend mỗi lần rerun.

Chuỗi lấy dữ liệu:

```
load_summaries(start, end)                       # cache TTL 300s
  └─ NewspaperSummaryService.list_summaries()    # services/
        └─ NewspaperSummaryClient.list_summaries()  # integrations/ → backend
              └─ trả về list[NewspaperSummary] (pydantic)
                    └─ NewsList._to_dataframe()  # → polars.DataFrame (NEWS_SCHEMA)
```

`_to_dataframe()` chỉ giữ các cột cần hiển thị (theo `NEWS_SCHEMA`) và sort
`publish_date` giảm dần (mới nhất trước).

## 5. Bộ lọc tầng (cascading filters)

Định nghĩa thứ tự filter ở hằng `CASCADING_FILTERS`:

```python
CASCADING_FILTERS = [
    ("Công ty liên quan", "stocks_mention"),
    ("Trạng thái", "sentiment_analysis"),
    ("Chủ đề", "main_topic"),
]
```

`NewsList._apply_cascading_filters()` render 3 filter trên 3 cột, chạy theo đúng thứ
tự. Điểm quan trọng: options của filter sau lấy từ **df đã lọc của filter trước**
(`_unique_options(news, column)` chạy trên `news` đang thu hẹp dần), nên các lựa chọn
luôn nhất quán với dữ liệu còn lại.

Mỗi filter dùng `MultiSelectDropdownFilter` (có lựa chọn "Select All"). Khi chọn
"Select All" thì trả về toàn bộ options thực tế; ngược lại trả về danh sách đã chọn.

Kết quả trả về: `(df đã lọc, filter_signature)` — trong đó `filter_signature` là tuple
các lựa chọn, dùng để phát hiện user đổi filter (xem mục 6).

## 6. Phân trang client-side

- Hằng `PAGE_SIZE = 10` quy định số card mỗi lần hiển thị.
- `_resolve_visible_count(total, filter_signature)`:
  - So sánh `filter_signature` mới với giá trị đã lưu ở `{key}__signature`.
  - **Đổi filter** → lưu signature mới và đặt `{key}__visible = PAGE_SIZE` (về trang đầu).
  - **Không đổi** → giữ nguyên số card đã mở rộng.
  - Trả về `min(số_đang_hiện, total)`.
- `render()` cắt `news.head(visible)` để chỉ render `visible` card đầu.
- `_render_show_more(remaining, visible)`: chỉ render nút "Xem thêm (N tin còn lại)"
  khi `remaining > 0`; bấm thì đặt `{key}__visible = visible + PAGE_SIZE` rồi `st.rerun()`.

Muốn đổi số card mặc định chỉ cần sửa `PAGE_SIZE`.

## 7. Card tin tức & xóa tin

`_render_card(item, idx, show_actions)` render mỗi tin trong `st.container(border=True)`:

- `st.caption` — ngày đăng, trạng thái (`sentiment_analysis`), loại phân tích.
- `st.write` — nội dung `newspaper_summary`.
- `st.caption` — chứng khoán liên quan (`stocks_mention`), quỹ liên quan (`funds_mention`).
- Nếu `show_actions=True` → gọi `_render_card_actions()`.

`_render_card_actions(item, idx)`: nút "Xóa" (key `delete_{idx}`) gọi
`NewspaperSummaryService().delete_summaries(newspaper_url)`, sau đó
`clear_summaries_cache()` (xóa cache `load_summaries`) và `st.rerun()` để nạp lại danh sách.

## 8. `session_state` sử dụng

Page dùng `key="market_news"`, nên các khóa thực tế:

| Khóa | Nơi ghi/đọc | Ý nghĩa |
|---|---|---|
| `market_news__visible` | `_resolve_visible_count`, `_render_show_more` | Số card đang hiển thị |
| `market_news__signature` | `_resolve_visible_count` | "Dấu vân tay" lựa chọn filter hiện tại |

Ngoài ra các widget (`st.date_input`, `st.multiselect`, các `st.button`) tự quản state
trong `session_state` do Streamlit xử lý key.

## 9. Ghi chú kỹ thuật

- **Cache**: danh sách tin cache `@st.cache_data(ttl=300)`; sau xóa tin phải gọi
  `clear_summaries_cache()` nếu không UI vẫn hiện dữ liệu cũ tới khi hết TTL.
- **`filter_signature`**: cho phép phân trang tự reset khi đổi bộ lọc, tránh trường hợp
  đang xem 30 tin rồi đổi filter mà vẫn cố hiện 30 card.
- **`key`**: `NewsList` nhận `key` để tách không gian `session_state`, cho phép tái dùng
  component (ví dụ page "tin theo dõi") mà không đụng state của page này.
- **Nút Xóa dùng `key=f"delete_{idx}"`**: `idx` là vị trí card trong danh sách đang
  hiển thị, nên key có thể trùng giữa các lần filter khác nhau nhưng vẫn unique trong
  một lần render.
