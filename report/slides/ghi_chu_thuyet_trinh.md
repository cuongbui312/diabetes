# Ghi chú thuyết trình: Tái nhập viện 30 ngày ở bệnh nhân đái tháo đường

## Slide 1. Số lần nhập viện năm trước và tái nhập viện 30 ngày ở bệnh nhân đái tháo đường

(0:00–0:30) Chào thầy/cô và các bạn. Nhóm trình bày đề tài: số lần nhập viện trong năm trước có liên quan thế nào với việc tái nhập viện trong 30 ngày ở bệnh nhân đái tháo đường. Bài gồm 7 phần: bối cảnh, dữ liệu, tổng quan hệ thống, quy trình quản lý dữ liệu, khai thác OLAP, kết quả, và ứng dụng.

## Slide 2. Đái tháo đường: phổ biến và hay phải nằm viện

(0:30–1:15) Trước khi vào vấn đề, vài nét về bệnh. Đái tháo đường là tình trạng đường huyết cao kéo dài do thiếu insulin hoặc kháng insulin; típ 2 chiếm trên 90%. Theo IDF năm 2024, khoảng 589 triệu người lớn mắc bệnh, tức 1 trong 9 người, dự báo 853 triệu năm 2050, và 252 triệu người chưa biết mình mắc bệnh. Bệnh được theo dõi bằng xét nghiệm HbA1c, phản ánh đường huyết 2–3 tháng; trong dữ liệu của nhóm, đa số lượt nhập viện không đo HbA1c. Điều quan trọng với đề tài: người bệnh đái tháo đường tái nhập viện trong 30 ngày nhiều hơn, khoảng 14 đến 23%, so với 8,5 đến 13,5% ở mọi người bệnh nằm viện.

## Slide 3. Vấn đề và người dùng

(1:15–2:15) Tái nhập viện trong 30 ngày là chỉ số chất lượng quan trọng: tốn kém, và thường cho thấy chuyển tiếp sau xuất viện chưa tốt. Người bệnh đái tháo đường có nguy cơ cao. Bệnh viện không thể theo dõi sát tất cả, nên cần một tiêu chí đơn giản, có sẵn lúc xuất viện. Ba nhóm người dùng: quản lý chất lượng, nhóm xuất viện và trưởng nhóm chăm sóc đái tháo đường. Mỗi sản phẩm của nhóm (hình, bảng, dashboard) đều trả lời câu hỏi của một trong ba người dùng này và hỗ trợ một quyết định cụ thể.

## Slide 4. Câu hỏi nghiên cứu

(2:15–3:00) Câu hỏi: số lần nhập viện nội trú trong 12 tháng trước có liên quan với tái nhập viện trong 30 ngày không, sau khi hiệu chỉnh tuổi. Đơn vị phân tích là lượt nhập viện. Phơi nhiễm chia 4 nhóm, nhóm 0 lần là tham chiếu. Kết cục là tái nhập viện dưới 30 ngày. Mô hình là hồi quy logistic, và vì một bệnh nhân có nhiều lượt nên khoảng tin cậy dùng sai số chuẩn cluster-robust theo bệnh nhân. Biến này được chọn vì có sẵn trong hồ sơ, không cần xét nghiệm thêm.

## Slide 5. Dữ liệu: sẵn có, chất lượng và độ bao phủ

(3:00–3:30) Dữ liệu công khai trên UCI, trích từ kho hồ sơ bệnh án Health Facts: 101.766 lượt của 71.518 bệnh nhân tại 130 bệnh viện. Ba biến của câu hỏi chính đầy đủ 100%. Phần dưới tóm tắt ba loại thiếu; hai slide sau xem kỹ dữ liệu thô. Dữ liệu không có mã bệnh viện, nên không so sánh giữa bệnh viện và không có bản đồ.

## Slide 6. Dữ liệu thô: tính duy nhất và phân bố kết cục

