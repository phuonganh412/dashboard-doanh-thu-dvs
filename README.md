# Dashboard TV doanh thu Dịch vụ số

Dashboard: https://claude.ai/artifact/CrqgYAWGZURuhCr38s5aw7 (riêng tư cho tới khi chia sẻ bằng nút Share trên trang).

| File | Chạy ở đâu | Việc |
|---|---|---|
| `vigame_dashboard_cell.py` | Dán vào **một ô** của notebook mới trong `garena/notebooks/game_PA/` trên Server 50. Đọc mọi file nguồn `game_dcb/vigame` + `transaction` | In khung `[VG-NGAY]`, `[VG-THE-NGAY …]`, `[VG-THE-THANG …]`; lần đầu (`lich_su`) thêm `[VG-TRANG-THAI]` |
| `vigame_dashboard.ipynb` | Bản cũ, không dùng nữa | |
| `bao_hiem_dashboard_cell.py` | Tạm chưa dùng: log bảo hiểm chưa vào được, số bảo hiểm lấy từ báo cáo vận hành | In khung `[BH-NGAY]` để chụp |
| `index.html` | Bản sao trang dashboard (bản thật nằm trong artifact) | Sửa giao diện thì sửa ở artifact |

## Mỗi sáng 9h

1. Server 50: chạy pipeline hằng ngày như thường lệ, rồi `Run All` notebook Vigame (`CHE_DO = "ngay"`).
2. Chạy notebook bảo hiểm mục 1–8, rồi ô dashboard ở cuối (`CHE_DO_BH = "ngay"`).
3. Chụp từng khung viền xanh (có mã `[VG-…]`, `[BH-…]` ở tiêu đề) và dòng "Dữ liệu đến ngày".
4. Gửi ảnh cho Claude: "cập nhật dashboard". Claude đối chiếu dòng TỔNG trước khi ghi, rồi báo lại số đã ghi.

Mỗi lần gửi lại 7 ngày gần nhất, nên số của ngày trước bị trễ sẽ tự được sửa.

## Lần đầu

Đặt `CHE_DO = "lich_su"` (Vigame, từ 01/08/2026) và `CHE_DO_BH = "lich_su"` (bảo hiểm, từ 01/11/2026), chụp hết các khung, gửi Claude. Chụp thêm khung `[VG-TRANG-THAI]` một lần để thống nhất "đơn không thành công" gồm những trạng thái nào.

## Kế hoạch tháng

Nhắn Claude: "kế hoạch tháng 01/2027: Vigame X đồng, bảo hiểm Y đồng".
