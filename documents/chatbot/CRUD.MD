# CRUD Module — `shared/`

Tài liệu mô tả lớp CRUD (Create / Read / Update / Delete) của chatbot, nằm trong thư mục
[shared](/Users/tuongnguyen/Desktop/projects/finance-ai-frontend/finace-ai-frontend/shared).

Module này cho phép đọc/ghi trực tiếp **Databricks Lakebase Data API (PostgREST)** mà
**không đi qua backend FastAPI**. Xác thực bằng **OAuth M2M** (service principal).

---

## 1. Kiến trúc

Module được tổ chức thành các tầng, mỗi entity đi theo một luồng dữ liệu thống nhất:

```
┌─────────────────────────────────────────────────────────────────┐
│  Tầng gọi (frontend / agent / task)                              │
│      ConversationService  MessageService                         │
│      ResponseService      ChatSessionService                     │
└───────────────────────────────┬─────────────────────────────────┘
                                │ trả về domain model (pydantic)
┌───────────────────────────────▼─────────────────────────────────┐
│  services/   — bọc client, map request/response sang domain       │
└──────┬────────────────────────────────────────────┬─────────────┘
       │ dùng domain model                          │ gọi method CRUD
┌──────▼──────────────────────────┐  ┌──────────────▼─────────────┐
│  domain/                        │  │  integrations/ (clients)   │
│  Conversation / Message /       │  │  dựng HTTP request tới     │
│  Response / ChatSession         │  │  PostgREST                 │
└─────────────────────────────────┘  └──────────────┬─────────────┘
                                                    │ dùng chung
                                     ┌──────────────▼─────────────┐
                                     │  shared.infrastructure.    │
                                     │  lakebase_postgre.         │
                                     │  databricks_lakebase       │
                                     │  (auth OAuth M2M,          │
                                     │   HTTP session, base URL)  │
                                     └────────────────────────────┘

  schemas/ — định nghĩa Request / Response (pydantic): input & output
             của tầng integrations, khớp cột bảng trong DB
```

### Các thư mục

| Thư mục | Vai trò |
| --- | --- |
| `shared/schemas/` | Định nghĩa `Create*Request` và `Get*Response` (pydantic `BaseModel`) — DTO giao tiếp với DB. |
| `shared/domain/` | Định nghĩa domain model (entity) mà tầng nghiệp vụ dùng: `Conversation`, `Message`, `Response`, `ChatSession`. |
| `shared/integrations/` | Client gọi HTTP trực tiếp tới PostgREST cho từng bảng. |
| `shared/services/` | Service bọc client, map dữ liệu sang domain model cho tầng trên. |
| `shared/infrastructure/lakebase_postgre/` | Hạ tầng dùng chung: auth OAuth M2M, HTTP session, base URL. |

### Entity & bảng tương ứng

Tất cả nằm trong schema `ai_chatbot`:

| Entity | Bảng | Schema file | Domain file | Client file | Service file |
| --- | --- | --- | --- | --- | --- |
| Conversation | `ai_chatbot.conversation` | `conversation_schemas.py` | `conversation_domain.py` | `conversation_client.py` | `conversation_services.py` |
| Message | `ai_chatbot.messages` | `message_schemas.py` | `message_domain.py` | `message_client.py` | `messae_services.py` |
| Response | `ai_chatbot.response` | `response_schemas.py` | `response_domain.py` | `response_client.py` | `response_services.py` |
| Chat Session | `ai_chatbot.chat_session` | `session_schemas.py` | `session_domain.py` | `session_client.py` | `session_services.py` |

---

## 2. Dependency dùng chung — `databricks_lakebase`

File [databricks_lakebase.py](/Users/tuongnguyen/Desktop/projects/finance-ai-frontend/finace-ai-frontend/shared/infrastructure/lakebase_postgre/databricks_lakebase.py)
gom cấu hình, xác thực và HTTP session về một chỗ để mọi client dùng chung **một**
`WorkspaceClient` và **một** connection pool.

