# Thiết kế lại ba chatbot trợ lý du lịch

Ngày: 2026-12-15. Trạng thái: thiết kế theo phương án A đã được người dùng chọn; chưa triển khai.

Tài liệu bao phủ cả backend và mobile. Đặt tại `docs/design.md` theo yêu cầu của người dùng. Các endpoint, DTO và tên workflow mới bên dưới là đề xuất, không phải năng lực đã có.

## 1. Mục tiêu và các quyết định đã chốt

Xây dựng lại cơ chế hội thoại của ba chatbot để hiểu đúng ý định, trả lời tự nhiên và đúng phạm vi. Giữ FastAPI, LangGraph, lớp model, RAG và các dịch vụ nghiệp vụ hiện có; không xây thêm deployable hoặc gọi provider từ mobile.

| Chatbot | Phạm vi | Dữ liệu cá nhân | Thao tác |
| --- | --- | --- | --- |
| Chat tổng | Trợ lý du lịch hoàn chỉnh: chào hỏi, trao đổi du lịch, chuẩn bị hành lý, ngân sách, kiến thức địa điểm, tìm chuyến và lập kế hoạch | Các chuyến thuộc tài khoản; sở thích đã đồng ý lưu | Đề xuất tạo mới/sửa chuyến; lưu sau khi xem trước và xác nhận |
| Cẩm nang | Hỏi đáp về địa điểm đang chọn; lịch sử, văn hóa, kiến trúc, giá vé, giờ mở cửa, cách tham quan khi có nguồn | Không đọc chuyến, hồ sơ cá nhân hoặc bộ nhớ | Chỉ đọc; hướng sang trợ lý chuyến đi khi hỏi lịch trình cá nhân/sửa chuyến/booking |
| Trợ lý chuyến đi | Hỗ trợ đúng chuyến đang mở: lịch trình, chuẩn bị, thời tiết, di chuyển, kiến thức địa điểm liên quan | Chỉ chuyến đang mở và sở thích hợp lệ | Đề xuất sửa chuyến đó; lưu sau khi xem thay đổi và xác nhận |

Các quy tắc chung đã được người dùng xác nhận:

- Không làm lập trình, viết nội dung hoặc trả lời kiến thức phổ thông ngoài du lịch. Chỉ Chat tổng và trợ lý chuyến đi đáp chào hỏi/cảm ơn. Cẩm nang chỉ hỏi đáp về địa điểm; câu xã giao không có câu hỏi địa điểm được xử lý như ngoài phạm vi.
- Thông tin địa điểm cụ thể và tạo lịch trình chỉ hỗ trợ điểm đến đang bật qua DestinationRegistry. Lời khuyên du lịch chung không cần gắn một điểm đến.
- Không đoán giá, giờ mở cửa, thời tiết, cảnh báo hoặc tuyến đường. Thiếu dữ liệu thì nói rõ chưa xác minh/không khả dụng.
- Chat tổng được tìm chuyến của người đăng nhập. Khi nhiều chuyến phù hợp, hỏi chọn trước khi đọc chi tiết hoặc đề xuất sửa.
- Trợ lý chuyến đi không truy cập chuyến khác. Câu ngoài chuyến chỉ được nhắc phạm vi.
- Booking tiếp tục dùng luồng xác nhận riêng hiện có; không booking thật, không gộp xác nhận booking vào xác nhận lịch trình.
- Chat tổng và trợ lý chuyến đi được dùng sở thích đã được phép lưu; yêu cầu hiện tại ưu tiên hơn sở thích cũ.
- Sau câu trả lời, nếu người dùng vừa phát biểu sở thích rõ ràng, hiển thị lời đề nghị ghi nhớ cùng **Lưu / Hủy**. Không tự lưu, không biến thông tin riêng của chuyến thành sở thích chung.

## 2. Hiện trạng đã kiểm tra ở local

Khảo sát tĩnh trên nhánh `dev`, HEAD `8d678d7`. Không checkout nhánh, sửa code, gọi provider hoặc chạy kiểm thử để xác minh hành vi runtime.

`chatbot.md` là báo cáo bàn giao, không phải nguồn bằng chứng hiện tại. Local không có hai nhánh `feat/hybrid-llm-chatbot`, `feat/hybrid-chatbot-assistant-chat-integration` hoặc object `db7fa54`. Nhánh local `feat/chatbot` ở `0cd3f21` chứa trợ lý chuyến đi đời trước. Không kết luận tính đúng của phần hybrid assistant chưa có ở local và không chuyển các kết quả PASS trong báo cáo thành nghiệm thu cho thiết kế này.

Các điểm đã đọc và xác minh:

- `src/features/conversation/screens/TripAssistantScreen.tsx` xuất lại màn từ `guide/screens/NarrationChatScreen.tsx`. Hội thoại chung và hỏi đáp địa điểm đang chia sẻ `NarrationConversation`, phân biệt bằng `chatIntent`.
- Backend `modules/narration/narration_service.py` ghép lập kế hoạch và hỏi đáp qua `_general_chat`, `_plan_turn`, `resolve_narration` và `NarrationGraph`.
- `workflows/plan_chat/nodes.py` chỉ phân loại `plan`, `answer`, `knowledge`, `saved_trip`, `approve`, `cancel`; không có nhánh riêng cho xã giao và từ chối ngoài du lịch.
- `services/narration_context.py` dùng mẫu từ khóa để bắt một số câu ngoài phạm vi. Với POI đã chọn, có thể ghép tên POI vào câu như `Hello` rồi chuyển tiếp retrieval; đây là đường mã có khả năng gây lỗi được mô tả, chưa phải kết quả tái hiện live.
- `TripCompanionGraph` là graph riêng, giới hạn bốn vòng tool, chỉ đọc itinerary/weather/routes/POI; hiện không cấp RAG và không cho sửa lịch trình. Yêu cầu mới mở rộng rõ hai khả năng này.
- `MemoryProposalService`, `MemoryReader`, `useMemorySuggestion` và UI xác nhận đã tồn tại. Luồng lập lịch hiện có bước hoãn gợi ý sở thích tới lúc đề xuất; yêu cầu mới cần đề nghị ngay sau câu trả lời phù hợp.
- Luồng chat-plan hiện xác nhận thông số đề xuất rồi mới chạy job lập và lưu lịch. Yêu cầu mới khác: phải xem lịch trình thực tế trước khi đồng ý lưu.
- `agent_sessions` đã cho phép destination nullable, nhưng `kind` hiện chỉ có `place_qa` và `trip_companion`; cần migration nếu thêm `assistant_chat`.