(3:30–4:00) Dữ liệu thô có 50 cột, không có encounter_id trùng và không có dòng trùng hoàn toàn. Biến kết cục gốc readmitted có ba giá trị: dưới 30 ngày 11,16%, sau 30 ngày 34,93% và không tái nhập viện 53,91%. Kết cục của nhóm là readmit_30, bằng 1 chỉ khi tái nhập viện dưới 30 ngày; tái nhập viện sau 30 ngày tính là 0.

## Slide 7. Dữ liệu thô: giá trị thiếu và bệnh nhân lặp lại

(4:00–4:45) Hai biểu đồ đánh giá dữ liệu thô. Bên trái: ba loại thiếu khác nhau. Thiếu thật như cân nặng 96,9%, chuyên khoa 49,1%; mã hành chính không rõ như loại nhập viện 10,2%; và xét nghiệm không làm như HbA1c 83,3%. Loại thứ ba không phải dữ liệu thiếu mà là thông tin, nên được giữ thành nhóm riêng. Bên phải: 16.773 bệnh nhân có từ 2 lượt trở lên, các lượt này chiếm 46,2% tổng số lượt, nên dữ liệu tương quan; vì vậy khoảng tin cậy dùng sai số chuẩn cluster-robust theo bệnh nhân.

## Slide 8. Kiến trúc tổng thể: từ CSV thô đến phân tích tương tác

(4:45–5:30) Trước khi đi vào chi tiết từng bước xử lý dữ liệu, đây là kiến trúc tổng thể của hệ thống. Nền tảng gồm 4 tầng đóng gói bằng Docker Compose. Tệp CSV từ UCI đi qua dịch vụ FastAPI Swagger để kiểm tra lược đồ và lưu bất biến theo phiên bản trên MinIO theo ba vùng raw, cleaned, curated. Lệnh kích hoạt hoặc webhook từ MinIO gọi bộ máy ETL Python kèm cổng kiểm định Pandera, nạp lược đồ hình sao vào PostgreSQL cùng nhật ký truy vết, đồng thời đồng bộ DuckDB cho truy vấn OLAP. Ở tầng cuối, statsmodels tính bảng kết quả chính và Streamlit phục vụ 4 tab chỉ đọc.

## Slide 9. Bốn dịch vụ Docker và luồng ETL hướng sự kiện

(5:30–6:15) Hệ thống vận hành gồm bốn dịch vụ Docker Compose: FastAPI Swagger ở cổng 8000, hồ dữ liệu MinIO ở cổng 9000 và 9001, PostgreSQL 16 ở cổng 5432 và dashboard Streamlit ở cổng 8501. Mỗi lần tải nguồn lên đều sinh mã phiên bản và manifest trên MinIO; kích hoạt ETL sẽ chạy khảo sát, tích hợp, làm sạch và kiểm định Pandera, nạp đồng thời PostgreSQL lẫn DuckDB và ghi đầy đủ nhật ký vào bảng etl_run. Toàn bộ khởi chạy bằng một lệnh docker compose, hoặc chạy cục bộ bằng python run_all.py.

## Slide 10. Sáu bước, mỗi bước một script, chạy lại được

(4:45–5:30) Quy trình theo đúng các bước chuẩn: thu thập, tích hợp, làm sạch, đảm bảo chất lượng, lưu trữ, chuẩn bị dữ liệu phân tích. Mỗi bước là một script riêng, chạy lại được và dừng nếu lỗi. Tích hợp: giải mã mã hành chính bằng IDS_mapping (khớp 100%), nhóm mã ICD-9 theo đúng khoảng của bài báo Strack, gán 23 cột thuốc vào nhóm thuốc. Dữ liệu chia vùng raw, cleaned, curated và kho DuckDB. Toàn bộ chạy lại bằng một lệnh hoặc qua Docker.

## Slide 11. Tích hợp: nối dữ liệu với ba nguồn tham chiếu

