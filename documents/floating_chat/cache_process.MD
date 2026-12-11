# Cache process trong Floating Chat

Tài liệu mô tả **cơ chế cache** dùng trong khung chat nổi (`components/chat/floating_chat/`):
cache cái gì, vì sao cache, vòng đời và khi nào cache bị tạo lại/bị xoá.

## 1. Vì sao cần cache

Streamlit **chạy lại toàn bộ script mỗi lần user tương tác** (bấm nút, gửi tin, gõ phím).
Nếu không cache, mỗi lần rerun sẽ:

- Khởi tạo lại `ChatSessionService`, `ConversationService`, `MessageService` cùng client
  kết nối DB bên trong chúng.
- Khởi tạo lại `LLMClient`, `QueryUnderstandClient` (kèm `PromptRegister` trỏ MLflow).
- Gọi lại MLflow để load prompt mỗi khi render.

→ Tốn thời gian, mở lại kết nối (TLS handshake) và tăng độ trễ cho mỗi tin nhắn.

Cache giúp **mỗi đối tượng chỉ được tạo một lần** và được **dùng chung** cho các lần render
sau, kể cả giữa các session/user khác nhau.

## 2. Tổng quan các tầng cache

Floating chat dùng 3 tầng "nhớ" khác nhau, phục vụ 3 mục đích khác nhau:

| Tầng | Cơ chế | Phạm vi | Dùng cho |
|---|---|---|---|
| Resource cache | `@st.cache_resource` | Toàn app (mọi user/session) | Service, client (đối tượng có kết nối) |
| Data cache | `@st.cache_data(ttl=...)` | Toàn app | Dữ liệu tải mạng (prompt template) |
| Session state | `st.session_state` | Riêng từng user | Trạng thái hội thoại (id, tin nhắn) |

`session_state` **không phải cache** về mặt bản chất (nó là state), nhưng nằm trong cùng
"cache process" vì nó quyết định việc `ensure_session` có gọi tạo session lần nữa hay không.


### Cơ chế

1. Lần gọi đầu: Streamlit chạy thân hàm, lưu kết quả vào cache theo key rồi trả về.
2. Các lần gọi sau: trả về **đúng object đã tạo** (không chạy lại thân hàm, không copy).
3. Object được **chia sẻ toàn process** → vì vậy client/service phải **thread-safe và gọi
   được đồng thời** (đúng với các client/Service hiện tại: mỗi lần gọi tự dựng request, không
   giữ trạng thái riêng).

### Khi nào cache bị tạo lại / xoá

- **Sửa source code** của hàm được decorate → key đổi → Streamlit tạo lại instance.
- **Restart app** → process mới → cache rỗng.
- Gọi thủ công `_get_x().clear()` (không dùng trong code hiện tại).

Cache **không** tự hết hạn theo thời gian (khác `cache_data` có `ttl`).


## 3. Resource cache — `@st.cache_resource`

Khai báo trong `components/chat/floating_chat/state.py`. Tất cả hàm đều **không có tham số**
→ chỉ có **một cache key** → chỉ tạo **đúng một instance** cho cả app.

| Hàm | Trả về | Tạo gì bên trong |
|---|---|---|
| `_get_session_service` | `ChatSessionService` | Bọc `ChatSessionClient` (PostgREST) |
| `_get_conversation_service` | `ConversationService` | Bọc `ConversationClient` |
| `_get_message_service` | `MessageService` | Bọc `MessageClient` |
| `_get_llm_client` | `LLMClient` | Lazy `OpenAI` client tới Databricks AI Gateway |
| `_get_llm_query_understand` | `QueryUnderstandClient` | `PromptRegister` (LiteLLM + MLflow) |

Gọi các hàm này ở đâu:

- `_get_conversation_service`, `_get_session_service` → trong `ensure_session()` (lần gửi đầu).
- `_get_message_service` → trong `_save_user_message()` (mỗi tin nhắn user).
- `_get_llm_query_understand` → trong `query_understand_answer()` (mỗi câu hỏi).
- `_get_llm_client` → trong `stream_answer()` và gián tiếp qua `_get_prompt_template()`.

## 4. Data cache — `_get_prompt_template`

```python
@st.cache_data(ttl=300, show_spinner=False)
def _get_prompt_template():
    """Tải prompt từ MLflow một lần rồi cache, tránh gọi lại mỗi tin nhắn."""
    return _get_llm_client().load_prompt_template()
```

- Cache **PromptVersion** load từ MLflow, **TTL = 300 giây**: trong 300s mọi tin nhắn dùng
  lại template đã tải, không gọi lại MLflow.
- Khác `cache_resource`: `cache_data` **copy** kết quả mỗi lần gọi và **hỗ trợ `ttl`** — phù
  hợp cho dữ liệu tải mạng có vòng đời ngắn.
- PromptVersion hỗ trợ `.format(**vars)` nhiều lần mà không cần gọi mạng lại, nên chỉ cần
  cache đối tượng template, việc render vẫn linh hoạt theo từng câu hỏi.
