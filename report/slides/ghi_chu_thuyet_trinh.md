# Ghi chú thuyết trình: Tái nhập viện 30 ngày ở bệnh nhân đái tháo đường

## Slide 1. Số lần nhập viện năm trước và tái nhập viện 30 ngày ở bệnh nhân đái tháo đường

(0:00–0:30) Chào thầy/cô và các bạn. Nhóm trình bày đề tài: số lần nhập viện trong năm trước có liên quan thế nào với việc tái nhập viện trong 30 ngày ở bệnh nhân đái tháo đường. Bài gồm 4 phần: bối cảnh, dữ liệu và quy trình quản lý dữ liệu, kết quả, và ứng dụng.

## Slide 2. Vấn đề và người dùng

(0:30–1:30) Tái nhập viện trong 30 ngày là chỉ số chất lượng quan trọng: tốn kém, và thường cho thấy chuyển tiếp sau xuất viện chưa tốt. Người bệnh đái tháo đường có nguy cơ cao. Bệnh viện không thể theo dõi sát tất cả, nên cần một tiêu chí đơn giản, có sẵn lúc xuất viện. Ba nhóm người dùng: quản lý chất lượng, nhóm xuất viện và trưởng nhóm chăm sóc đái tháo đường. Mỗi sản phẩm của nhóm (hình, bảng, dashboard) đều trả lời câu hỏi của một trong ba người dùng này và hỗ trợ một quyết định cụ thể.

## Slide 3. Câu hỏi nghiên cứu

(1:30–2:15) Câu hỏi: số lần nhập viện nội trú trong 12 tháng trước có liên quan với tái nhập viện trong 30 ngày không, sau khi hiệu chỉnh tuổi. Đơn vị phân tích là lượt nhập viện. Phơi nhiễm chia 4 nhóm, nhóm 0 lần là tham chiếu. Kết cục là tái nhập viện dưới 30 ngày. Mô hình là hồi quy logistic, và vì một bệnh nhân có nhiều lượt nên khoảng tin cậy dùng sai số chuẩn cluster-robust theo bệnh nhân. Biến này được chọn vì có sẵn trong hồ sơ, không cần xét nghiệm thêm.

## Slide 4. Dữ liệu: sẵn có, chất lượng và độ bao phủ

(2:15–3:15) Dữ liệu công khai trên UCI, trích từ kho hồ sơ bệnh án Health Facts: 101.766 lượt của 71.518 bệnh nhân tại 130 bệnh viện. Ba biến của câu hỏi chính đầy đủ 100%. Khảo sát cho thấy ba loại thiếu khác nhau: thiếu thật, mã hành chính không rõ, và xét nghiệm không làm. Loại thứ ba không phải dữ liệu thiếu mà là thông tin. Gần một nửa số lượt thuộc bệnh nhân nhập viện nhiều lần, nên dữ liệu tương quan. Dữ liệu không có mã bệnh viện, nên không so sánh giữa bệnh viện và không có bản đồ.

## Slide 5. Sáu bước, mỗi bước một script, chạy lại được

(3:15–4:15) Quy trình theo đúng các bước chuẩn: thu thập, tích hợp, làm sạch, đảm bảo chất lượng, lưu trữ, chuẩn bị dữ liệu phân tích. Mỗi bước là một script riêng, chạy lại được và dừng nếu lỗi. Tích hợp: giải mã mã hành chính bằng IDS_mapping (khớp 100%), nhóm mã ICD-9 theo đúng khoảng của bài báo Strack, gán 23 cột thuốc vào nhóm thuốc. Dữ liệu chia vùng raw, cleaned, curated và kho DuckDB. Toàn bộ chạy lại bằng một lệnh hoặc qua Docker.

## Slide 6. Làm sạch và đảm bảo chất lượng

(4:15–5:15) Hai quy tắc loại dòng: 3 lượt giới tính không rõ, và 2.423 lượt tử vong hoặc chuyển chăm sóc cuối đời, vì những người này không thể tái nhập viện, giữ lại sẽ làm sai tỷ lệ. Các quy tắc còn lại không đổi số dòng. Mẫu cuối: 99.340 lượt của 69.987 bệnh nhân. Kiểm tra chất lượng theo 4 chiều: đầy đủ, hợp lệ, nhất quán, duy nhất. Các quy tắc pandera là bắt buộc: không đạt thì quy trình dừng, dữ liệu lỗi không tới được bước phân tích.

## Slide 7. Kho dữ liệu hình sao trong DuckDB

(5:15–6:00) Dữ liệu sạch được nạp vào kho DuckDB dạng hình sao. Grain của bảng sự kiện là một lượt nhập viện. Năm bảng chiều mô tả bệnh nhân, nhập viện, xuất viện, chẩn đoán và chuyên khoa. Quan hệ nhiều–nhiều, như ba chẩn đoán hay nhiều thuốc trong một lượt, đi qua bảng cầu nối để không nhân bản dòng sự kiện. Khóa chính, khóa ngoại do DuckDB kiểm soát; dashboard mở kho ở chế độ chỉ đọc.

## Slide 8. Roll-up và drill-down theo hướng xuất viện