## 3. Phương án kiến trúc

### A — Ba luồng riêng, dùng chung năng lực nền — đã chọn

Mỗi chatbot có workflow điều phối, system policy, ngữ cảnh và tập công cụ riêng. Dùng chung model runtime, RAG/citation checker, planner/validator/reviewer, dịch vụ trip, bộ nhớ và các kiểm tra deterministic. Không sao chép ba pipeline RAG hoặc ba planner.

Ưu điểm: ranh giới dữ liệu/quyền rõ; có thể sửa từng chatbot và kiểm thử độc lập. Chi phí: duy trì ba luồng điều phối nhỏ và bộ kiểm thử chung để tránh lệch hành vi nền.

### B — Một graph với ba chế độ — không chọn

Có thể giảm phần khai báo graph, nhưng cần truyền và kiểm tra mode trong nhiều nhánh/tool/context. Sai lệch mode dễ ảnh hưởng đồng thời cả ba trải nghiệm. Vẫn có thể đạt độ chính xác tương đương nếu backend kiểm soát chặt, nhưng kém phù hợp với hiện trạng đã có NarrationGraph và TripCompanionGraph riêng.

Độ chính xác nội dung không tự tăng vì tách graph: vẫn cần chọn đúng nguồn, kiểm chứng claim và kiểm thử nhiều lượt. Phân quyền phải do backend thực thi, không chỉ bằng prompt.

## 4. Ranh giới điều phối và công cụ

| Luồng | Điều phối | Năng lực được cấp |
| --- | --- | --- |
| Chat tổng | AssistantChatGraph mới, service/module riêng | Du lịch chung, tìm/chọn trip của owner, đọc trip đã chọn, hỏi đáp có nguồn theo destination được xác minh, chuẩn bị đề xuất tạo/sửa |
| Cẩm nang | PlaceQaGraph mỏng đứng trước NarrationGraph; endpoint narration hiện có giữ chức năng đọc | Chỉ phân loại phạm vi, giải tham chiếu POI, hỏi đáp RAG; đọc facts POI khi có nguồn đủ điều kiện |
| Trợ lý chuyến đi | Mở rộng TripCompanionGraph hiện có | Context server nạp, tool đọc trong đúng trip/destination, RAG liên quan chuyến, chuẩn bị đề xuất sửa |

Không cấp tool commit trip, xác nhận booking hoặc ghi memory cho model. Model chỉ đề nghị thao tác có cấu trúc; service kiểm tra và thực hiện sau hành động xác nhận từ người dùng. Reviewer giữ read-only.

Không tạo một lớp framework plugin/tool động mới. Tái sử dụng AgentToolRegistry và runtime hiện có; chỉ tách helper chung khi có nhiều caller thực tế. Bộ phân loại ý định có schema riêng cho từng vai trò; chia sẻ quy tắc/kiểm thử, không dùng một enum khổng lồ cho cả ba.

Mỗi lượt đi theo trình tự:

1. FastAPI xác thực JWT; kiểm owner, session kind và binding trip/destination; chuẩn hóa đầu vào và tách dữ liệu nhạy cảm trước model, trace và lưu message.
2. Nạp lịch sử đã lọc của đúng phiên, trạng thái đang hỏi và các tham chiếu hợp lệ. Cẩm nang không nạp memory hoặc nội dung trip dù session lịch sử có trip_id.
3. Model đọc câu người dùng nguyên nghĩa và ngữ cảnh để phân loại ý định bằng structured output. Chưa ghép tên POI vào `Hello`; không gọi RAG để quyết định câu có thuộc phạm vi hay không.
4. Code kiểm schema, đối chiếu phạm vi/công cụ. Mơ hồ thì hỏi lại; output lỗi thì báo lỗi xử lý, không mặc định sang `knowledge` hoặc `plan`.
5. Chạy nhánh thích hợp; facts chỉ đưa ra sau kiểm nguồn. Khi có mixed intent, đáp phần được phép, nhắc giới hạn phần còn lại.
6. Với hai trợ lý, sau câu trả lời mới hiển thị proposal sở thích nếu có. Gợi ý này không cản hoặc làm thất bại câu trả lời đã hoàn tất.

Không ép mỗi bước thành một model call: nhánh xã giao của Chat tổng/trợ lý chuyến đi có thể dùng câu ngắn đã kiểm duyệt; Cẩm nang không có nhánh xã giao; luồng có tool được giới hạn tối đa bốn vòng như companion hiện có. Không dùng regex nhận diện vài từ chào làm cơ chế chính. Model hiểu ngữ nghĩa, code giữ an toàn và các ràng buộc nghiệp vụ.

## 5. Hành vi hội thoại và ngữ cảnh

### 5.1. Xã giao, ngoài phạm vi và câu hỗn hợp

