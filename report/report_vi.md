# Số lần nhập viện trong năm trước và tái nhập viện trong 30 ngày ở bệnh nhân đái tháo đường

**Dữ liệu:** Diabetes 130-US Hospitals for Years 1999–2008 (UCI #296, doi:10.24432/C5230J), 101.766 lượt nhập viện của bệnh nhân đái tháo đường tại 130 bệnh viện Hoa Kỳ.
**Tài liệu đối chiếu:** Strack và cộng sự (2014), *Impact of HbA1c Measurement on Hospital Readmission Rates*, BioMed Research International.

## 1. Tóm tắt

**Câu hỏi.** Ở bệnh nhân đái tháo đường nhập viện, số lần nhập viện nội trú trong 12 tháng trước có liên quan đến việc tái nhập viện trong vòng 30 ngày sau xuất viện hay không, sau khi hiệu chỉnh theo tuổi?

**Dữ liệu và quy trình.** Từ 101.766 lượt nhập viện thô, nhóm xây dựng một quy trình quản lý dữ liệu tái lập được gồm: thu thập (kiểm tra checksum), tích hợp (giải mã mã hành chính, nhóm mã ICD-9, nhóm thuốc), làm sạch (6 quy tắc có ghi log), đảm bảo chất lượng (4 chiều chất lượng và các quy tắc pandera bắt buộc) và lưu trữ trong kho dữ liệu DuckDB dạng lược đồ hình sao. Mẫu phân tích còn **99.340 lượt nhập viện của 69.987 bệnh nhân**.

**Kết quả chính.** Tỷ lệ tái nhập viện sớm (trong 30 ngày) chung là **11,39%**. Tỷ lệ này tăng dần theo số lần nhập viện năm trước: **8,59%** (0 lần), **13,25%** (1 lần), **17,93%** (2 lần) và **26,40%** (≥3 lần). Sau khi hiệu chỉnh theo tuổi, nhóm ≥3 lần có odds tái nhập viện sớm gấp **3,83 lần** nhóm 0 lần (KTC 95%: 3,56–4,12). OR thô và OR hiệu chỉnh gần như trùng nhau, nghĩa là tuổi không giải thích được mối liên quan này.

**Ý nghĩa cho người dùng.** Số lần nhập viện năm trước là thông tin sẵn có lúc xuất viện, dễ lấy và phân tầng nguy cơ rõ ràng. Thông tin này có thể dùng làm một cờ sàng lọc để ưu tiên theo dõi sau xuất viện. Tuy nhiên, khoảng một nửa số ca tái nhập viện sớm (50,3%) vẫn đến từ nhóm không có lần nhập viện nào trước đó, nên cờ này không thể là tiêu chí duy nhất. Đây là **mối liên quan quan sát được, không phải quan hệ nhân quả**.

## 2. Vấn đề, người dùng và nhu cầu

### 2.1. Vấn đề thực tế

Tái nhập viện trong 30 ngày là một chỉ số chất lượng quan trọng: nó gây tốn kém cho bệnh viện và người bệnh, và thường phản ánh khâu chuyển tiếp chăm sóc sau xuất viện chưa tốt. Người bệnh đái tháo đường có nguy cơ tái nhập viện cao vì bệnh mạn tính, nhiều bệnh kèm và phác đồ thuốc phức tạp. Nguồn lực theo dõi sau xuất viện (gọi điện, điều dưỡng chuyển tiếp, hẹn tái khám sớm) có hạn, nên bệnh viện cần một tiêu chí **đơn giản, có sẵn lúc xuất viện** để chọn người cần ưu tiên.

Số lần nhập viện nội trú trong 12 tháng trước (`number_inpatient`) đáp ứng yêu cầu đó: có sẵn trong hồ sơ, không cần xét nghiệm thêm và dễ giải thích cho nhân viên lâm sàng.

### 2.2. Câu hỏi nghiên cứu

> Ở bệnh nhân đái tháo đường nhập viện, số lần nhập viện nội trú trong 12 tháng trước có liên quan đến tái nhập viện trong vòng 30 ngày sau xuất viện không, sau khi hiệu chỉnh theo tuổi?

| Thành phần | Định nghĩa |
|---|---|
| Đơn vị phân tích | Một lượt nhập viện (encounter) |
| Phơi nhiễm | `number_inpatient` chia 4 nhóm: 0 (nhóm tham chiếu), 1, 2, ≥3 |
| Kết cục | `readmit_30` = 1 nếu `readmitted` = "<30", ngược lại = 0 |
| Biến hiệu chỉnh | Tuổi theo nhóm 10 năm (`age`) |
| Mô hình | Hồi quy logistic (statsmodels); KTC 95% dùng sai số chuẩn cluster-robust theo bệnh nhân (`patient_nbr`) |

### 2.3. Người dùng và nhu cầu

| Người dùng | Nhu cầu | Quyết định được hỗ trợ | Sản phẩm dành cho họ |
|---|---|---|---|
| **Quản lý chất lượng bệnh viện** | Biết tỷ lệ tái nhập viện sớm tập trung ở nhóm nào, khoa nào, hướng xuất viện nào | Chọn đơn vị / quy trình xuất viện cần rà soát trước | Bảng 4, Hình 6–8, tab *Explore by group* trên dashboard |
| **Nhóm xuất viện / bác sĩ lâm sàng** | Một tiêu chí đơn giản để nhận diện người bệnh nguy cơ cao lúc xuất viện | Ai được gọi điện / hẹn tái khám sớm | Bảng 4, Hình 8, tab *Main result* |
| **Trưởng nhóm chăm sóc đái tháo đường** | Mức độ mạnh của mối liên quan và độ tin cậy của nó | Có đưa số lần nhập viện năm trước vào tiêu chí sàng lọc hay không | Hình 9 (forest plot), tab *Main result* |

### 2.4. Dữ liệu: nguồn, mức độ sẵn có, chất lượng và độ bao phủ

- **Nguồn:** dữ liệu trích từ kho hồ sơ bệnh án điện tử Health Facts (Cerner), công khai trên UCI Machine Learning Repository. Gồm hai tệp: `diabetic_data.csv` (101.766 dòng × 50 cột) và `IDS_mapping.csv` (bảng giải mã mã nhập viện, nguồn nhập viện, hướng xuất viện).
- **Sẵn có:** cả biến phơi nhiễm (`number_inpatient`), kết cục (`readmitted`) và tuổi đều có ở mọi dòng, không thiếu giá trị nào.
- **Chất lượng:** một số biến thiếu nhiều (cân nặng 96,9%, chuyên khoa 49,1%, người chi trả 39,6%). Các biến dùng trong câu hỏi chính thì đầy đủ (mục 4).
- **Độ bao phủ:** 130 bệnh viện Hoa Kỳ, 1999–2008, chỉ gồm lượt nhập viện của người bệnh đái tháo đường, nằm viện 1–14 ngày và có làm xét nghiệm. Dữ liệu **không có mã bệnh viện hay vị trí địa lý**, nên không so sánh được giữa các bệnh viện và không vẽ được bản đồ. Dữ liệu đã cũ (trước 2009), nên khi áp dụng vào thực tế hiện nay cần thận trọng.
- **Dữ liệu tương quan:** một bệnh nhân có thể có nhiều lượt nhập viện (Hình 2), nên các quan sát không độc lập. Điều này được xử lý bằng sai số chuẩn cluster-robust (mục 6).

## 3. Quy trình quản lý dữ liệu

Quy trình đi theo các bước chuẩn: **thu thập → tích hợp → làm sạch → đảm bảo chất lượng → lưu trữ → chuẩn bị dữ liệu phân tích**. Mỗi bước là một script Python riêng trong `pipeline/`. Các script chạy lại được nhiều lần (mỗi lần chạy ghi đè kết quả cũ) và dừng với mã lỗi nếu có sai sót. Toàn bộ chạy bằng một lệnh `python run_all.py`, hoặc qua Docker: `docker compose run --rm pipeline`.

| Bước | Script | Đầu vào → đầu ra | Việc chính |
|---|---|---|---|
| 0. Thu thập | `00_download.py` | UCI → `data/raw/` | Tải dữ liệu, kiểm tra SHA-256 để đảm bảo đúng tệp gốc |
| 1. Khảo sát | `01_profile.py` | raw → `docs/quality/profile_*` | Đếm giá trị thiếu, giá trị duy nhất, giá trị phổ biến của từng cột |
| 2. Tích hợp | `02_integrate.py` | raw → `data/cleaned/encounters_decoded.parquet` | "?" → thiếu; định kiểu dữ liệu; nối bảng `IDS_mapping`; nhóm ICD-9; nhóm thuốc |
| 3. Làm sạch | `03_clean.py` | decoded → `encounters_clean.parquet` | 6 quy tắc R1–R6, ghi log từng bước |
| 4. Chất lượng | `04_quality.py` | trước/sau làm sạch → `docs/quality/` | Đo 4 chiều chất lượng; quy tắc pandera bắt buộc phải đạt |
| 5. Lưu trữ | `05_load_star.py` | clean → `data/warehouse.duckdb` | Lược đồ hình sao, khóa chính/khóa ngoại, truy vấn OLAP mẫu |
| 6. Chuẩn bị | `06_features.py` | clean → `data/curated/encounters.parquet` | Biến phân tích, nhóm tham chiếu, từ điển dữ liệu |

Dữ liệu được tổ chức theo các **vùng (zone) của data lake**: `raw/` (tệp gốc, không bao giờ sửa), `cleaned/` (đã định kiểu, giải mã, làm sạch), `curated/` (sẵn sàng cho phân tích) và kho `warehouse.duckdb` (phục vụ OLAP và dashboard).

### 3.1. Thu thập và khảo sát dữ liệu thô

**Bảng 1. Tóm tắt dữ liệu thô**

| Mục | Giá trị | Ghi chú |
|---|---:|---|
| Số lượt nhập viện (dòng) | 101.766 | |
| Số bệnh nhân (`patient_nbr`) | 71.518 | |
| Số cột | 50 | |
| `encounter_id` trùng | 0 | |
| Dòng trùng hoàn toàn | 0 | |
| `readmitted` = "<30" (tái nhập viện ≤30 ngày) | 11.357 | 11,16% |
| `readmitted` = ">30" (tái nhập viện sau 30 ngày) | 35.545 | 34,93% |
| `readmitted` = "NO" (không tái nhập viện) | 54.864 | 53,91% |

Khảo sát cho thấy dữ liệu có **ba loại "thiếu" khác nhau** cần xử lý khác nhau (Hình 1):

1. **Giá trị thiếu thật** (ghi "?"): cân nặng (96,9%), chuyên khoa nhập viện (49,1%), người chi trả (39,6%), chủng tộc (2,2%), chẩn đoán phụ (≤1,4%).
2. **Mã hành chính "không rõ"**: mã có trong bảng giải mã nhưng mô tả là NULL / Not Mapped / Not Available. Gặp ở loại nhập viện (10,2%), nguồn nhập viện (6,9%), hướng xuất viện (4,6%) và giới tính (3 lượt).
3. **Xét nghiệm không làm** (giá trị "None"): HbA1c (83,3%) và đường huyết tối đa (94,7%). Đây **không phải dữ liệu thiếu** mà là thông tin "không đo", nên được giữ thành một nhóm riêng.

![Hình 1](../viz/figures/fig01_missing_raw.png)

*Hình 1. Giá trị thiếu, mã "không rõ" và xét nghiệm không làm trong dữ liệu thô (mẫu số: 101.766 lượt). Người dùng: nhóm dữ liệu. Câu hỏi: biến nào thiếu nhiều nhất và thiếu theo kiểu nào? Quyết định: bỏ cột weight; thêm nhóm "Missing" cho payer_code và medical_specialty; giữ "Not measured" thành nhóm riêng.*

Một bệnh nhân có thể nhập viện nhiều lần: 16.773 bệnh nhân có từ 2 lượt trở lên và các lượt này chiếm **46,2%** tổng số lượt nhập viện (Hình 2). Các lượt của cùng một người thường giống nhau, nên nếu coi chúng là độc lập thì khoảng tin cậy sẽ hẹp hơn thực tế.

![Hình 2](../viz/figures/fig02_encounters_per_patient.png)

*Hình 2. Số lượt nhập viện mỗi bệnh nhân (mẫu số: 71.518 bệnh nhân). Người dùng: nhóm thống kê. Câu hỏi: dữ liệu có lặp lại theo bệnh nhân không? Quyết định: dùng sai số chuẩn cluster-robust theo `patient_nbr` cho KTC 95% của OR.*

### 3.2. Tích hợp dữ liệu

Dữ liệu thô được nối với ba nguồn tham chiếu:

- **`IDS_mapping.csv`**: giải mã `admission_type_id`, `admission_source_id`, `discharge_disposition_id` thành nhãn đọc được, rồi gom thành các nhóm lớn (ví dụ hướng xuất viện: Home / Home with health service / Care facility / Other hospital-rehab / Other-unknown). Cả ba phép nối khớp **100%** số dòng.
- **Nhóm bệnh ICD-9** (`pipeline/lookups/icd9_groups.csv`) theo các khoảng mã của Strack (2014): tuần hoàn 390–459, 785; hô hấp 460–519, 786; tiêu hóa 520–579, 787; đái tháo đường 250.xx; chấn thương 800–999; cơ xương khớp 710–739; tiết niệu-sinh dục 580–629, 788; ung thư 140–239; các mã còn lại (kể cả mã V/E) vào nhóm "Other". Tỷ lệ mã rơi vào một nhóm cụ thể là 82,1% (`diag_1`), 73,8% (`diag_2`) và 70,9% (`diag_3`).
- **Nhóm thuốc** (`pipeline/lookups/drug_classes.csv`): 23 cột thuốc được gán vào các nhóm (biguanide, sulfonylurea, insulin, ...), khớp 23/23 cột.

Một điểm cần phân biệt: **"mã khớp" khác với "biết giá trị thật"**. Mọi mã nhập viện đều khớp với bảng giải mã, nhưng chỉ 89,8% (loại nhập viện), 93,1% (nguồn) và 95,3% (hướng xuất viện) có mô tả thật sự (Bảng 3).

### 3.3. Làm sạch dữ liệu

Mỗi quy tắc làm sạch là một hàm riêng và ghi lại số dòng trước/sau vào `docs/quality/cleaning_log.csv`. Bước làm sạch **không điền giá trị thiếu**; việc xử lý thiếu được để lại cho bước phân tích.

**Bảng 2. Các bước làm sạch**

| Quy tắc | Hành động | Trước | Loại bỏ | Sau |
|---|---|---:|---:|---:|
| R1 | Loại lượt có giới tính "Unknown/Invalid" | 101.766 | 3 | 101.763 |
| R2 | Loại lượt xuất viện do tử vong hoặc chuyển chăm sóc cuối đời (mã 11, 13, 14, 19, 20, 21), vì những người này không thể tái nhập viện | 101.763 | 2.423 | 99.340 |
| R3 | Bỏ cột `weight` (thiếu 96,9%) | 99.340 | 0 | 99.340 |
| R4 | Bỏ các cột hằng số (`examide`, `citoglipton`, `class_unclassified`) | 99.340 | 0 | 99.340 |
| R5 | Đổi "None" thành "Not measured" (HbA1c, đường huyết) | 99.340 | 0 | 99.340 |
| R6 | Tạo kết cục `readmit_30` = 1 nếu `readmitted` = "<30" | 99.340 | 0 | 99.340 |

![Hình 3](../viz/figures/fig03_sample_flow.png)

*Hình 3. Lưu đồ chọn mẫu. Trong 2.423 lượt bị loại theo R2: 1.642 tử vong (mã 11), 399 chăm sóc cuối đời tại nhà (13), 372 chăm sóc cuối đời tại cơ sở y tế (14), 8 + 2 tử vong thuộc Medicaid (19, 20); mã 21 không có lượt nào. Người dùng: giảng viên, người đọc báo cáo. Câu hỏi: mẫu phân tích được tạo ra như thế nào? Quyết định: đánh giá tiêu chí loại trừ có hợp lý không.*

Sau làm sạch, mẫu còn **99.340 lượt của 69.987 bệnh nhân**, tỷ lệ tái nhập viện sớm là **11,39%** (11.314 lượt).

### 3.4. Đảm bảo chất lượng

Bước 4 đo chất lượng theo **bốn chiều** trên dữ liệu trước và sau làm sạch, đồng thời kiểm tra dữ liệu sạch bằng các quy tắc **pandera**. Nếu một quy tắc không đạt, quy trình dừng lại, nên dữ liệu lỗi không thể đi tới bước phân tích.

**Bảng 3. Kiểm tra chất lượng sau làm sạch (99.340 lượt)**

| Chiều | Kiểm tra | Kết quả |
|---|---|---|
| Tính duy nhất | `encounter_id` không trùng; không có dòng trùng hoàn toàn | Đạt (100%) |
| Tính hợp lệ | Giới tính ∈ {Female, Male}; tuổi đúng nhóm; thời gian nằm viện 1–14 ngày; HbA1c, đường huyết, cột thuốc thuộc tập giá trị cho phép | 100% |
| Tính hợp lệ | Người bệnh còn sống, không chuyển chăm sóc cuối đời (có thể tái nhập viện) | 97,62% → **100%** |
| Kết cục | `readmit_30` là 0/1 và khớp với `readmitted` = "<30" | 100% (11.314 lượt = 1) |
| Tính nhất quán | `diabetesMed` = No chỉ khi không dùng thuốc; `change` = Ch chỉ khi có đổi thuốc | 100% |
| Tính nhất quán | Cùng giới tính / chủng tộc ở mọi lượt của một bệnh nhân | 99,99% / 99,6% |
| Tính đầy đủ | Tất cả các ô (các cột phân tích) có giá trị | 96,70% → 98,31% |
| Thiếu còn lại | `medical_specialty` 48,94%; `payer_code` 39,66%; `race` 2,25% | Thêm nhóm "Missing" ở bảng curated |
| Thiếu còn lại | `diag_1` 0,02% (→ nhóm "Other"); `diag_2` 0,36%, `diag_3` 1,43% (để trống) | Không ảnh hưởng tới câu hỏi chính |
| Giải mã | Loại / nguồn nhập viện / hướng xuất viện: khớp mã 100%; biết giá trị thật 89,8% / 93,1% / 95,3% | Mã "không rõ" thành nhóm "Other / unknown" |

**Kết luận về chất lượng:** ba biến của câu hỏi chính (`number_inpatient`, `readmitted`, `age`) đầy đủ 100% và hợp lệ 100%. Các biến thiếu nhiều (chuyên khoa, người chi trả) không nằm trong mô hình chính. Dữ liệu đủ tốt để trả lời câu hỏi đặt ra.

### 3.5. Lưu trữ: kho dữ liệu lược đồ hình sao (DuckDB)

Nguồn Health Facts gốc vốn là một kho dữ liệu gồm 41 bảng. Nhóm chỉ nhận được bản xuất phẳng (mỗi dòng một lượt nhập viện) và **dựng lại một lược đồ hình sao nhỏ hơn** trong DuckDB. Đây chính là bước chuyển từ OLTP sang OLAP trong bài giảng.

- **Grain của bảng sự kiện `fact_encounter`: 1 dòng = 1 lượt nhập viện** (99.340 dòng). Bảng chứa các khóa ngoại, các độ đo (`readmit_30`, `number_inpatient`, thời gian nằm viện, số xét nghiệm, ...) và các thuộc tính của lượt nhập viện.
- **Các bảng chiều:** `dim_patient` (tuổi, giới, chủng tộc), `dim_admission` (loại và nguồn nhập viện), `dim_discharge` (hướng xuất viện), `dim_diagnosis` (mã ICD-9 → nhóm bệnh), `dim_specialty`, `dim_medication` (thuốc → nhóm thuốc).
- **Bảng cầu nối (bridge):** `bridge_encounter_diagnosis` (3 chẩn đoán mỗi lượt) và `bridge_encounter_medication` (các thuốc dùng trong mỗi lượt). Bảng cầu nối xử lý quan hệ nhiều–nhiều mà không nhân bản dòng của bảng sự kiện.
- Khóa chính và khóa ngoại do DuckDB kiểm soát. Dashboard mở kho ở chế độ **chỉ đọc**.

![Hình 5](../viz/figures/fig05_star_schema.png)

*Hình 5. Lược đồ hình sao rút gọn và grain của `fact_encounter`. Người dùng: giảng viên, nhóm dữ liệu. Câu hỏi: dữ liệu được tổ chức thế nào cho truy vấn OLAP? Quyết định: biết bảng nào tham gia mỗi truy vấn.*

### 3.6. Chuẩn bị dữ liệu phân tích và tái lập

Bước 6 tạo bảng `data/curated/encounters.parquet` (99.340 dòng) với các biến phân tích. Biến phân loại được lưu với **nhóm tham chiếu đứng đầu** để công thức hồi quy chọn đúng nhóm so sánh. Mọi cột được mô tả trong `docs/data_dictionary.md`.

Về tái lập: tệp gốc được kiểm tra bằng SHA-256, môi trường được cố định bằng Docker (`python:3.11-slim`, `requirements.txt`), và toàn bộ dữ liệu trung gian lẫn kho DuckDB được lưu trong git. Lệnh `docker compose run --rm pipeline && docker compose up -d dashboard` dựng lại mọi thứ từ `data/raw/`.

## 4. Khai thác OLAP: tỷ lệ tái nhập viện theo hướng xuất viện

Phần này cho thấy kho dữ liệu trả lời các câu hỏi vận hành của **quản lý chất lượng** như thế nào. Các tỷ lệ ở đây là **mô tả, chưa hiệu chỉnh**: chênh lệch giữa các nhóm có thể do đặc điểm người bệnh khác nhau.

### 4.1. Roll-up: theo nhóm hướng xuất viện

Gom 99.340 lượt theo 5 nhóm hướng xuất viện (Hình 6), nhóm **chuyển sang bệnh viện khác / cơ sở phục hồi chức năng** có tỷ lệ tái nhập viện sớm cao nhất: **20,9%** (1.231/5.887 lượt), gần gấp đôi tỷ lệ chung 11,4%. Tiếp theo là cơ sở chăm sóc (SNF/ICF/nursing) 14,7%, về nhà có dịch vụ y tế 12,7%, khác / không rõ 12,1%, và thấp nhất là về nhà 9,3% (nhóm đông nhất, 60.232 lượt).

![Hình 6](../viz/figures/fig06_olap_rollup.png)

*Hình 6. Roll-up: tỷ lệ tái nhập viện 30 ngày theo nhóm hướng xuất viện, có KTC 95% Wilson. Người dùng: quản lý chất lượng. Câu hỏi: nhóm hướng xuất viện nào có tỷ lệ cao nhất? Quyết định: chọn các ca chuyển viện / phục hồi chức năng để rà soát kế hoạch chuyển tiếp chăm sóc.*

### 4.2. Drill-down: mở nhóm "Other hospital / rehab"

Mở nhóm có tỷ lệ cao nhất thành các hướng xuất viện chi tiết (Hình 7). Tổng các mục chi tiết là 5.887 lượt, **khớp đúng với nhóm cha**.

- Hai hướng có **số lượt lớn nhất** là chuyển sang cơ sở phục hồi chức năng (mã 22: 1.992 lượt, **27,7%**) và chuyển sang bệnh viện ngắn hạn khác (mã 2: 2.128 lượt, 16,1%). Đây là nơi rà soát quy trình bàn giao sẽ có tác động lớn nhất.
- Chuyển sang bệnh viện / khoa tâm thần (mã 28) có tỷ lệ cao (36,7%) nhưng chỉ 139 lượt. Các nhóm rất nhỏ (mã 9, 10, 27: 5–21 lượt) có KTC rất rộng và không nên dùng để kết luận.
- Chuyển sang bệnh viện chăm sóc dài hạn (mã 23) có tỷ lệ thấp: 7,3% (412 lượt).

![Hình 7](../viz/figures/fig07_olap_drilldown.png)

*Hình 7. Drill-down: nhóm "Other hospital / rehab" theo hướng xuất viện chi tiết (mẫu số: 5.887 lượt). Người dùng: quản lý chất lượng, nhóm xuất viện. Câu hỏi: trong nhóm có tỷ lệ cao, hướng nào đóng góp nhiều nhất? Quyết định: chọn các ca chuyển phục hồi chức năng và chuyển bệnh viện ngắn hạn để rà soát quy trình bàn giao.*

Ghi chú kỹ thuật: truy vấn drill-down mẫu ban đầu (`pipeline/sql/olap_examples.sql`) lấy 8 hướng xuất viện lớn nhất trên **toàn bộ** dữ liệu, không lọc theo nhóm cha, nên chỉ chứa 3 trong 8 hướng của nhóm này. Hình 7 dùng truy vấn có lọc theo nhóm cha. Các phép slice, dice và pivot qua bảng cầu nối được trình bày ở Phụ lục A.

## 5. Phương pháp phân tích

- **Mẫu:** toàn bộ 99.340 lượt nhập viện sau làm sạch (69.987 bệnh nhân).
- **Phơi nhiễm:** số lần nhập viện nội trú trong 12 tháng trước, chia 4 nhóm 0 / 1 / 2 / ≥3. Nhóm 0 là nhóm tham chiếu.
- **Kết cục:** tái nhập viện trong 30 ngày (`readmit_30`).
- **Thống kê mô tả:** số ca tái nhập viện sớm / tổng số lượt và tỷ lệ (%) của từng nhóm; KTC 95% của tỷ lệ theo phương pháp Wilson (dùng trong hình).
- **Hồi quy logistic** (statsmodels): OR thô từ mô hình `readmit_30 ~ C(prior_adm)`, OR hiệu chỉnh từ mô hình `readmit_30 ~ C(prior_adm) + C(age)`, trong đó tuổi chia theo nhóm 10 năm.
- **Dữ liệu tương quan:** KTC 95% của OR dùng **sai số chuẩn cluster-robust theo bệnh nhân** (`patient_nbr`, 69.987 cụm), vì 46,2% số lượt thuộc về bệnh nhân có nhiều lượt nhập viện (Hình 2).
- **Cỡ mẫu:** với 99.340 lượt và 11.314 biến cố, nhóm nhỏ nhất (≥3 lần) vẫn có 6.814 lượt và 1.799 biến cố. Cỡ mẫu này đủ để ước lượng OR với KTC hẹp (độ rộng < 0,6 đơn vị OR).
- **Báo cáo:** hiệu ứng (OR) kèm KTC 95%, không chỉ p-value. OR so sánh **odds**, không phải nguy cơ (risk).

## 6. Kết quả

### 6.1. Bảng kết quả chính

**Bảng 4. Số lần nhập viện trong năm trước và tái nhập viện trong 30 ngày**

| Số lần nhập viện năm trước | Tái nhập viện sớm / tổng số lượt | Tỷ lệ (%) | OR thô (KTC 95%) | OR hiệu chỉnh theo tuổi (KTC 95%) |
|---|---:|---:|---:|---:|
| 0 | 5.690 / 66.242 | 8,59 | 1,00 (tham chiếu) | 1,00 (tham chiếu) |
| 1 | 2.516 / 18.984 | 13,25 | 1,63 (1,55–1,71) | 1,61 (1,53–1,69) |
| 2 | 1.309 / 7.300 | 17,93 | 2,33 (2,18–2,48) | 2,30 (2,16–2,46) |
| ≥3 | 1.799 / 6.814 | 26,40 | 3,82 (3,55–4,11) | 3,83 (3,56–4,12) |
| Tổng | 11.314 / 99.340 | 11,39 | | |

*Đơn vị phân tích: lượt nhập viện (n = 99.340; 69.987 bệnh nhân). Hồi quy logistic (statsmodels); OR hiệu chỉnh theo tuổi (nhóm 10 năm). KTC 95% từ sai số chuẩn cluster-robust theo bệnh nhân. Nguồn: `results/main_table.csv` (`analysis/main_table.py`). Người dùng: quản lý chất lượng, nhóm xuất viện, trưởng nhóm chăm sóc đái tháo đường. Câu hỏi: tỷ lệ tái nhập viện sớm khác nhau thế nào theo số lần nhập viện năm trước, sau khi hiệu chỉnh tuổi? Quyết định: dùng số lần nhập viện năm trước làm cờ sàng lọc khi lập kế hoạch xuất viện.*

### 6.2. Nguy cơ và gánh nặng: hai góc nhìn khác nhau

![Hình 8](../viz/figures/fig08_rate_and_events.png)

*Hình 8. Tỷ lệ và số ca tái nhập viện sớm theo số lần nhập viện năm trước. Người dùng: quản lý chất lượng, nhóm xuất viện. Câu hỏi: nhóm nào nguy cơ cao nhất, và nhóm nào đóng góp nhiều ca nhất? Quyết định: ưu tiên theo dõi sau xuất viện cho người có ≥3 lần nhập viện năm trước, nhưng không bỏ qua nhóm 0 lần vì nhóm này có nhiều ca nhất.*

- **Nguy cơ tăng theo bậc thang.** Tỷ lệ tái nhập viện sớm tăng đều từ 8,59% (0 lần) lên 13,25%, 17,93% và **26,40%** (≥3 lần). Như vậy khoảng **1 trong 4** người có ≥3 lần nhập viện năm trước quay lại viện trong 30 ngày, gấp khoảng 3 lần nhóm 0 lần.
- **Gánh nặng lại nằm ở nhóm đông người.** Nhóm ≥3 lần chỉ chiếm 6,9% số lượt nhập viện nhưng đóng góp 15,9% số ca tái nhập viện sớm (1.799/11.314). Các nhóm có ≥1 lần nhập viện chiếm 33,3% số lượt và đóng góp 49,7% số ca. Ngược lại, nhóm 0 lần vẫn chiếm **50,3%** số ca (5.690) chỉ vì đây là nhóm đông nhất.

### 6.3. Mức độ liên quan sau hiệu chỉnh tuổi

![Hình 9](../viz/figures/fig09_forest_plot.png)

*Hình 9. Forest plot của OR thô (tròn xám) và OR hiệu chỉnh theo tuổi (vuông xanh), trục logarit (mẫu số: 99.340 lượt, 69.987 cụm bệnh nhân). Người dùng: trưởng nhóm chăm sóc đái tháo đường, quản lý chất lượng. Câu hỏi: mối liên quan mạnh đến đâu sau khi hiệu chỉnh tuổi? Quyết định: đưa số lần nhập viện năm trước vào tiêu chí sàng lọc nguy cơ khi xuất viện.*

- So với nhóm 0 lần, odds tái nhập viện sớm (đã hiệu chỉnh tuổi) cao gấp **1,61** lần ở nhóm 1 lần, **2,30** lần ở nhóm 2 lần và **3,83** lần ở nhóm ≥3 lần. Có một **quan hệ liều–đáp ứng** rõ ràng.
- Mọi KTC 95% đều nằm hoàn toàn trên 1 và không chồng lấn nhau giữa các nhóm liền kề, nên sự khác biệt giữa các bậc là ổn định.
- OR thô và OR hiệu chỉnh gần như bằng nhau (ví dụ ≥3: 3,82 so với 3,83). Như vậy **tuổi không gây nhiễu** đáng kể cho mối liên quan này.

## 7. Dashboard tương tác

Dashboard Streamlit (`dashboard/app.py`) đọc trực tiếp kho DuckDB ở chế độ chỉ đọc và tệp kết quả `results/main_table.csv`. Chạy bằng lệnh `streamlit run dashboard/app.py` hoặc `docker compose up -d dashboard` (http://localhost:8501). Bản trực tuyến: https://hust-diabetes.streamlit.app. Mỗi tab mở đầu bằng một khung ghi rõ **người dùng · câu hỏi · quyết định được hỗ trợ**.

| Tab | Người dùng | Câu hỏi | Quyết định | Nội dung |
|---|---|---|---|---|
| **Main result** | Trưởng nhóm chăm sóc đái tháo đường; nhóm xuất viện | Nguy cơ tái nhập viện sớm cao hơn bao nhiêu ở nhóm 1 / 2 / ≥3 lần, trước và sau hiệu chỉnh tuổi? | Có dùng số lần nhập viện năm trước làm cờ theo dõi sau xuất viện không | Chỉ số tổng quan, tỷ lệ có KTC 95%, forest plot, bảng kết quả chính |
| **Explore by group** | Quản lý chất lượng | Bậc thang nguy cơ có giữ nguyên trong một nhóm bệnh nhân cụ thể không; ca tái nhập viện tập trung ở đâu? | Khoa / đường nhập viện / hướng xuất viện nào cần rà soát trước | 6 bộ lọc (slice / dice), roll-up và drill-down theo 6 chiều có kiểm tra tổng, ẩn nhóm quá nhỏ |
| **Data quality** | Quản lý chất lượng; người đọc kết quả | Bao nhiêu lượt bị loại và vì sao; dữ liệu đầy đủ đến đâu? | Dữ liệu có đủ tin cậy cho câu hỏi này không | Các bước làm sạch, tỷ lệ thiếu trước/sau, bảng kiểm tra chất lượng |

Dashboard không chạy lại mô hình nào: tab *Main result* hiển thị đúng kết quả của `analysis/main_table.py`, còn tab *Explore by group* hiển thị tỷ lệ mô tả, chưa hiệu chỉnh.

## 8. Bàn luận

### 8.1. Diễn giải

Số lần nhập viện trong năm trước có liên quan mạnh, theo kiểu liều–đáp ứng, với tái nhập viện sớm. Mối liên quan này không bị giải thích bởi tuổi. Biến này có thể đại diện cho mức độ nặng của bệnh, gánh nặng bệnh kèm, khả năng tự quản lý bệnh hoặc mức độ hỗ trợ tại nhà, tức là những yếu tố làm người bệnh dễ quay lại viện. Về mặt ứng dụng, điều quan trọng là biến này **sẵn có lúc xuất viện và dễ dùng**: không cần tính điểm phức tạp, chỉ cần đếm số lần nhập viện trong hồ sơ.

### 8.2. Hàm ý cho từng người dùng

- **Nhóm xuất viện / bác sĩ:** người có ≥2 lần nhập viện năm trước (tỷ lệ tái nhập viện sớm 18–26%) nên được ưu tiên gọi điện, hẹn tái khám sớm hoặc được điều dưỡng chuyển tiếp theo dõi.
- **Quản lý chất lượng:** cờ "≥1 lần nhập viện năm trước" bao phủ 49,7% số ca tái nhập viện sớm trong khi chỉ nhắm vào 33,3% số lượt. Cần kết hợp với các tiêu chí khác, vì nhóm 0 lần vẫn chiếm một nửa số ca. Các ca chuyển sang cơ sở phục hồi chức năng (27,7%) là điểm nên rà soát quy trình bàn giao.
- **Trưởng nhóm chăm sóc đái tháo đường:** bằng chứng đủ mạnh và ổn định để đưa số lần nhập viện năm trước vào bộ tiêu chí sàng lọc nguy cơ. Tuy nhiên, hiệu quả của can thiệp cần được đánh giá riêng bằng nghiên cứu can thiệp.

### 8.3. Hạn chế

1. **Thiết kế quan sát:** kết quả là mối liên quan, không chứng minh quan hệ nhân quả. Giảm số lần nhập viện năm trước không chắc làm giảm tái nhập viện.
2. **Chỉ hiệu chỉnh theo tuổi**, theo đúng phạm vi câu hỏi. Các yếu tố khác (chẩn đoán chính, bệnh kèm, hướng xuất viện, ...) chưa được đưa vào mô hình nên vẫn có thể có nhiễu dư.
3. **OR khác với tỷ số nguy cơ:** khi kết cục không hiếm (26,4% ở nhóm ≥3), OR lớn hơn tỷ số nguy cơ. Tỷ số tỷ lệ thô giữa nhóm ≥3 và nhóm 0 là khoảng 3,1, so với OR 3,8.
4. **Kết cục chỉ gồm các lần tái nhập viện được ghi nhận trong hệ thống Health Facts.** Các lần tái nhập viện ở nơi khác có thể bị bỏ sót.
5. **Không có mã bệnh viện hay vị trí**, nên không xét được sự khác biệt giữa bệnh viện và không có bản đồ. Dữ liệu từ 1999–2008, nên thực hành lâm sàng hiện nay có thể đã khác.
6. **Thứ tự các lượt nhập viện** của một bệnh nhân không có ngày tháng. Tuy vậy, câu hỏi chính dùng `number_inpatient` có sẵn trong mỗi lượt nên không phụ thuộc vào thứ tự này.

### 8.4. So sánh với Strack và cộng sự (2014)

Nhóm dùng cùng bộ dữ liệu và cùng quy ước với bài báo của Strack: loại các lượt tử vong / chăm sóc cuối đời, nhóm ICD-9 theo cùng khoảng mã, và coi "None" ở HbA1c là "không đo" chứ không phải thiếu. Khác biệt chính: Strack chỉ giữ **lượt đầu tiên của mỗi bệnh nhân** và tập trung vào việc đo HbA1c, còn báo cáo này dùng **toàn bộ các lượt** và xử lý tương quan bằng sai số chuẩn cluster-robust, với phơi nhiễm là số lần nhập viện năm trước.

## 9. Kết luận

1. Từ 101.766 lượt nhập viện thô, quy trình quản lý dữ liệu tái lập được (thu thập, tích hợp, làm sạch, đảm bảo chất lượng, lưu trữ dạng hình sao) tạo ra mẫu phân tích **99.340 lượt / 69.987 bệnh nhân**. Các biến của câu hỏi chính đầy đủ và hợp lệ 100%.
2. Tỷ lệ tái nhập viện sớm tăng từ **8,59%** (0 lần) lên **26,40%** (≥3 lần nhập viện năm trước). Sau khi hiệu chỉnh tuổi, OR là **1,61 / 2,30 / 3,83** cho nhóm 1 / 2 / ≥3 lần (nhóm ≥3: KTC 95% 3,56–4,12).
3. Số lần nhập viện năm trước là một **cờ sàng lọc đơn giản, có sẵn lúc xuất viện** để ưu tiên theo dõi sau xuất viện. Cờ này nên dùng kèm tiêu chí khác, vì nhóm không có lần nhập viện trước vẫn chiếm một nửa số ca tái nhập viện sớm.

## 10. Tái lập kết quả

| Việc | Lệnh |
|---|---|
| Chạy toàn bộ (pipeline, phân tích, hình) | `python run_all.py` |
| Chỉ dựng lại hình và bảng | `python run_all.py viz` |
| Dựng PDF báo cáo này | `python report/build_pdf.py` |
| Docker: pipeline rồi dashboard | `docker compose run --rm pipeline && docker compose up -d dashboard` |

Mã nguồn: https://github.com/cuongbui312/diabetes. Chỉ mục toàn bộ hình, bảng và các kiểm tra số liệu (30 kiểm tra, tất cả đạt): `viz/README.md`.

## Phụ lục A. Các truy vấn OLAP khác

Các hình trong phụ lục là **mô tả, chưa hiệu chỉnh**, minh họa các phép slice, dice và pivot qua bảng cầu nối trên kho dữ liệu.

### A.1. Slice: xét nghiệm HbA1c ở người bệnh có chẩn đoán chính là bệnh tuần hoàn

Cắt kho theo một giá trị của chiều chẩn đoán (nhóm tuần hoàn, 29.680 lượt). Tỷ lệ tái nhập viện sớm gần như như nhau giữa người được đo HbA1c (11,1%; 581/5.230) và không được đo (11,8%; 2.888/24.450), và KTC 95% hai nhóm chồng lấn nhau. Chỉ 17,6% số lượt trong nhóm này được đo HbA1c.

![Hình A1](../viz/figures/figA1_olap_slice.png)

*Hình A1. Slice: tái nhập viện theo việc đo HbA1c, chẩn đoán chính tuần hoàn. Người dùng: trưởng nhóm chăm sóc đái tháo đường. Câu hỏi: trong nhóm bệnh tuần hoàn, tỷ lệ có khác theo việc đo HbA1c không? Quyết định: chọn các lượt bệnh tuần hoàn không được đo HbA1c để rà soát thực hành xét nghiệm.*

### A.2. Dice: nhóm tuổi × nguồn nhập viện (chỉ nhập viện cấp cứu)

Lọc theo nhiều chiều cùng lúc (52.369 lượt nhập viện cấp cứu). Không có ô trống: mọi tổ hợp đều có ít nhất 20 lượt. Các ô có cỡ mẫu đủ lớn dao động 10–13%, cao nhất là nhóm 80+ (12,9% qua cấp cứu, 13,2% qua giới thiệu). Các ô cao hơn (<40 tuổi, chuyển viện 14,8%, n = 169; <40 tuổi, khác 15,0%, n = 20) có cỡ mẫu nhỏ và KTC rộng.

![Hình A2](../viz/figures/figA2_olap_dice.png)

*Hình A2. Dice: nhóm tuổi × nguồn nhập viện, chỉ nhập viện cấp cứu. Người dùng: quản lý chất lượng, khoa cấp cứu. Câu hỏi: tổ hợp tuổi × nguồn nhập viện nào có tỷ lệ cao? Quyết định: chọn các ô có tỷ lệ cao và đủ cỡ mẫu để rà soát.*

### A.3. Pivot qua bảng cầu nối: nhóm thuốc đái tháo đường

Đi qua `bridge_encounter_medication` → `dim_medication`, mỗi cặp (lượt nhập viện, nhóm thuốc) chỉ được đếm một lần. Một lượt có thể thuộc nhiều nhóm thuốc, nên tổng n (117.516) lớn hơn số lượt có dùng thuốc đái tháo đường (76.717). Tỷ lệ cao nhất là meglitinide (12,8%) và insulin (12,4%; 52.964 lượt), thấp nhất là biguanide/metformin (9,8%) và ức chế alpha-glucosidase (9,4%). Chênh lệch này phản ánh mức độ nặng của người bệnh dùng từng loại thuốc, **không phải tác dụng của thuốc**.

![Hình A3](../viz/figures/figA3_olap_drug_class.png)

*Hình A3. Tái nhập viện 30 ngày theo nhóm thuốc đái tháo đường (qua bảng cầu nối). Người dùng: trưởng nhóm chăm sóc đái tháo đường, dược sĩ lâm sàng. Câu hỏi: nhóm thuốc nào đi kèm tỷ lệ tái nhập viện cao hơn? Quyết định: chọn các lượt dùng insulin để rà soát hướng dẫn dùng thuốc khi xuất viện.*

## Phụ lục B. Giá trị thiếu trước và sau làm sạch

![Hình 4](../viz/figures/fig04_missing_before_after.png)

*Hình 4. Giá trị thiếu trước (101.766 lượt) và sau làm sạch (99.340 lượt). Cột weight bị bỏ; các biến khác gần như không đổi vì bước làm sạch không điền giá trị thiếu. Người dùng: nhóm dữ liệu, nhóm thống kê. Câu hỏi: làm sạch xử lý được giá trị thiếu đến đâu? Quyết định: biến nào cần nhóm "Missing" hoặc phân tích độ nhạy.*

## Phụ lục C. Phân công nhóm

| Cặp | Vai trò | Sản phẩm bàn giao |
|---|---|---|
| Cặp A: Kỹ thuật dữ liệu | Khảo sát, tích hợp, làm sạch, chất lượng, kho hình sao, chuẩn bị biến | `data/curated/encounters.parquet`, `data/warehouse.duckdb`, `docs/data_dictionary.md`, báo cáo chất lượng |
| Cặp B: Thống kê | Bảng kết quả chính (OR thô và hiệu chỉnh theo tuổi) | `results/main_table.csv`, `results/main_table.md` |
| Cặp C: Trực quan và truyền thông | Hình, bảng, dashboard, báo cáo | `viz/`, `dashboard/app.py`, `report/` |

Kiểm tra chéo: A kiểm tra B, B kiểm tra C, C kiểm tra A.