(5:30–6:15) Tích hợp nối dữ liệu thô với ba nguồn tham chiếu. IDS_mapping giải mã các mã hành chính; cả ba phép nối khớp 100%. Mã ICD-9 được nhóm theo đúng khoảng mã của Strack 2014; 82,1% chẩn đoán chính rơi vào một nhóm cụ thể. 23 cột thuốc được gán vào nhóm thuốc. Cần phân biệt: mã khớp chưa có nghĩa là biết giá trị thật; một phần mã hành chính có mô tả NULL hoặc Not Mapped, nên được gom vào nhóm Other / unknown.

## Slide 12. Làm sạch và đảm bảo chất lượng

(6:15–7:00) Hai quy tắc loại dòng: 3 lượt giới tính không rõ, và 2.423 lượt tử vong hoặc chuyển chăm sóc cuối đời, vì những người này không thể tái nhập viện, giữ lại sẽ làm sai tỷ lệ. Các quy tắc còn lại không đổi số dòng. Mẫu cuối: 99.340 lượt của 69.987 bệnh nhân. Kiểm tra chất lượng theo 4 chiều: đầy đủ, hợp lệ, nhất quán, duy nhất. Các quy tắc pandera là bắt buộc: không đạt thì quy trình dừng, dữ liệu lỗi không tới được bước phân tích.

## Slide 13. Đảm bảo chất lượng: bốn chiều, quy tắc bắt buộc

(7:00–7:45) Bước 4 đo chất lượng theo bốn chiều: duy nhất, hợp lệ, nhất quán và đầy đủ, trên dữ liệu trước và sau làm sạch. Sau làm sạch, các kiểm tra hợp lệ đều đạt 100%; tỷ lệ người bệnh có thể tái nhập viện tăng từ 97,62% lên 100% nhờ quy tắc R2. Giới tính và chủng tộc nhất quán giữa các lượt của một người ở mức 99,99% và 99,6%. Các quy tắc pandera là bắt buộc: không đạt thì quy trình dừng, nên dữ liệu lỗi không đi tới bước phân tích.

## Slide 14. Giá trị thiếu trước và sau làm sạch

(7:45–8:15) So sánh giá trị thiếu trước và sau làm sạch. Cột cân nặng bị bỏ. Các cột khác gần như không đổi vì nhóm không điền giá trị thiếu ở bước làm sạch; chuyên khoa và người chi trả giữ nhóm Missing riêng. Các biến của câu hỏi chính không thiếu giá trị nào.

## Slide 15. Kho dữ liệu hình sao trong DuckDB

(8:15–9:00) Dữ liệu sạch được nạp vào kho DuckDB dạng hình sao. Grain của bảng sự kiện là một lượt nhập viện. Năm bảng chiều mô tả bệnh nhân, nhập viện, xuất viện, chẩn đoán và chuyên khoa. Quan hệ nhiều–nhiều, như ba chẩn đoán hay nhiều thuốc trong một lượt, đi qua bảng cầu nối để không nhân bản dòng sự kiện. Khóa chính, khóa ngoại do DuckDB kiểm soát; dashboard mở kho ở chế độ chỉ đọc.

## Slide 16. Roll-up: tỷ lệ tái nhập viện theo hướng xuất viện

(9:00–9:45) Kho dữ liệu trả lời câu hỏi vận hành của quản lý chất lượng. Gom 99.340 lượt theo 5 nhóm hướng xuất viện: nhóm chuyển sang bệnh viện khác hoặc cơ sở phục hồi chức năng có tỷ lệ cao nhất, 20,9%, gần gấp đôi mức chung. Thấp nhất là về nhà, 9,3%, cũng là nhóm đông nhất. Đây là tỷ lệ mô tả, chưa hiệu chỉnh: chênh lệch có thể do người bệnh ở mỗi nhóm khác nhau.

## Slide 17. Drill-down: mở nhóm “Other hospital / rehab”

(9:45–10:30) Mở nhóm có tỷ lệ cao nhất thành các hướng xuất viện chi tiết. Hai hướng có nhiều lượt nhất là chuyển sang cơ sở phục hồi chức năng, 27,7% trên gần 2.000 lượt, và chuyển sang bệnh viện ngắn hạn khác, 16,1% trên hơn 2.100 lượt: đây là nơi rà soát quy trình bàn giao có tác động lớn nhất. Khoa tâm thần có tỷ lệ cao nhưng ít lượt; các nhóm rất nhỏ không dùng để kết luận. Các mục chi tiết cộng lại đúng 5.887 lượt, khớp với nhóm cha.

