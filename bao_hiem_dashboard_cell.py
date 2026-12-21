# ===== DASHBOARD TV · Bảo hiểm tai nạn dân sự — số liệu để chụp màn hình =====
# Dán vào MỘT ô code mới ở CUỐI notebook 01_insurance_log_analysis (sau mục 8), chạy các mục 1–8 trước rồi chạy ô này.
# Đặt DT_FROM = "2026-11-01" ở mục 0 nếu muốn lấy từ đầu tháng 11 (hiện notebook bỏ ngày 03/11 vì bảng mã HCP bắt đầu 04/11).
# Chỉ in số tổng hợp theo ngày, không có SĐT, mã truy cập, thông tin xe.
#
#   doanh_thu  = Σ tiền của giao dịch thanh toán thành công (mục 6: PAYMENT_CONFIRMED, responseCode 00, đã loại lặp),
#                theo NGÀY THANH TOÁN (lần xác nhận thành công đầu tiên). Chưa phải số đã đối soát với đối tác AAA.
#   giao_dich  = số giao dịch thành công; gd_chua_ro_tien = giao dịch có callback tiền không nhất quán (không cộng vào doanh_thu)
#   sms        = số mã truy cập cấp trong ngày (bảng INSURANCE_CODE_LOG, sau khử trùng) ≈ số SMS push
#   click      = số phiên (sessionHash) có PAGE_VIEW trong ngày ≈ số lượt mở link
#   Tỷ lệ click/SMS và chuyển đổi do dashboard tự tính từ các cột này.
CHE_DO_BH = "ngay"        # "ngay" = 7 ngày gần nhất · "lich_su" = từ BH_TU_NGAY đến hôm qua (một khung)
SO_NGAY_BH = 7
BH_TU_NGAY = "2026-11-01"

from IPython.display import HTML

_CSS = """<style>
.sc{font-family:'DejaVu Sans Mono',Consolas,monospace;font-size:21px;color:#000;background:#fff;
    border:3px solid #0b3a8c;padding:14px 18px;margin:18px 0;display:inline-block}
.sc h3{font-size:22px;margin:0 0 4px;color:#0b3a8c}.sc .m{font-size:16px;color:#333;margin-bottom:10px}
.sc table{border-collapse:collapse}.sc th,.sc td{padding:5px 16px;border:1px solid #999;white-space:nowrap}
.sc th{background:#dde6f5;font-weight:700}.sc td.n{text-align:right}.sc tr:nth-child(even) td{background:#f3f3f3}
.sc tr.t td{font-weight:700;background:#ffe9a8!important;border-top:3px solid #000}
</style>"""


def _f(v):
    if v is None or (isinstance(v, float) and v != v):
        return "-"
    if isinstance(v, (int, float)):
        return f"{int(round(v)):,}"
    return str(v)


def chup(df, ma_khoi, tieu_de):
    cols = list(df.columns)
    num = [c for c in cols if pd.api.types.is_numeric_dtype(df[c])]
    h = [_CSS, f"<div class='sc'><h3>[{ma_khoi}] {tieu_de}</h3>",
         f"<div class='m'>Chạy lúc {dt_.datetime.now():%d/%m/%Y %H:%M} · {len(df)} dòng · số nguyên VNĐ, dấu phẩy ngăn nghìn</div>",
         "<table><tr>" + "".join(f"<th>{c}</th>" for c in cols) + "</tr>"]
    for _, r in df.iterrows():
        h.append("<tr>" + "".join(f"<td class='{'n' if c in num else ''}'>{_f(r[c])}</td>" for c in cols) + "</tr>")
    if len(df):
        h.append("<tr class='t'>" + "".join(
            f"<td class='n'>{_f(df[c].sum())}</td>" if c in num else ("<td>TỔNG</td>" if i == 0 else "<td></td>")
            for i, c in enumerate(cols)) + "</tr>")
    h.append("</table></div>")
    display(HTML("".join(h)))


_hom_qua = dt_.date.today() - dt_.timedelta(days=1)
if CHE_DO_BH == "ngay":
    _d0, _d1 = _hom_qua - dt_.timedelta(days=SO_NGAY_BH - 1), _hom_qua
else:
    _d0, _d1 = pd.Timestamp(BH_TU_NGAY).date(), _hom_qua

print(f"Log bảo hiểm đến: {one('SELECT max(ts) FROM lgu')} · mã SMS đến: {one('SELECT max(cts) FROM cdu')} · hôm qua: {_hom_qua}")
if (one("SELECT max(d) FROM lgu") or dt_.date(1900, 1, 1)) < _hom_qua:
    print("[!!] LOG CHƯA ĐỦ NGÀY HÔM QUA — Ops chưa đẩy đủ file lên HCP; vẫn chụp được nhưng hôm qua sẽ thiếu.")

bh_ngay = q(f"""
WITH lich AS (SELECT CAST(generate_series AS DATE) AS ngay
              FROM generate_series(TIMESTAMP '{_d0}', TIMESTAMP '{_d1}', INTERVAL 1 DAY)),
     tt AS (SELECT ngay_tt AS ngay, coalesce(sum(tien), 0) AS doanh_thu, count(*) AS giao_dich,
                   count(*) FILTER (WHERE tien IS NULL) AS gd_chua_ro_tien
            FROM txn GROUP BY 1),
     sm AS (SELECT CAST(cts AS DATE) AS ngay, count(*) AS sms FROM cdu WHERE cts IS NOT NULL GROUP BY 1),
     ck AS (SELECT d AS ngay, count(DISTINCT session) AS click FROM ev
            WHERE event_type = 'USER_ACTION' AND action = 'PAGE_VIEW' AND session IS NOT NULL GROUP BY 1)
SELECT strftime(l.ngay, '%Y-%m-%d') AS ngay,
       coalesce(tt.doanh_thu, 0) AS doanh_thu, coalesce(tt.giao_dich, 0) AS giao_dich,
       coalesce(sm.sms, 0) AS sms, coalesce(ck.click, 0) AS click, coalesce(tt.gd_chua_ro_tien, 0) AS gd_chua_ro_tien
FROM lich l LEFT JOIN tt USING (ngay) LEFT JOIN sm USING (ngay) LEFT JOIN ck USING (ngay)
ORDER BY 1""")

# đối soát: Σ trong kỳ khớp bảng txn
_chk = one(f"SELECT coalesce(sum(tien), 0) FROM txn WHERE ngay_tt BETWEEN DATE '{_d0}' AND DATE '{_d1}'")
assert abs(_chk - bh_ngay["doanh_thu"].sum()) < 1, "Lệch tổng doanh thu bảo hiểm"
chup(bh_ngay, "BH-NGAY", f"BẢO HIỂM · tổng theo ngày {_d0:%d/%m} → {_d1:%d/%m/%Y}")