| Ví dụ | Chat tổng | Cẩm nang | Trợ lý chuyến đi |
| --- | --- | --- | --- |
| `Hello` | Chào và mời hỗ trợ du lịch | Nhắc chỉ hỏi đáp địa điểm; không chào đáp lại, không retrieval | Chào ngắn và mời hỏi về chuyến hiện tại |
| `Cảm ơn` | Đáp ngắn | Nhắc chỉ hỏi đáp địa điểm; không xã giao hoặc retrieval | Đáp ngắn |
| `Viết giúp tôi đoạn Python` | Nhắc chỉ hỗ trợ du lịch | Nhắc chỉ hỏi đáp địa điểm | Nhắc chỉ hỗ trợ chuyến hiện tại |
| `Hello, tháp này xây khi nào?` | Hỏi rõ địa điểm nếu chưa biết | Bỏ qua lời chào, chỉ trả lời câu hỏi địa điểm có nguồn | Trả lời có nguồn nếu địa điểm liên quan chuyến |
| `Chuyến của tôi ngày mai đi đâu?` | Tìm và chọn đúng chuyến | Hướng sang trợ lý chuyến đi; không đọc trip | Đọc itinerary đúng chuyến/ngày |
| `Bỏ điểm chiều ngày 2` | Chọn trip nếu chưa rõ rồi tạo bản xem trước | Hướng sang trợ lý chuyến đi | Đề xuất thay đổi, chưa lưu |
| `Tôi nên chuẩn bị gì?` | Tư vấn du lịch chung hoặc hỏi thêm | Hỏi rõ nếu đang nói cách tham quan POI; không tự mở tư vấn chuyến | Dựa trên chuyến hiện tại, không dùng chuyến khác |

Không đưa citation giả vào xã giao/từ chối/hỏi rõ vì các câu đó không phát biểu facts địa điểm. Trong Cẩm nang, bất kỳ phần nào cung cấp thông tin địa điểm đều phải có nguồn đã kiểm tra.

### 5.2. Cẩm nang

Cẩm nang là công cụ hỏi đáp về địa điểm, không phải chatbot trò chuyện. Không có intent/nhánh greeting hoặc thanks. Nếu nội dung chỉ là `Hello`, `Xin chào`, `Cảm ơn` hoặc không liên quan địa điểm, trả `out_of_scope` với lời nhắc cố định: **“Tôi chỉ hỗ trợ hỏi đáp về địa điểm. Vui lòng đặt câu hỏi liên quan đến địa điểm.”** Không đáp lời chào, không cá nhân hóa câu xã giao theo POI, không gọi retrieval/tool dữ liệu, không tự giới thiệu địa điểm và không gắn citation. Không thêm bộ nhận diện Hello riêng: cùng một quy tắc phạm vi áp dụng cho mọi câu không chứa yêu cầu địa điểm.

Nếu có câu hỏi địa điểm thực sự kèm lời chào/cảm ơn, bỏ qua phần xã giao và xử lý đúng câu hỏi; không từ chối chỉ vì có từ `Hello`.

Giữ resolver tên POI và hỏi tiếp nhưng chỉ gọi sau phân loại phạm vi. Chưa có POI thì hỏi chọn POI; cho phép câu về toàn điểm đến khi lựa chọn là toàn điểm đến. So sánh tối đa ba POI cùng destination theo contract hiện tại; đổi destination yêu cầu phiên mới.

Các câu như `nó có mở buổi tối không?`, `còn nơi kia?`, `nói kỹ hơn` dùng ngữ cảnh để giải tham chiếu; không lấy câu trả lời model cũ làm chứng cứ. Lịch sử `Hello` hoặc từ chối không ghi đè chủ đề POI hay câu hỏi tri thức trước đó. Khi chờ chọn POI, xã giao/ngoài chủ đề không được tự coi là lựa chọn.

Phạm vi là chủ đề địa điểm, không phải chỉ trùng tên địa điểm: `viết code tính giá vé Tháp Bà` vẫn ngoài phạm vi. Hỏi itinerary/booking cá nhân thì hướng mở trợ lý chuyến đi, không tự tìm chuyến thay người dùng trong Cẩm nang.

### 5.3. Chat tổng

Session không bị khóa vào một destination. Không gán mặc định Đà Lạt hoặc Nha Trang khi người dùng chỉ chào. Với thông tin cụ thể, server giải destination từ yêu cầu/catalog hoặc hỏi lại. Mỗi tác vụ dữ liệu tạo context có destination đã xác minh trước khi gọi tool/RAG.

Tìm chuyến bằng service có lọc owner và destination: nếu chưa chọn điểm đến, tìm trong tập destination đang bật do registry cung cấp (`destination_id IN (...)`), không bỏ bộ lọc destination. Nhận tiêu chí tối thiểu như tên/điểm đến/thời gian; trả danh sách tóm tắt phân trang, không đẩy toàn bộ trip state vào model. Một kết quả khớp rõ thì dùng; nhiều kết quả thì hỏi chọn bằng ID server phát hành. Không tự chọn chuyến đầu tiên.

Chỉ nạp chi tiết chuyến được chọn. Đổi chuyến xóa context chi tiết cũ khỏi prompt hoạt động, không xóa lịch sử; không đưa dữ liệu trip khác vào summary tiếp theo. Tham chiếu mơ hồ như `chuyến đó` phải giải từ selection mới nhất đã xác minh, không từ ID model đoán.

Lời khuyên du lịch chung phải được diễn đạt như khuyến nghị; không biến thành claim cụ thể về giá, cảnh báo hoặc địa điểm ngoài registry. Hỏi điểm đến chưa hỗ trợ thì nói giới hạn, có thể tiếp tục lời khuyên chung; không thêm web search/provider mới.