(6:00–7:00) Kho dữ liệu trả lời câu hỏi vận hành của quản lý chất lượng. Roll-up theo 5 nhóm hướng xuất viện: nhóm chuyển bệnh viện khác hoặc phục hồi chức năng có tỷ lệ cao nhất, 20,9%. Drill-down vào nhóm này: chuyển sang cơ sở phục hồi chức năng 27,7% với gần 2.000 lượt, và chuyển bệnh viện ngắn hạn khác 16,1% với hơn 2.100 lượt. Đây là nơi rà soát quy trình bàn giao có tác động lớn nhất. Các nhóm rất nhỏ có khoảng tin cậy rộng, không nên kết luận. Kiểm tra tổng: các mục chi tiết cộng lại đúng 5.887. Đây là tỷ lệ mô tả, chưa hiệu chỉnh.

## Slide 9. Tỷ lệ tăng theo số lần nhập viện năm trước

(7:00–8:00) Đây là bảng kết quả chính. Tỷ lệ tái nhập viện sớm tăng đều: 8,59% ở nhóm 0 lần, 13,25%, 17,93% và 26,40% ở nhóm từ 3 lần trở lên. OR thô và OR hiệu chỉnh tuổi gần như bằng nhau. Nhóm ≥3 lần có odds tái nhập viện sớm gấp 3,83 lần nhóm 0 lần, khoảng tin cậy 3,56 đến 4,12. Khoảng tin cậy tính bằng sai số chuẩn cluster-robust theo bệnh nhân vì một người có nhiều lượt.

## Slide 10. Nguy cơ cao nhất không phải là nhiều ca nhất

(8:00–9:00) Hai góc nhìn. Bên trái là nguy cơ: tỷ lệ tăng theo bậc thang, nhóm từ 3 lần trở lên cứ khoảng 4 người thì 1 người quay lại viện trong 30 ngày. Bên phải là gánh nặng: số ca tuyệt đối lại nhiều nhất ở nhóm 0 lần, chiếm một nửa, đơn giản vì nhóm này đông nhất. Quyết định: ưu tiên theo dõi nhóm có nhiều lần nhập viện, nhưng không thể chỉ dựa vào cờ này. Nhắm vào nhóm có ít nhất 1 lần nhập viện, tức một phần ba số lượt, sẽ bao phủ khoảng một nửa số ca.

## Slide 11. Quan hệ liều–đáp ứng, không do tuổi

(9:00–10:00) Forest plot trên trục logarit. So với nhóm 0 lần, OR hiệu chỉnh tuổi là 1,61, 2,30 và 3,83: một quan hệ liều–đáp ứng rõ ràng. Mọi khoảng tin cậy nằm trên 1 và không chồng lấn giữa các nhóm liền kề. Điểm tròn xám (thô) và vuông xanh (hiệu chỉnh) gần như trùng nhau, nghĩa là tuổi không giải thích được mối liên quan. Lưu ý: OR so sánh odds, không phải nguy cơ; tỷ số tỷ lệ thô giữa nhóm ≥3 và nhóm 0 là khoảng 3,1.

## Slide 12. Số lần nhập viện năm trước là một cờ sàng lọc đơn giản, có sẵn ngay lúc xuất viện

(10:00–10:45) Thông điệp chính: số lần nhập viện năm trước là một cờ sàng lọc đơn giản, có sẵn lúc xuất viện, phân tầng nguy cơ rõ ràng. Nhưng không thể là tiêu chí duy nhất, vì nhóm 0 lần vẫn chiếm một nửa số ca tái nhập viện sớm.

## Slide 13. Dashboard: mỗi tab cho một người dùng

(10:45–12:00) Phần trình diễn dashboard. Mỗi tab mở đầu bằng khung người dùng, câu hỏi, quyết định. Tab Main result cho trưởng nhóm đái tháo đường và nhóm xuất viện: chỉ số tổng quan, tỷ lệ có khoảng tin cậy, forest plot và bảng kết quả. Tab Explore by group cho quản lý chất lượng: lọc theo tuổi, loại và nguồn nhập viện, hướng xuất viện, chẩn đoán, chuyên khoa; roll-up rồi drill-down, có kiểm tra tổng và ẩn nhóm quá nhỏ. Tab Data quality: các bước làm sạch, tỷ lệ thiếu, bảng kiểm tra chất lượng. (Nếu có thời gian, mở dashboard và demo drill-down vào nhóm Other hospital / rehab.)

## Slide 14. Hạn chế cần nói rõ

(12:00–13:00) Sáu hạn chế. Đây là nghiên cứu quan sát nên chỉ nói được mối liên quan. Mô hình chỉ hiệu chỉnh tuổi, theo đúng phạm vi câu hỏi, nên các yếu tố như chẩn đoán hay bệnh kèm vẫn có thể gây nhiễu. OR lớn hơn tỷ số nguy cơ khi kết cục không hiếm. Kết cục chỉ gồm tái nhập viện được ghi trong hệ thống. Dữ liệu không có mã bệnh viện và đã cũ.

## Slide 15. conclusion

(13:00–14:00) Tóm lại ba ý. Một, quy trình quản lý dữ liệu tái lập được, từ dữ liệu thô tới kho hình sao, và dữ liệu đủ tin cậy cho câu hỏi. Hai, tỷ lệ tái nhập viện sớm tăng từ 8,59% lên 26,40%, OR hiệu chỉnh tuổi tới 3,83, không do tuổi. Ba, khuyến nghị dùng số lần nhập viện năm trước làm cờ ưu tiên theo dõi, kèm tiêu chí khác, và rà soát bàn giao ở các ca chuyển phục hồi chức năng. Cảm ơn, nhóm xin nhận câu hỏi. (Còn khoảng 1 phút dự phòng cho hỏi đáp.)