| Hàm | Mô tả |
| --- | --- |
| `databricks_auth()` | Trả về header `Authorization` (OAuth M2M). Token được cache và tự làm mới sớm trước khi hết hạn (~1 giờ). |
| `get_http_session()` | Trả về `requests.Session` dùng chung (tái sử dụng connection pool). |
| `lakebase_api_base()` | Base URL của Lakebase Data API. |
| `warm_up()` | Lấy token + mở sẵn TLS ở luồng nền (best-effort) để lần gửi tin đầu tiên nhanh hơn. |

Cấu hình (đọc từ biến môi trường, fallback `.streamlit/secrets.toml`):

- `DATABRICKS_HOST`
- `DATABRICKS_CLIENT_ID`
- `DATABRICKS_CLIENT_SECRET`
- `DATABRICKS_LAKEBASE_API_BASE` (tùy chọn, có giá trị mặc định)

---

## 3. Cách client hoạt động

Mọi client đều có cấu trúc giống nhau:

```python
_SCHEMA = "ai_chatbot"
_TABLE  = "<tên bảng>"
_SELECT_COLUMNS = "<danh sách cột select>"

class XxxClient:
    def __init__(self, timeout: int = 30) -> None: ...

    def _request(self, method, *, params=None, json_body=None, prefer=None):
        # - URL   = f"{lakebase_api_base().rstrip('/')}/{_SCHEMA}/{_TABLE}"
        # - headers = databricks_auth() + Accept: application/json (+ Prefer nếu có)
        # - gọi get_http_session().request(...)
        # - nếu !response.ok -> raise requests.HTTPError kèm body lỗi PostgREST
```

Điểm quan trọng của `_request`:

- Dùng **PostgREST query params** để lọc, ví dụ `("id", f"eq.{uuid}")`, `("select", _SELECT_COLUMNS)`, `("order", "created_timestamp.desc")`.
- Với thao tác trả về bản ghi (`POST`, `PATCH`) truyền `prefer="return=representation"` để PostgREST trả về row vừa ghi.
- Khi lỗi, `raise_for_status()` bị **thay bằng** `requests.HTTPError` có kèm body — giúp debug các lỗi `404` (bảng/schema chưa expose) dễ hơn.
- `POST`/`PATCH` dùng `model_dump(mode="json", exclude_none=True)` → **bỏ các field `None`**, để DB tự điền default.

---

## 4. CRUD theo từng entity

Quy ước: `C` = Create, `R` = Read, `U` = Update, `D` = Delete.

### 4.1 Conversation

**Schemas** — `CreateConversationRequest` (tất cả field `Optional`, `id` để trống thì DB tự sinh),
`GetConversationResponse` (`id` bắt buộc, còn lại `Optional`).

| Field | Kiểu | Ghi chú |
| --- | --- | --- |
| `id` | `UUID` | khóa chính |
| `space_id` | `str` | |
| `user_id` | `str` | dùng để `list_conversations` |
| `created_timestamp` | `int` | epoch (ms) |
| `status` | `str` | |
| `created_at` | `date` | |
| `session_id` | `UUID` | |
| `title` | `str` | |

**Client** — `ConversationClient`:

| Method | HTTP | PostgREST |
| --- | --- | --- |
| `create_conversation(conversation)` | `POST` | `Prefer: return=representation` |
| `get_conversation(conversation_id)` | `GET` | `id=eq.{id}`, `select=...` |
| `list_conversations(user_id)` | `GET` | `user_id=eq.{user_id}`, `order=created_timestamp.desc` |
| `update_conversation(conversation_id, updates)` | `PATCH` | `id=eq.{id}` + body `updates` |
| `delete_conversation(conversation_id)` | `DELETE` | `id=eq.{id}` |

- `get_conversation` / `update_conversation` **raise `ValueError`** nếu không tìm thấy row.
- `delete_conversation` trả về `None`.

**Service** — `ConversationService` (file [conversation_services.py](/Users/tuongnguyen/Desktop/projects/finance-ai-frontend/finace-ai-frontend/shared/services/conversation_services.py)):
bọc client, expose `create_conversation(...)` (nhận từng tham số rời), `get_conversation`, `list_conversations`, `update_conversation`, `delete_conversation` — trả về domain model `Conversation` ([conversation_domain.py](/Users/tuongnguyen/Desktop/projects/finance-ai-frontend/finace-ai-frontend/shared/domain/conversation_domain.py)).

### 4.2 Message

**Schemas** — `CreateMessageRequest`, `GetMessageResponse`.