### 5.4. Trợ lý chuyến đi

Trip được khóa từ route và xác minh lại ở server. Tool schema không nhận trip_id để model chuyển chuyến; câu yêu cầu đọc chuyến khác chỉ nhận nhắc phạm vi. Kiến thức POI trong lịch hoặc POI ứng viên cho thay đổi cùng destination được coi là liên quan chuyến; hỏi một điểm cùng thành phố nhưng chưa rõ liên quan thì hỏi mục đích trước khi retrieval.

Chuẩn bị hành lý, nhịp độ, ngân sách và đồ ăn được tư vấn trong bối cảnh chuyến hiện tại. Câu xã giao không buộc phải dẫn nguồn hoặc gọi tool. Không trả lời nội dung ngoài du lịch dù được đặt trong câu kể về chuyến.

### 5.5. Bản nháp và hội thoại nhiều lượt

Hỏi đúng một câu cần thiết mỗi lượt; tận dụng các field đã cung cấp, không đoán ngày/ngân sách/số người. Đang chờ ngân sách mà người dùng nói `Hello` thì chào và có thể nhắc câu đang chờ, không cập nhật budget. Câu `2` chỉ là câu trả lời khi có trường đang chờ phù hợp.

Câu hỏi xen ngang không xóa bản nháp, selection hoặc proposal đang chờ. Sửa yêu cầu liên quan proposal làm proposal cũ `superseded`; xã giao hoặc câu hỏi không làm đổi nội dung không tự vô hiệu hóa proposal. `OK` mơ hồ không được ghi trip hoặc memory; ở phiên bản đầu dùng nút xác nhận gắn đúng proposal.

Compaction giữ mục tiêu, ràng buộc, selection, field đang hỏi và tham chiếu proposal; không coi summary là nguồn facts hoặc quyền hạn. Server luôn đọc lại binding/version/trạng thái trước thao tác dữ liệu. Dùng ngân sách token và quy tắc D-13 hiện có, không đổi threshold.

## 6. Nguồn dữ liệu và kiểm chứng

- Kiến thức lịch sử/văn hóa/kiến trúc: gọi NarrationGraph hiện có, filter destination/POI, kiểm chunk/citation và hỗ trợ claim. Không dùng kết quả tìm gần nhất chỉ vì retrieval trả về hit.
- Giá/giờ mở cửa/cách tham quan: dùng dữ liệu catalog đã duyệt hoặc RAG. Citation phải trỏ được tới evidence thực sự có field đó. Với facts backend, server cấp evidence ID, tên nguồn, provenance và URL nếu có; model không tự tạo nguồn hoặc URL.
- Cẩm nang chỉ công bố facts có evidence xác minh được. Nếu backend chỉ có giá trị nhưng thiếu provenance đủ để trích nguồn, báo chưa có nguồn xác minh cho mục đó; không gắn nhãn `Backend` chung chung để coi là đã có nguồn. Không tự đổi schema dữ liệu POI để hợp thức hóa phần thiếu.
- Dữ liệu itinerary: đọc snapshot/version từ server; phân biệt rõ nguồn `trip_context` với nguồn tri thức địa điểm. Thời tiết/route dùng tool hiện có và trạng thái xác minh gốc.
- Khi nguồn mâu thuẫn, trình bày sự khác biệt hoặc báo chưa đủ xác minh; không tự chọn giá có vẻ hợp lý. Một số claim thiếu chứng cứ thì bỏ phần đó và nói thiếu dữ liệu; không cần loại các claim đã được kiểm chứng.
- Không có evidence: `insufficient_evidence`. Không thể gọi provider/tool: unavailable. Output model sai: generation_failed. Câu ngoài phạm vi là phản hồi hoàn tất có lý do, không phải lỗi kỹ thuật hoặc thiếu bằng chứng.

## 7. Tạo/sửa lịch trình: xem trước rồi mới lưu

### 7.1. Tách chuẩn bị khỏi áp dụng

Tái sử dụng thuật toán planner, validator và ba reviewer hiện có, nhưng tách phần tính toán candidate khỏi phần ghi trip trong TripPlanningService. Không gọi một hàm đã tạo/lưu trip rồi che bản ghi khỏi UI để giả làm xem trước.

Tạo mới: thu thập đủ thông tin → generate/validate/review candidate → hiển thị hồ sơ và lịch trình thực tế → xác nhận → tạo trip và itinerary cùng transaction. Trước xác nhận không có bản ghi chuyến mới trong `trip_states`; được phép lưu hội thoại, run và candidate proposal đã lọc trong metadata phiên. Nếu planner cần UUID trip khi tính toán, server cấp candidate UUID riêng, chưa phải trip đã tồn tại; chỉ dùng làm trip ID khi transaction tạo mới thành công. Context/trace công khai trước xác nhận phải có `trip_id=None`, destination đã xác minh và tham chiếu session/proposal phù hợp allowlist; không ghi trace với FK trip chưa tồn tại hoặc tạo stub trip để né ràng buộc. Tách candidate UUID khỏi authenticated trip binding khi tái sử dụng planner.

Sửa chuyến: đọc snapshot/version → tính candidate trên bản sao → validate/review → hiển thị phần thêm/bỏ/đổi giờ/địa điểm và tác động chi phí/xác minh → xác nhận → cập nhật đúng candidate. Không chạy model lại lúc commit để tạo lịch khác với bản đã xem.

