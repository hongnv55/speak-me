# Tính năng

[English](../en/features.md) | **Tiếng Việt** · [README](../../README.vi.md) · [Kiến trúc](architecture.md) · [Triển khai](deployment.md)

Giao diện có bốn mục: **Nói**, **Ôn lỗi**, **Lịch sử** và **Dashboard**.

## Nói

Chọn chủ đề, độ khó, cách sửa và giọng đọc rồi bắt đầu nói. Alex chào và hỏi câu đầu tiên.

| Tùy chọn | Lựa chọn |
|---|---|
| Chủ đề | nói tự do, kể về một ngày, công việc và họp hành, phỏng vấn xin việc, du lịch, nhà hàng ăn uống, bắt chuyện làm quen |
| Độ khó | dễ, vừa, khó |
| Cách sửa | sửa cả câu chưa hay, hoặc chỉ sửa câu sai |
| Giọng | bốn giọng Mỹ hoặc bốn giọng Anh, tùy `KOKORO_LANG` |

Bạn có thể nói chen để ngắt lời Alex, hoặc gõ câu khi không dùng được micro.

### Alex sửa lỗi thế nào

| Câu của bạn | Alex nói |
|---|---|
| Sai ngữ pháp hoặc sai từ | `Quick fix: "<câu đúng>"`, rồi đáp ngắn và hỏi tiếp |
| Đúng nhưng chưa tự nhiên | `More natural: "<câu hay hơn>"`, rồi đáp ngắn và hỏi tiếp |
| Đã tốt | Đáp ngắn và hỏi tiếp, không sửa |

Nếu model "sửa" thành y nguyên câu cũ, app bỏ câu sửa đó. Dấu câu, chữ hoa, tiếng ậm ừ và từ lặp được bỏ qua vì chúng do khâu nhận giọng nói tạo ra.

### Giải thích

Với mỗi câu được sửa, màn hình hiện tối đa ba thay đổi kèm giải thích tiếng Việt, mỗi thay đổi có loại lỗi như thì, mạo từ, giới từ. Phần này chỉ được viết khi cuộc trò chuyện đang rảnh và dừng ngay khi bạn nói, nên không làm Alex chậm đi.

## Ôn lỗi

Mọi câu từng được sửa nằm ở đây. Bạn che đáp án, thử nói lại cho đúng, nghe lại giọng mình và đánh dấu câu đã nhớ.

## Lịch sử

Mỗi buổi lưu toàn bộ hội thoại, câu sửa và bản ghi âm. Xóa buổi nào thì bản ghi âm của buổi đó cũng bị xóa.

**Soát lại buổi này** kiểm tra lại từng câu bằng một model riêng có bước suy luận. Việc này lâu hơn nhưng bắt được lỗi mà lúc trò chuyện có thể bỏ sót. Model chỉ được nạp khi soát và tắt ngay sau đó. Không soát được khi đang nói chuyện.

## Dashboard

Mở được cả khi đang nói.

| Số liệu | Ý nghĩa |
|---|---|
| Im lặng | Thời gian app chờ trước khi coi là bạn đã nói xong |
| Nghe | Chuyển giọng nói thành chữ |
| Nghĩ | Từ lúc có chữ đến khi có câu trọn vẹn đầu tiên của câu trả lời |
| Cất giọng | Biến câu đó thành đoạn âm thanh đầu tiên |
| Thời gian chờ | Tổng cộng, từ lúc bạn ngừng nói đến khi Alex cất tiếng |

Ngoài ra còn có số token mỗi giây, mức dùng ngữ cảnh, số lần tự tóm tắt, RAM và CPU của từng thành phần, và bảng so sánh các model đã dùng.

## Giới hạn

- Mỗi lúc chỉ một cuộc trò chuyện.
- Model nhỏ có thể bỏ sót lỗi hoặc sửa nhầm câu đã tốt. Chạy `bash start.sh test` để đo trên máy bạn.
- App không chấm phát âm, vì gia sư chỉ nhìn thấy phần chữ.