- `show_spinner=False`: không hiện spinner cho lần cache miss (load prompt nhanh, không nên
  làm phiền UI).

Dùng ở:

- `stream_answer()` truyền `prompt_template=_get_prompt_template()` vào `LLMClient.stream`.

> Lưu ý: `QueryUnderstandClient.complete()` hiện **tự load prompt** từ MLflow (không truyền
> template đã cache) — khác với luồng trả lời dùng `LLMClient`.

## 5. Session state — quyết định vòng đời ghi DB

`st.session_state` là "bộ nhớ" **riêng từng user**, sống tới khi user **refresh/đóng tab**.

| Hằng số | Khóa | Ý nghĩa |
|---|---|---|
| `SESSION_ID_KEY` | `floating_chat_session_id` | ID Chat Session |
| `CONVERSATION_ID_KEY` | `floating_chat_conversation_id` | ID Conversation |
| `PENDING_KEY` | `floating_chat_pending` | Câu hỏi đang chờ xử lý |
| `MESSAGES_KEY` | `floating_chat_messages` | Danh sách tin nhắn hiển thị |
| `INPUT_KEY` | `floating_chat_input` | Nội dung ô nhập |

Vai trò trong "cache process": `ensure_session()` **thoát sớm** nếu `SESSION_ID_KEY` đã có
trong `session_state` → nhờ đó service `create_sessions`/`create_conversation` chỉ chạy
đúng **một lần cho mỗi phiên**, dù service instance (resource cache) vẫn tồn tại suốt app.

```
ensure_session()
  ├─ SESSION_ID_KEY đã có?  → return (không gọi DB)
  └─ chưa có:
        ├─ sinh session_id, conversation_id (UUID4) + created_timestamp
        ├─ _get_conversation_service().create_conversation(...)   # cache_resource
        ├─ _get_session_service().create_sessions(...)            # cache_resource
        └─ lưu 2 id vào session_state
```

## 6. Cache ngầm bên dưới — kết nối & token

Ngoài cache của Streamlit, tầng dưới còn tự cache (không dùng `st.cache_*`):

| Cơ chế | File | Vòng đời |
|---|---|---|
| Token OAuth M2M (`databricks_auth`) | `integrations/databricks_lakebase.py` | Cache tới gần hạn (~1 giờ, margin 300s), sau đó tự làm mới |
| HTTP `requests.Session` (`get_http_session`) | `integrations/databricks_lakebase.py` | Giữ 1 session toàn cục → tái sử dụng connection pool |
| `OpenAI` client (lazy) | `integrations/ai_chatbot/call_llm.py` | Tạo một lần trong `LLMClient`, tái sử dụng qua resource cache |
| `warm_up()` | `integrations/databricks_lakebase.py` | Chạy nền ở đầu app: lấy token + mở sẵn TCP/TLS tới Lakebase |

`warm_up()` + resource cache kết hợp để **tin nhắn đầu tiên không phải chờ** token/TLS.

## 7. Vòng đời tổng thể

```
Khởi động process
  └─ warm_up()                     # token + HTTP session (chạy nền)

Mỗi lần rerun (Streamlit chạy lại script)
  ├─ _get_*_service()   → cache_resource: tạo LẦN ĐẦU, các lần sau trả lại instance cũ
  ├─ _get_llm_client() / _get_llm_query_understand() → tương tự
  └─ _get_prompt_template() → cache_data: tải lần đầu, dùng lại trong 300s

Session_state (riêng user)
  └─ ensure_session() → chỉ ghi DB ở tin nhắn đầu của phiên
       └─ user refresh tab → session_state mất → phiên sau tạo session mới
```

## 8. `cache_resource` vs `cache_data`

| | `@st.cache_resource` | `@st.cache_data` |
|---|---|---|
| Dùng cho | Service, client, kết nối (mutable) | Dữ liệu (serializable) |
| Kết quả trả về | **Cùng một object** (chia sẻ, mutate ảnh hưởng mọi nơi) | **Bản copy** mỗi lần |
| Hết hạn theo thời gian | Không | Có (`ttl`) |
| Phạm vi | Toàn process | Có thể cấu hình theo session/global |

## 9. Ghi chú kỹ thuật

- **Tham số tạo thành key**: cả 5 hàm trong `state.py` đều không tham số → 1 instance/app. Nếu
  sau này thêm tham số (vd truyền `key` khác nhau), Streamlit sẽ tạo **nhiều instance** theo
  từng tổ hợp tham số.
- **Không mutate object resource cache** nếu muốn tránh ảnh hưởng chéo giữa các user. Client
  hiện tại đều stateless theo request nên an toàn.
- **`PENDING_KEY`** (trong session_state) được pop sau khi Query Understand chạy — kể cả lỗi —
  để fragment không gọi lại LLM ở các lần render sau (chống "loop" gọi LLM).
- **Đổi đối tượng để invalidate**: sửa code hàm `_get_*` là cách đơn giản nhất để buộc tạo lại
  resource cache khi cần.