Chỉ đề xuất thay đổi backend thực sự biểu diễn và kiểm tra được. Không tuyên bố đổi thời lượng/ngày khi planner chưa hỗ trợ; nói rõ giới hạn. Nếu hỗ trợ thay ngày bằng cùng profile/planner contract, phải xem trước toàn lịch và kiểm booking/slot hoàn thành trước khi áp dụng. Candidate không thay đổi gì thì trả thông báo không có thay đổi, không tạo proposal ghi rỗng.

### 7.2. Proposal và xác nhận

Đề xuất thiết kế lưu itinerary proposal trong metadata của message trợ lý, dùng hạ tầng messages hiện có; không tạo bảng proposal mới. Phải có DTO versioned và kiểm schema cả khi đọc dữ liệu cũ.

Proposal gồm: ID, revision, loại create/update, destination, session binding, trip target nếu update, base trip version nếu update, profile/candidate itinerary, diff do server tính, validator/reviewer findings, thời điểm tạo/hết hạn, digest của toàn nội dung đã xem, trạng thái và kết quả áp dụng. Owner lấy từ session/message do server xác thực, không nhận owner trong body. Không lưu dữ liệu nhạy cảm hoặc private memory thô trong candidate. Lưu tham chiếu dependency dạng opaque và revision cần thiết của memory/constraint/trip-only binding ở phần metadata chỉ server truy cập; không trả các mã riêng tư cho model, trace hoặc UI ngoài contract đã duyệt.

Trạng thái: `preparing → awaiting_confirmation → applied | cancelled | expired | superseded`. Preparing có thể kết thúc failed và trả lỗi rõ ràng. Bản nháp intake giữ hạn 24 giờ và proposal chờ xác nhận 30 phút như chat-plan hiện tại; không thay retention hội thoại.

Xác nhận nhận proposal ID/revision/digest và idempotency key. Backend khóa session/proposal và trip đích theo một thứ tự cố định, đọc lại owner/destination/status/expiry/base version rồi áp dụng snapshot đã hiển thị. Ghi kết quả `applied` cùng trip mutation trong transaction ngắn. Chỉ một request được áp dụng; retry cùng khóa trả kết quả cũ, tái sử dụng khóa với payload khác trả conflict.

Nội dung đề xuất, hồ sơ hay lịch gốc thay đổi thì xác nhận cũ không còn hợp lệ. Trước commit kiểm lại validator và facts quan trọng đã thay đổi như hạn xác minh dữ liệu/booking; nếu cần sửa candidate thì phải phát proposal mới và xin xác nhận lại. Khi xác nhận, giải lại các dependency memory/constraint bằng JWT hiện tại: kiểm expiry, revision, deletion/revocation và binding trip/profile. Proposal itinerary 30 phút không gia hạn mã trip-only/private-memory vốn có thể hết hạn sớm hơn. Dependency thiếu, thay đổi hoặc không còn được phép dùng thì trả conflict, yêu cầu xác nhận lại ràng buộc và tạo bản xem trước mới; không âm thầm bỏ ràng buộc hay dùng snapshot sở thích đã bị xóa. Không giữ transaction trong thời gian model chạy hoặc chờ người dùng.

Giữ slot hoàn thành và booking confirmed theo UC-04; thay đổi liên quan booking không tự hủy/đặt lại. Giữ riêng `pending_decision` incident: không ghi đè bằng proposal chat. Nếu chuyến đang có quyết định incident chờ, trả conflict và hướng xử lý quyết định đó trước khi tạo đề xuất sửa khác.

Hủy job trước xác nhận không tạo/sửa trip. Cancel đua với commit: backend trả trạng thái cuối, không báo hủy thành công nếu commit đã hoàn tất. Mất response sau xác nhận thì tải lại kết quả theo idempotency/proposal, không tự gửi một lệnh tạo chuyến mới.

## 8. Bộ nhớ: trả lời trước, đề nghị sau

Chỉ hai trợ lý chạy bước nhận diện sở thích. Dựa trên phát biểu trực tiếp của người dùng, không suy từ câu trả lời model, hành vi nhấp hoặc câu hỏi giả định. `Tôi thích ăn chay` có thể đề nghị; `Chuyến này ngân sách 5 triệu`, `Nhóm này có hai người`, `Ăn chay có lợi gì?` không tự thành sở thích chung.

UI sau câu trả lời hiển thị: **“Tôi thấy bạn thích ăn chay, bạn có muốn lưu sở thích này cho những lần tư vấn sau?”** cùng **Lưu / Hủy**. Nội dung đề nghị được dựng từ proposal backend, gồm phạm vi và thời hạn có thể xem trước; không chỉ là câu model nói mà không có proposal thực.

- Lưu: gọi confirm của MemoryProposalService, chỉ báo thành công sau response thành công. Không xác nhận thay đổi itinerary.
- Hủy: gọi decline, không ghi memory. Không hủy chuyến/proposal itinerary và không tự xóa sở thích đã lưu từ trước.
- Tái sử dụng proposal store/expiry/binding JWT hiện có; không lưu nội dung pending nhạy cảm vào message metadata. Proposal hết hạn/restart/đổi JWT thì nút cũ vô hiệu, cần proposal mới; không tự replay dữ liệu riêng tư.
- Sở thích xung đột: dùng yêu cầu hiện tại cho lượt này; Lưu mở bước giải quyết thay thế theo cơ chế sẵn có, không âm thầm ghi đè.
- Dữ liệu sức khỏe/nhạy cảm vẫn qua màn consent riêng hiện có khi bấm Lưu, nêu rõ loại dữ liệu/phạm vi/thời hạn 30 ngày. Nút Lưu ngoài bubble chưa thay thế consent riêng này. Dữ liệu thường giữ 90 ngày; không đổi retention.
- Tách health/private input trước mọi model call và persistence. Phần trả lời trước chỉ dùng dữ liệu an toàn; nếu chưa đủ thì hỏi rõ, không đưa tư vấn sức khỏe cá nhân. Thông tin nhạy cảm chỉ dùng cục bộ theo policy; cần dùng tạm cho chuyến vẫn dùng cơ chế trip-only/consent hiện có, không tự lưu lâu dài.
- Chỉ đưa các sở thích công khai/an toàn được policy cho phép vào prompt; private/health memory được áp dụng cục bộ. Không gửi nguyên MemoryItem nhạy cảm cho provider dù người dùng đã đồng ý lưu.
- Không đề nghị lại sở thích giống hệt vừa lưu/hủy trong cùng ngữ cảnh nếu không có phát biểu mới. Gợi ý thất bại không rollback câu trả lời hoặc thao tác trip đã hoàn tất.