| Field | Kiểu |
| --- | --- |
| `id` | `UUID` |
| `space_id` | `str` |
| `conversation_id` | `UUID` |
| `user_id` | `str` |
| `created_timestamp` | `int` |
| `message_url` | `str` |
| `status` | `str` |
| `content` | `str` |
| `created_at` | `date` |

**Client** — `MessageClient`:

| Method | HTTP | PostgREST |
| --- | --- | --- |
| `create_message(message)` | `POST` | `Prefer: return=representation` |
| `get_message(message_id)` | `GET` | `id=eq.{id}` |
| `list_messages(conversation_id)` | `GET` | `conversation_id=eq.{id}`, `order=created_timestamp.asc` |
| `update_message(message_id, updates)` | `PATCH` | `id=eq.{id}` |
| `delete_message(message_id)` | `DELETE` | `id=eq.{id}` |

> `list_messages` sắp xếp **tăng dần** theo `created_timestamp` (để hiển thị đúng thứ tự hội thoại).

**Service** — `MessageService` (file [messae_services.py](/Users/tuongnguyen/Desktop/projects/finance-ai-frontend/finace-ai-frontend/shared/services/messae_services.py))
— tương ứng `create_message` / `get_message` / `list_messages` / `update_message` / `delete_message`, trả về domain model `Message` ([message_domain.py](/Users/tuongnguyen/Desktop/projects/finance-ai-frontend/finace-ai-frontend/shared/domain/message_domain.py)).

### 4.3 Response

**Schemas** — `CreateResponseRequest`, `GetResponseResponse`.

| Field | Kiểu |
| --- | --- |
| `id` | `UUID` |
| `message_id` | `UUID` |
| `conversation_id` | `UUID` |
| `llm_response` | `str` |
| `content_type` | `str` |
| `attachments` | `str` |
| `created_at` | `date` |

**Client** — `ResponseClient`:

| Method | HTTP | PostgREST |
| --- | --- | --- |
| `create_response(request)` | `POST` | `Prefer: return=representation` |
| `get_response(response_id)` | `GET` | `id=eq.{id}` |
| `list_responses(conversation_id)` | `GET` | `conversation_id=eq.{id}`, `order=created_at.asc` |
| `update_response(response_id, updates)` | `PATCH` | `id=eq.{id}` |
| `delete_response(response_id)` | `DELETE` | `id=eq.{id}` |

**Service** — `ResponseService` (file [response_services.py](/Users/tuongnguyen/Desktop/projects/finance-ai-frontend/finace-ai-frontend/shared/services/response_services.py)) — trả về domain model `Response` ([response_domain.py](/Users/tuongnguyen/Desktop/projects/finance-ai-frontend/finace-ai-frontend/shared/domain/response_domain.py)).

### 4.4 Chat Session

**Schemas** — `CreateChatSessionRequest`, `GetChatSessionResponse`.

| Field | Kiểu | Ghi chú |
| --- | --- | --- |
| `id` | `UUID` | |
| `created_timestamp` | `int` | **bắt buộc** trong `CreateChatSessionRequest` (khác các bảng khác); `Optional` trong Response |
| `conversation_id` | `UUID` | |

**Client** — `ChatSessionClient` (tên class khác pattern, không phải `SessionClient`):

| Method | HTTP | PostgREST |
| --- | --- | --- |
| `create_sessions(session)` | `POST` | `Prefer: return=representation` |
| `get_sessions(session_id)` | `GET` | `id=eq.{id}` |
| `update_sessions(session_id, updates)` | `PATCH` | `id=eq.{id}` |
| `delete_sessions(session_id)` | `DELETE` | `id=eq.{id}` |

> Client **không có `list_sessions`** — chỉ hỗ trợ theo `id`.

**Service** — `ChatSessionService` (file [session_services.py](/Users/tuongnguyen/Desktop/projects/finance-ai-frontend/finace-ai-frontend/shared/services/session_services.py)):
`create_sessions` / `get_sessions` / `update_sessions` / `delete_sessions` — trả về domain model `ChatSession`
([session_domain.py](/Users/tuongnguyen/Desktop/projects/finance-ai-frontend/finace-ai-frontend/shared/domain/session_domain.py)).
Điểm đặc biệt: nếu `created_timestamp` không truyền, service **tự sinh** `int(time.time() * 1000)`.