## Slide 18. Slice và dice: cắt kho theo một hoặc nhiều chiều

(10:30–11:15) Hai phép OLAP khác. Slice: cắt kho theo một giá trị, ở đây là chẩn đoán chính tuần hoàn. Tỷ lệ tái nhập viện sớm gần như như nhau giữa người được đo HbA1c và không được đo, và chỉ 17,6% được đo. Dice: lọc nhiều chiều cùng lúc, nhập viện cấp cứu theo nhóm tuổi và nguồn nhập viện. Không có ô trống; các ô đủ lớn dao động 10–13%, cao nhất ở nhóm 80 tuổi trở lên. Các ô cao hơn có cỡ mẫu nhỏ và KTC rộng.

## Slide 19. Pivot qua bảng cầu nối: nhóm thuốc

(11:15–11:45) Phép pivot đi qua bảng cầu nối thuốc, nên một lượt có thể thuộc nhiều nhóm thuốc và mỗi cặp chỉ đếm một lần. Insulin và meglitinide có tỷ lệ cao nhất, metformin thấp hơn. Chênh lệch này phản ánh mức độ nặng của người bệnh dùng từng thuốc, không phải tác dụng của thuốc.

## Slide 20. Phương pháp phân tích

(11:45–12:30) Phương pháp. Mẫu là toàn bộ 99.340 lượt sau làm sạch. Phơi nhiễm là số lần nhập viện năm trước chia 4 nhóm, nhóm 0 là tham chiếu. Hồi quy logistic bằng statsmodels: OR thô chỉ có phơi nhiễm, OR hiệu chỉnh thêm tuổi theo nhóm 10 năm. Vì 46,2% số lượt thuộc bệnh nhân có nhiều lượt, khoảng tin cậy dùng sai số chuẩn cluster-robust theo bệnh nhân. Cỡ mẫu đủ lớn: nhóm nhỏ nhất vẫn có gần 1.800 biến cố.

## Slide 21. Tỷ lệ tăng theo số lần nhập viện năm trước

(12:30–13:30) Đây là bảng kết quả chính. Tỷ lệ tái nhập viện sớm tăng đều: 8,59% ở nhóm 0 lần, 13,25%, 17,93% và 26,40% ở nhóm từ 3 lần trở lên. OR thô và OR hiệu chỉnh tuổi gần như bằng nhau. Nhóm ≥3 lần có odds tái nhập viện sớm gấp 3,83 lần nhóm 0 lần, khoảng tin cậy 3,56 đến 4,12. Khoảng tin cậy tính bằng sai số chuẩn cluster-robust theo bệnh nhân vì một người có nhiều lượt.

## Slide 22. Nguy cơ cao nhất không phải là nhiều ca nhất

(13:30–14:15) Hai góc nhìn. Bên trái là nguy cơ: tỷ lệ tăng theo bậc thang, nhóm từ 3 lần trở lên cứ khoảng 4 người thì 1 người quay lại viện trong 30 ngày. Bên phải là gánh nặng: số ca tuyệt đối lại nhiều nhất ở nhóm 0 lần, chiếm một nửa, đơn giản vì nhóm này đông nhất. Quyết định: ưu tiên theo dõi nhóm có nhiều lần nhập viện, nhưng không thể chỉ dựa vào cờ này. Nhắm vào nhóm có ít nhất 1 lần nhập viện, tức một phần ba số lượt, sẽ bao phủ khoảng một nửa số ca.

## Slide 23. Quan hệ liều–đáp ứng, không do tuổi