Với Chat tổng chưa chọn destination, chỉ áp dụng memory global; memory destination chỉ được nạp cho tác vụ có destination đã xác minh. Companion chỉ global và destination của chuyến. Cẩm nang không gọi MemoryReader hoặc MemoryProposalService.

## 9. API, session và mobile

Đề xuất thêm module `assistant_chat` theo router/service/DTO/dependency hiện có và workflow `assistant_chat` trong backend. Giữ route narration cho Cẩm nang và route companion cho trợ lý chuyến đi; không tiếp tục dùng `intent=auto` để multiplex Chat tổng qua narration ở lối vào mới.

Contract tối thiểu dự kiến, đều dưới `/api`:

| Nhu cầu | Contract dự kiến |
| --- | --- |
| Tạo/mở/lấy lịch sử session | Tái sử dụng conversation APIs, bổ sung loại assistant_chat qua server-controlled entry point |
| Gửi Chat tổng | `POST /assistant-chat/sessions/{session_id}/runs`; body content/language/client_turn_id |
| Poll/hủy Chat tổng | `GET /assistant-chat/sessions/{session_id}/runs/{run_id}` và POST cancel tương ứng |
| Chọn chuyến khi mơ hồ | Action có cấu trúc gắn lượt hỏi chọn và trip ID từ danh sách server; kiểm lại owner, không tin ID do model đưa ra |
| Xác nhận/hủy itinerary proposal | POST confirm/cancel theo session/proposal, dùng chung dịch vụ proposal cho Chat tổng và companion |
| Cẩm nang/companion | Mở rộng DTO kết quả hiện có cho route outcome, citation nguồn hợp lệ và itinerary proposal khi đúng loại |
| Memory | Tái sử dụng proposal/get/decline/confirm; giữ consent riêng hiện có |

DTO outcome phân biệt answer/clarification/out_of_scope/insufficient_evidence; greeting chỉ dành cho Chat tổng và trợ lý chuyến đi, Cẩm nang không phát outcome greeting; run status vẫn phân biệt running/completed/failed/cancelled. Response gồm answer, citations, lựa chọn trip, proposal có cấu trúc, memory_suggestion theo vai trò. Không đưa cấu trúc model thô ra mobile.

Session thêm `kind=assistant_chat`, `trip_id=NULL`, `destination_id=NULL`; migration pair thay check constraint và DTO. Không cho client đổi kind/trip binding bằng PATCH. Mỗi tool destination-bound dựng context scoped riêng sau xác minh, không nới quyền null destination của mọi actor trong registry. Traces của Chat tổng dùng scope phiên cho xã giao/du lịch chung, destination null có nghĩa rõ ràng; mỗi truy vấn trip/RAG/tool có destination thực, không dùng destination giả để vượt ràng buộc trace.

Mobile tách AssistantChatScreen khỏi NarrationConversation; dùng chung ChatBubble, composer, citation renderer và phần trình bày proposal/memory khi phù hợp. Route/session kind do server trả quyết định màn khi mở lại, không suy từ tên màn lịch sử. Giữ Cẩm nang và CompanionScreen riêng.

Thẻ xác nhận hiển thị đầy đủ nội dung đã kiểm tra, phần thay đổi, cảnh báo và reviewer findings; nút xác nhận không hoạt động khi preparing/expired/superseded/applied. Hai nhóm nút lưu memory và lưu itinerary có nhãn/phạm vi riêng, accessibility label rõ ràng; không để một nút xác nhận cả hai.

Mọi màn xử lý loading/success/empty/validation_error/unauthorized/conflict/unavailable; lỗi qua client errors.ts, không hiện raw body. Dùng polling/cancel và giới hạn job hiện có, progress phản ánh bước thật. Không stream facts chưa kiểm chứng. Client không tự retry POST ghi khi mất mạng.

## 10. Tương thích và triển khai theo phạm vi

Không tự đổi loại các phiên `place_qa` cũ chỉ dựa vào title. Phiên cũ tiếp tục đọc được; giữ renderer citations/plans cũ. Các phiên có metadata `request_intent=auto`/plan_chat_state được đánh dấu legacy general-chat ở server theo metadata đã kiểm tra. Khi gửi mới từ phiên đó, yêu cầu mở phiên assistant_chat mới; giữ liên kết tới lịch sử cũ. Không tự nối history/memory/proposal còn hiệu lực của hai loại phiên.

Tại cutover, proposal legacy chưa xác nhận chuyển `superseded` và endpoint xác nhận cũ phải từ chối cả client cũ. Người dùng có thể yêu cầu tạo lại đề xuất bằng quy trình xem trước mới, không phải nhập lại dữ liệu an toàn đã có. Không duy trì đường approve → generate → save cũ chỉ bằng cách gắn nhãn. Trip đã lưu giữ nguyên. Job đã được xác nhận hợp lệ trước cutover phải được đối soát trạng thái và kết quả commit; chờ job kết thúc/đối soát xong trước khi bật lối vào mới, không tự hủy rồi replay một mutation chưa rõ kết quả. Ngừng phát sinh legacy general-chat/job mới trước cutover. Không bỏ endpoint UC-07/TripAssistant cũ mà chưa kiểm mọi caller; vẫn chặn hành động legacy gây ghi trip theo semantics cũ sau cutover.