---

## 5. Domain model vs Schemas

Cả hai đều là pydantic `BaseModel`, nhưng khác nhau về **vai trò** và **tầng**:

| Tiêu chí | Schemas (`shared/schemas/`) | Domain (`shared/domain/`) |
| --- | --- | --- |
| Tầng | `integrations` — data / giao tiếp DB | nghiệp vụ (domain) |
| Vai trò | DTO cho payload PostgREST | Entity nghiệp vụ cho tầng ứng dụng |
| Tên class | `Create*Request` (input), `Get*Response` (output) | `Conversation`, `Message`, `Response`, `ChatSession` |
| Bám cột bảng DB | Có — phản ánh đúng cột & payload | Không bắt buộc |
| Ai dùng | `integrations/*_client.py` | `services/*_services.py` và tầng gọi |
| Chiều dữ liệu | vào/ra HTTP | trả về cho caller |

Luồng biến đổi dữ liệu:

```
caller → (tham số rời) → Create*Request → [HTTP/PostgREST] → Get*Response → Domain model → caller
         services/            schemas/         integrations/       schemas/        domain/
```

**Vì sao tách domain khỏi schemas:**
- Tầng trên (frontend / agent) không phụ thuộc vào chi tiết bảng hay PostgREST — đổi schema không phá vỡ hợp đồng với caller.
- Domain có thể thêm field tính toán hoặc hành vi mà không đụng tới payload DB.

**Lưu ý hiện tại:**
- Các domain model đang **trùng khít field** với `Get*Response` (dạng *anemic*), nên mỗi method service phải copy từng field thủ công.
- Nếu chưa cần khác biệt, có thể map gọn bằng `Conversation.model_validate(response.model_dump())` (hoặc `Conversation(**response.model_dump())`) thay vì liệt kê từng field, hoặc để service trả thẳng `Get*Response`.
- Chỉ tách domain khi thực sự có khác biệt về field/hành vi; nếu không, việc tách chỉ tạo thêm một lớp map.

---

## 6. Bảng tổng hợp thao tác

| Entity | Create | List | Get | Update | Delete |
| --- | :---: | :---: | :---: | :---: | :---: |
| Conversation | ✅ | ✅ (theo `user_id`) | ✅ | ✅ | ✅ |
| Message | ✅ | ✅ (theo `conversation_id`) | ✅ | ✅ | ✅ |
| Response | ✅ | ✅ (theo `conversation_id`) | ✅ | ✅ | ✅ |
| Chat Session | ✅ | ❌ | ✅ | ✅ | ✅ |

---

## 7. Ví dụ sử dụng

```python
from shared.services.conversation_services import ConversationService
from shared.services.messae_services import MessageService

# 1) Tạo conversation
conv = ConversationService().create_conversation(
    user_id="user-123",
    space_id="default",
    title="Hội thoại mới",
)

# 2) Thêm message
msg = MessageService().create_message(
    conversation_id=conv.id,
    user_id="user-123",
    content="Xin chào",
    status="sent",
)

# 3) Đọc lại danh sách message của conversation
messages = MessageService().list_messages(conv.id)

# 4) Cập nhật
MessageService().update_message(msg.id, {"status": "delivered"})

# 5) Xóa
MessageService().delete_message(msg.id)
ConversationService().delete_conversation(conv.id)
```

---

## 8. Lưu ý & điểm cần cải thiện

- **Tên file lỗi chính tả:** `messae_services.py` (thiếu chữ `g`) → nên đổi thành
  `message_services.py`.
- **Xử lý lỗi:** client raise `requests.HTTPError` (có body) khi HTTP lỗi; riêng
  `get_*`/`update_*` raise `ValueError` khi không có row. Không có exception tùy chỉnh.
- **Kiểu dữ liệu thời gian:** `created_at` được khai báo `date` (không phải `datetime`);
  `created_timestamp` là epoch `int` (ms).
- **`attachments`** trong Response là `str` (không phải list) — nếu cần nhiều file, phải tự
  serialize/deserialize.
- **Bảo mật:** xác thực bằng service principal (OAuth M2M) và secret đọc từ env/secrets.toml —
  không hardcode trong code.