(14:15–15:00) Forest plot trên trục logarit. So với nhóm 0 lần, OR hiệu chỉnh tuổi là 1,61, 2,30 và 3,83: một quan hệ liều–đáp ứng rõ ràng. Mọi khoảng tin cậy nằm trên 1 và không chồng lấn giữa các nhóm liền kề. Điểm tròn xám (thô) và vuông xanh (hiệu chỉnh) gần như trùng nhau, nghĩa là tuổi không giải thích được mối liên quan. Lưu ý: OR so sánh odds, không phải nguy cơ; tỷ số tỷ lệ thô giữa nhóm ≥3 và nhóm 0 là khoảng 3,1.

## Slide 24. Số lần nhập viện năm trước là một cờ sàng lọc đơn giản, có sẵn ngay lúc xuất viện

(15:00–15:30) Thông điệp chính: số lần nhập viện năm trước là một cờ sàng lọc đơn giản, có sẵn lúc xuất viện, phân tầng nguy cơ rõ ràng. Nhưng không thể là tiêu chí duy nhất, vì nhóm 0 lần vẫn chiếm một nửa số ca tái nhập viện sớm.

## Slide 25. Dashboard: mỗi tab cho một người dùng

(15:30–16:45) Phần trình diễn dashboard. Mỗi tab mở đầu bằng khung người dùng, câu hỏi, quyết định. Tab Main result cho trưởng nhóm đái tháo đường và nhóm xuất viện: chỉ số tổng quan, tỷ lệ có khoảng tin cậy, forest plot và bảng kết quả. Tab Explore by group cho quản lý chất lượng: lọc theo tuổi, loại và nguồn nhập viện, hướng xuất viện, chẩn đoán, chuyên khoa; roll-up rồi drill-down, có kiểm tra tổng và ẩn nhóm quá nhỏ. Tab Data quality: đánh giá dữ liệu thô, các bước làm sạch, tỷ lệ thiếu, bảng kiểm tra chất lượng. (Nếu có thời gian, mở dashboard và demo drill-down vào nhóm Other hospital / rehab.)

## Slide 26. Hàm ý cho từng người dùng

(16:45–17:30) Diễn giải và hàm ý. Số lần nhập viện năm trước có thể đại diện cho mức độ nặng của bệnh, bệnh kèm, khả năng tự quản lý và hỗ trợ tại nhà. Với nhóm xuất viện: người có từ 2 lần trở lên, tỷ lệ 18 đến 26%, nên được ưu tiên theo dõi. Với quản lý chất lượng: cờ từ 1 lần trở lên nhắm vào một phần ba số lượt nhưng bao phủ gần một nửa số ca, và cần rà soát bàn giao ở các ca chuyển phục hồi chức năng. Với trưởng nhóm đái tháo đường: bằng chứng đủ để đưa vào tiêu chí sàng lọc, nhưng hiệu quả can thiệp cần nghiên cứu riêng.

## Slide 27. Hạn chế cần nói rõ

(17:30–18:30) Sáu hạn chế. Đây là nghiên cứu quan sát nên chỉ nói được mối liên quan. Mô hình chỉ hiệu chỉnh tuổi, theo đúng phạm vi câu hỏi, nên các yếu tố như chẩn đoán hay bệnh kèm vẫn có thể gây nhiễu. OR lớn hơn tỷ số nguy cơ khi kết cục không hiếm. Kết cục chỉ gồm tái nhập viện được ghi trong hệ thống. Dữ liệu không có mã bệnh viện và đã cũ.

## Slide 28. conclusion

(18:30–19:30) Tóm lại ba ý. Một, quy trình quản lý dữ liệu tái lập được, từ dữ liệu thô tới kho hình sao, và dữ liệu đủ tin cậy cho câu hỏi. Hai, tỷ lệ tái nhập viện sớm tăng từ 8,59% lên 26,40%, OR hiệu chỉnh tuổi tới 3,83, không do tuổi. Ba, khuyến nghị dùng số lần nhập viện năm trước làm cờ ưu tiên theo dõi, kèm tiêu chí khác, và rà soát bàn giao ở các ca chuyển phục hồi chức năng. Cảm ơn, nhóm xin nhận câu hỏi. (Còn khoảng 1 phút dự phòng cho hỏi đáp.)