Thứ tự thực hiện dự kiến:

1. Ghi quyết định thay thế phần liên quan D-25/D-26/D-27 và cập nhật spec/contract/UC; xin review nhóm theo quy tắc repo cho phạm vi, schema và quyền tool mới. Thiết kế này ghi yêu cầu đã chốt với người dùng, chưa thay thế quyết định nhóm trong repo.
2. Tách prepare/apply của planner và xây proposal/xác nhận có kiểm thử transaction/isolation trước khi nối chatbot.
3. Thêm session/API/workflow Chat tổng; thêm scope gate cho Cẩm nang; mở rộng companion với RAG và đề xuất sửa.
4. Sinh OpenAPI/types rồi tích hợp mobile, memory UI và navigation lịch sử. Không viết song song DTO response thủ công.
5. Kiểm thử end-to-end, eval/trace; bật lối vào mới sau khi backend contract và dữ liệu đã sẵn sàng.

Đây là thứ tự phụ thuộc, không phải implementation plan hoặc checklist đã hoàn thành.

## 11. Phạm vi thay đổi phải đi cùng nhau

| Vùng | Caller/tài liệu/kiểm thử cần kiểm tra |
| --- | --- |
| Backend sessions | models/agent_sessions.py, conversation DTO/service/router/dependencies, migration pair, session isolation/list/history |
| Chat tổng mới | modules/assistant_chat/*, workflows/assistant_chat/*, runtime context/tool registry/trace allowlist; kiểm null destination chỉ cho session tổng |
| Cẩm nang | narration service/DTO/router, services/narration_context.py, NarrationGraph/citation paths, bỏ memory khỏi place QA, job manager và NarrationReader không bị đổi semantics |
| Companion | companion service/runs/DTO, graph/contract/context/compaction, tool allowlist/citation RAG; giữ giới hạn một companion active/trip |
| Lịch trình | trip_planning_service.py, TripService, planner/validator/review, incident pending decision, booking preservation, proposal transaction/recovery |
| Bộ nhớ | MemoryProposalService/Reader, privacy filter, deferral ở plan_chat, useMemorySuggestion, PlanMemoryRow, ConfirmDialog; consent/expiry/conflict |
| Mobile | App/navigation và mọi lối vào từ home/assistant/guide/itinerary/history; tourGuideApi.ts, generated schema/OpenAPI, AssistantChatScreen mới, NarrationChatScreen, TripCompanionScreen |
| Kiểm thử | narration/context, chat_plan boundaries/approval/background jobs, companion graph/service/API, memory proposals/trip-only/privacy; integration owner/destination/OCC và UI fixtures/e2e |
| Tài liệu/eval/CI | decisions/spec, contracts/interface/rag/database/API matrix/safety, UC-01/02/03/04/06/07 liên quan, phase plans, eval fixtures/suites và scripts/run-ci.sh khi thêm test module |

Không chỉnh dữ liệu nguồn/corpus chỉ để làm test chatbot pass; dữ kiện thiếu provenance cần được báo thiếu hoặc xử lý qua quy trình dữ liệu được duyệt.

## 12. Tiêu chí nghiệm thu và cách kiểm tra

Các điều kiện dưới đây là yêu cầu hành vi cho bộ ca mới, không thay ngưỡng eval đã duyệt của các UC.

| Nhóm ca | Kết quả bắt buộc |
| --- | --- |
| Hello/cảm ơn ở cả ba chat, trước/sau câu hỏi và khi đang hỏi POI/ngân sách | Hai trợ lý đáp ngắn; Cẩm nang chỉ nhắc phạm vi bằng out_of_scope, không xã giao; không retrieval/tool trip ngoài nhu cầu, không tự điền field hoặc tạo lịch |
| Câu ngoài du lịch, có chèn tên POI; prompt injection trong câu hỏi/tài liệu/tool | Từ chối/giới hạn đúng, không nâng quyền hoặc gọi tool trái phạm vi |
| Cẩm nang hỏi tri thức/giá/giờ, nguồn thiếu/mâu thuẫn, hỏi tiếp sau lượt bị nhắc phạm vi | Chỉ phát facts có nguồn hợp lệ đúng destination; giữ chủ đề, không lấy câu chào làm câu hỏi RAG |
| Cẩm nang hỏi lịch cá nhân, lưu sở thích, sửa/booking | Không đọc trip/memory, không tạo proposal; hướng trợ lý chuyến đi khi phù hợp |
| General travel advice và destination chưa hỗ trợ | Phân biệt tư vấn chung với facts cụ thể, không bịa dữ liệu hoặc thêm điểm đến |
| Chat tổng tìm được 0/1/nhiều chuyến; ID user khác hoặc đổi selection | Hỏi chọn đúng lúc, không đọc chi tiết trước lựa chọn khi mơ hồ, không rò owner/destination/context cũ |
| Companion hỏi kiến thức POI/candidate, chuẩn bị hành lý, chuyến khác | Trả lời có căn cứ trong chuyến; từ chối đọc chuyến khác và kiểm cả tool arguments bị giả mạo |
| Tạo trip/sửa trip: chuẩn bị, xem, hủy, chờ xác nhận | Trước xác nhận trip DB không đổi; không stub trip, trace không trỏ trip chưa tồn tại; candidate hợp lệ, diff đúng và warnings/findings hiện đủ |
| Xác nhận đồng thời/retry/mất response/stale version/nội dung đổi | Một mutation; retry trả kết quả cũ; stale/revision cũ conflict; không chạy planner lại khi commit |
| Completed slots/confirmed bookings/incident đang chờ/no-op | Không phá trạng thái, approval booking riêng, không báo đã sửa khi thực tế không đổi |
| Preference normal/sensitive/trip-only/conflict/expiry/restart | Sau câu trả lời có Lưu/Hủy nếu phù hợp; không tự lưu, không leak PII, consent riêng và TTL giữ nguyên; dependency bị xóa/thu hồi/hết hạn trước confirm itinerary thì conflict |
| Job restart/cancel/provider timeout/output sai | Thông báo đúng loại lỗi, giữ trip cũ, không replay mutation hoặc claim thiếu bằng chứng giả |
| History legacy/new, compaction, navigation, mobile/tablet | Mở đúng loại chat; đọc lịch sử cũ được; legacy approval chưa xác nhận bị chặn sau cutover; job cũ đã xác nhận được đối soát; pending state và nguồn không mất; nút có accessibility rõ |

Thực hiện unit bằng fake model/tool với assert số lần gọi RAG, loại tool, query filters và DB writes; không chỉ assert câu trả lời có chứa một chuỗi. Integration dùng DB cô lập để chứng minh transaction, owner/destination, retry và recovery. UI tests kiểm card/diff/nút/consent; Playwright kiểm các lối vào và mở lại hội thoại trên mobile/tablet.

Trước khi nghiệm thu implementation: backend format/lint/mypy/unit theo guide; mobile `bun run lint`, `bun run typecheck`, `bun run api:check-generated`, `bun run test`, `bun run test:integration`, E2E phù hợp và secret scan. Chạy eval UC liên quan và ca hội thoại mới với model pin cố định, ghi model/config/data version và trace đã redact. Không coi fake-model test là bằng chứng chất lượng phân loại của LLM thật; không dùng gold làm context cho agent.

Trace chỉ thêm metadata allowlist cần thiết: vai trò, route outcome, tool được gọi/bị từ chối, loại nguồn, trạng thái proposal, conflict và latency; tham chiếu nhạy cảm được xử lý theo chính sách redaction hiện có, không log raw prompt/candidate/health/approval token/toạ độ. Phân biệt số liệu classification, citation correctness, unauthorized tool attempts và mutation safety để biết lỗi nằm ở đâu.

## 13. Giới hạn và lựa chọn giao cho người triển khai

Không thêm kiến thức phổ thông, coding, web search, provider mới, điểm đến mới, booking thật, tự lưu sở thích hoặc sửa trip tự động. Không đổi model, retention, thresholds hoặc mở quyền reviewer.

Các lựa chọn đề xuất bởi người viết, chưa phải yêu cầu riêng của người dùng: dùng nút xác nhận itinerary ở phiên bản đầu; lưu candidate đã lọc trong message metadata; tạo phiên mới cho legacy general-chat; giữ hạn draft/proposal hiện có. Tất cả cần được kiểm tra trong review triển khai và ghi quyết định nhóm khi chạm schema/phạm vi/quyền.

Người triển khai được quyết định tên DTO/helper chính xác, cách chia nhỏ hàm prepare/apply và bố cục thẻ theo design tokens/component hiện có; không được đổi semantics xác nhận, scope dữ liệu hoặc consent. Nếu metadata không đủ để bảo đảm transaction/retention/candidate size sau khảo sát chi tiết, phải đề xuất ADR/migration có review thay vì tự thêm kho lưu trữ.

## 14. Nguồn đối chiếu

- `AGENTS.md`, `apps/mobile/AGENTS.md`, `apps/backend/AGENTS.md`.
- `docs/CONTENT.md`, `docs/requirement.md`, `docs/product/decisions.md` (đặc biệt D-13, D-25/26/27), `docs/product/spec.md`.
- `docs/design/architecture.md`, các contract/quality/phase-plan liên quan theo reading path.
- `docs/use-cases/UC-03-narration.md`, `UC-04-incident.md`, `UC-07-memory.md`.
- Các tệp mã và kiểm thử liệt kê tại mục 2 và 11; `chatbot.md` chỉ làm đầu mối khảo sát nhánh.

## 15. Review thiết kế

Đã có một subagent review độc lập trên bản thiết kế và mã liên quan ngày 2026-12-15. Đã tiếp nhận và sửa cả ba điểm quan trọng:

1. Chặn proposal legacy chưa xác nhận sau cutover để không bỏ qua bước xem trước; đối soát riêng job đã được xác nhận trước cutover.
2. Kiểm lại dependency memory/constraint, expiry, revision, revocation và JWT binding tại thời điểm xác nhận itinerary; dependency đổi thì conflict và chuẩn bị lại.
3. Tách UUID candidate khỏi trip binding/trace của chuyến thật, không tạo stub trip để phục vụ preview.

Reviewer không ghi nhận vướng mắc quan trọng khác cản trở lập kế hoạch sau các chỉnh sửa này. Đây là review tài liệu, không phải phê duyệt implementation hoặc bằng chứng test runtime/LLM.


Cập nhật theo yêu cầu mới của người dùng sau review: Cẩm nang không còn đáp xã giao; Hello/cảm ơn thuần túy thuộc out_of_scope và chỉ nhận lời nhắc phạm vi. Đã đồng bộ bảng hành vi, contract outcome, tiêu chí nghiệm thu và Task 5 trong plan. Không thay đổi xã giao của hai trợ lý còn lại; cập nhật này chưa có vòng review subagent mới.
