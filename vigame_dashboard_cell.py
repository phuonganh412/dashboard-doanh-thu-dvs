# ===== DASHBOARD TV · VIGAME — doanh thu theo ngày, đơn thành công, doanh thu theo loại thẻ (Garena / Imedia) =====
# Dán nguyên ô này vào MỘT ô code của một notebook mới trong garena/notebooks/game_PA/ trên Server 50, rồi chạy.
# Đọc thẳng MỌI file nguồn game_dcb/vigame + game_dcb/transaction trên HCP (cùng cách đọc của pipeline, src/lake/jobs/orders.py),
# mỗi TRANSACTION_ID giữ một dòng theo QĐ-12. Không cần chạy pipeline trước. Chỉ in số tổng hợp, không in SĐT/email/mã đơn.
#
# Quy tắc lấy đúng như ALL_VIGAME của notebook game/16 (mục 0) và bảng "doanh thu theo loại thẻ" (mục 11.6):
#   - mỗi TRANSACTION_ID một dòng: file dt mới hơn → LAST_UPDATED mới hơn → PAYMENT_DATE mới hơn
#   - loại thẻ = TYPE_CARD: GARENA (kể cả mã đơn GRN…), VINAGAME (VNG/Zing), VTC, SCOIN, FUNCARD, GOSU…
#     TYPE_CARD rỗng = gói V / nạp ONG, không phải thẻ game: không tính doanh thu, chỉ hiện ở bảng trạng thái
#   - thành công: Garena = 'GARENA_SUCCESS' (như fct_order); thẻ khác (Imedia) = trạng thái kết thúc bằng SUCCESS ('IMEDIA_SUCCESS')
#   - chỉ từ DICH_VU_TU; dòng khớp thẻ VNG/Zing/Roblox… (THE_NGOAI_GARENA_KHOA) trước VNG_TU bị bỏ; dòng không có ngày tạo bị bỏ
#   doanh_thu = Σ TOTAL_MONEY của đơn thành công; ngày = CREATED_DATE (ngày tạo đơn, giờ Việt Nam).
#
# Mỗi sáng: CHE_DO = "ngay" → chụp từng khung viền xanh (mã [VG-…] ở tiêu đề) và dòng "Dữ liệu đến ngày", gửi Claude.
# Lần đầu:  CHE_DO = "lich_su" → in từ TU_NGAY, mỗi tháng một khung; chụp hết, kể cả khung [VG-TRANG-THAI].
CHE_DO = "ngay"          # "ngay" = 7 ngày gần nhất (gửi lại 7 ngày để sửa số đến trễ) · "lich_su" = từ TU_NGAY
SO_NGAY = 7
TU_NGAY = "2026-08-01"   # mốc chính thức của Vigame
DICH_VU_TU = "2026-07-01"  # như notebook 16: trước ngày này là gói cũ, bỏ
VNG_TU = "2026-11-01"      # như notebook 16: thẻ VNG bán từ 11/2026; dòng khớp VNG trước ngày này bỏ
THE_NGOAI_GARENA_KHOA = r"(?i)vng|zing|roblox|gunny|v[õo] l[âa]m|vcoin"   # như notebook 16

import datetime as dt_
import numbers
import sys
from pathlib import Path

import pandas as pd
from IPython.display import HTML, display

# ---- 1. Nạp nguồn bằng code của dự án (cần đứng trong garena/, ví dụ garena/notebooks/game_PA/)
PROJECT_ROOT = next((p for p in [Path.cwd().resolve(), *Path.cwd().resolve().parents] if (p / "src" / "lake").is_dir()), None)
assert PROJECT_ROOT, "Không thấy thư mục dự án garena/ (có src/lake): mở notebook này trong garena/notebooks/game_PA/"
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
from src.lake.config import load_config  # noqa: E402
from src.lake.duck import connect as lake_connect  # noqa: E402
from src.lake.jobs.orders import source_files, typed_source_sql  # noqa: E402

CFG = load_config()
con = lake_connect(CFG)
files = source_files(con, CFG)
print(f"Nguồn: {len(files['vigame'])} file vigame, {len(files['transaction'])} file transaction")
con.execute(f"CREATE OR REPLACE TEMP TABLE vg_typed AS {typed_source_sql(con, CFG, files)}")
_khoa = THE_NGOAI_GARENA_KHOA.replace("(?i)", "").replace("'", "''")
con.execute(f"""
CREATE OR REPLACE TEMP TABLE vg_all AS
WITH k AS (
  SELECT * FROM vg_typed
  QUALIFY transaction_id IS NULL OR row_number() OVER (
      PARTITION BY transaction_id ORDER BY _src_dt DESC NULLS LAST, last_updated_ts DESC NULLS LAST, paid_ts DESC NULLS LAST) = 1),
c AS (
  SELECT *, type_card = 'GARENA' OR coalesce(order_id, '') LIKE 'GRN%' AS la_garena,
         regexp_matches(coalesce(type_card, '(rỗng)') || ' ' || coalesce(item_name, ''), '{_khoa}', 'i') AS la_vng
  FROM k)
SELECT created_dt AS ngay, coalesce(status, '') AS status, coalesce(item_name, '(rỗng)') AS loai_goi, coalesce(amount_vnd, 0) AS tien, la_garena, la_vng,
       CASE WHEN la_garena THEN 'GARENA' ELSE coalesce(type_card, '(rỗng)') END AS loai_the,
       CASE WHEN la_garena THEN coalesce(status, '') = 'GARENA_SUCCESS' ELSE coalesce(status, '') LIKE '%SUCCESS' END AS thanh_cong
FROM c
WHERE created_dt IS NOT NULL AND created_dt >= DATE '{DICH_VU_TU}' AND NOT (la_vng AND created_dt < DATE '{VNG_TU}')""")
# vg = chỉ thẻ game (bỏ gói V / nạp ONG có TYPE_CARD rỗng); nhom: GARENA hoặc IMEDIA (mọi thẻ game ngoài Garena)
con.execute("""CREATE OR REPLACE TEMP TABLE vg AS
               SELECT *, CASE WHEN la_garena THEN 'GARENA' ELSE 'IMEDIA' END AS nhom FROM vg_all WHERE loai_the <> '(rỗng)'""")
print(con.execute("""SELECT loai_the, count(*) AS giao_dich, count(*) FILTER (WHERE thanh_cong) AS thanh_cong
                     FROM vg_all GROUP BY 1 ORDER BY 2 DESC""").df().to_string(index=False))

den = con.execute("SELECT max(ngay) FROM vg").fetchone()[0]
HOM_QUA = dt_.date.today() - dt_.timedelta(days=1)
print(f"Dữ liệu đến ngày: {den} · hôm qua: {HOM_QUA} · chạy lúc {dt_.datetime.now():%d/%m/%Y %H:%M}")
if den is None or den < HOM_QUA:
    print("[!!] CHƯA CÓ ĐỦ NGÀY HÔM QUA — Ops chưa đẩy file transaction của hôm qua lên HCP. Vẫn chụp được nhưng hôm qua sẽ thiếu.")


def q(sql):
    return con.execute(sql).df()


# ---- 2. Đối chiếu Garena với fct_order của pipeline (nếu có): hai cách đọc phải ra cùng doanh thu
try:
    fct = CFG.lake_root / "silver" / "fct_order" / "data"
    a = con.execute(f"""SELECT coalesce(sum(amount_vnd) FILTER (WHERE is_success), 0) FROM read_parquet('{(fct / '*.parquet').as_posix()}')
                        WHERE created_dt >= DATE '{DICH_VU_TU}'""").fetchone()[0]
    fmax = con.execute(f"SELECT max(created_dt) FROM read_parquet('{(fct / '*.parquet').as_posix()}')").fetchone()[0]
    b = con.execute(f"SELECT coalesce(sum(tien) FILTER (WHERE thanh_cong AND nhom = 'GARENA'), 0) FROM vg WHERE ngay <= DATE '{fmax}'").fetchone()[0]
    print(f"Đối chiếu Garena đến {fmax}: fct_order {a:,} · notebook này {b:,} · lệch {b - a:,}" + ("  ✓" if a == b else "  [!] lệch: báo Claude"))
except Exception as e:  # noqa: BLE001
    print("Bỏ qua đối chiếu fct_order:", repr(e)[:200])

# ---- 3. Hiển thị để chụp: chữ to, dấu phẩy ngăn nghìn, dòng TỔNG để Claude đối chiếu khi đọc ảnh
_CSS = """<style>
.sc{font-family:'DejaVu Sans Mono',Consolas,monospace;font-size:21px;color:#000;background:#fff;
    border:3px solid #0b3a8c;padding:14px 18px;margin:18px 0;display:inline-block}
.sc h3{font-size:22px;margin:0 0 4px;color:#0b3a8c}.sc .m{font-size:16px;color:#333;margin-bottom:10px}
.sc table{border-collapse:collapse}.sc th,.sc td{padding:5px 16px;border:1px solid #999;white-space:nowrap}
.sc th{background:#dde6f5;font-weight:700}.sc td.n{text-align:right}.sc tr:nth-child(even) td{background:#f3f3f3}
.sc tr.t td{font-weight:700;background:#ffe9a8!important;border-top:3px solid #000}
</style>"""
display(HTML(_CSS))


def _f(v):
    if v is None or (isinstance(v, float) and v != v):
        return "-"
    if isinstance(v, numbers.Number) and not isinstance(v, bool):
        return f"{int(round(float(v))):,}"
    return str(v)


def chup(df, ma_khoi, tieu_de):
    cols = list(df.columns)
    num = [c for c in cols if pd.api.types.is_numeric_dtype(df[c])]
    h = [f"<div class='sc'><h3>[{ma_khoi}] {tieu_de}</h3>",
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


def bang_ngay(d0, d1):
    return q(f"""
        WITH lich AS (SELECT CAST(generate_series AS DATE) AS ngay FROM generate_series(TIMESTAMP '{d0}', TIMESTAMP '{d1}', INTERVAL 1 DAY)),
             t AS (SELECT ngay,
                     coalesce(sum(tien) FILTER (WHERE thanh_cong), 0)                     AS doanh_thu,
                     count(*) FILTER (WHERE thanh_cong)                                   AS don_tc,
                     coalesce(sum(tien) FILTER (WHERE thanh_cong AND nhom = 'GARENA'), 0) AS dt_garena,
                     count(*) FILTER (WHERE thanh_cong AND nhom = 'GARENA')               AS don_garena,
                     coalesce(sum(tien) FILTER (WHERE thanh_cong AND nhom = 'IMEDIA'), 0) AS dt_imedia,
                     count(*) FILTER (WHERE thanh_cong AND nhom = 'IMEDIA')               AS don_imedia,
                     count(*) FILTER (WHERE NOT thanh_cong)                              AS don_khong_tc
                   FROM vg GROUP BY 1)
        SELECT strftime(l.ngay, '%Y-%m-%d') AS ngay, coalesce(doanh_thu, 0) AS doanh_thu, coalesce(don_tc, 0) AS don_tc,
               coalesce(dt_garena, 0) AS dt_garena, coalesce(don_garena, 0) AS don_garena,
               coalesce(dt_imedia, 0) AS dt_imedia, coalesce(don_imedia, 0) AS don_imedia, coalesce(don_khong_tc, 0) AS don_khong_tc
        FROM lich l LEFT JOIN t USING (ngay) ORDER BY 1""")


def bang_the(d0, d1):
    return q(f"""SELECT loai_the, loai_goi, sum(tien) AS doanh_thu, count(*) AS don_tc
                 FROM vg WHERE thanh_cong AND ngay BETWEEN DATE '{d0}' AND DATE '{d1}'
                 GROUP BY 1, 2 ORDER BY CASE WHEN loai_the = 'GARENA' THEN 0 ELSE 1 END, loai_the, doanh_thu DESC""")


def bang_loai_the_thang(d0, d1):
    """Như bảng "doanh thu theo loại thẻ" của notebook 16 mục 11.6: loại thẻ × tháng, VNĐ đầy đủ."""
    t = q(f"""SELECT loai_the, strftime(ngay, '%Y-%m') AS thang, sum(tien) AS doanh_thu
              FROM vg WHERE thanh_cong AND ngay BETWEEN DATE '{d0}' AND DATE '{d1}' GROUP BY 1, 2""")
    if t.empty:
        return t
    p = t.pivot(index="loai_the", columns="thang", values="doanh_thu").fillna(0).astype("int64")
    p = p.loc[p.sum(axis=1).sort_values(ascending=False).index].reset_index()
    p.columns.name = None
    return p


# ---- 4. In các khung để chụp
if CHE_DO == "ngay":
    d1 = HOM_QUA
    d0 = d1 - dt_.timedelta(days=SO_NGAY - 1)
    chup(bang_ngay(d0, d1), "VG-NGAY", f"VIGAME · doanh thu và đơn thành công theo ngày {d0:%d/%m} → {d1:%d/%m/%Y}")
    chup(bang_the(d1, d1), f"VG-THE-NGAY {d1:%Y-%m-%d}", f"VIGAME · doanh thu theo loại thẻ · ngày {d1:%d/%m/%Y}")
    m0 = d1.replace(day=1)
    chup(bang_the(m0, d1), f"VG-THE-THANG {d1:%Y-%m}", f"VIGAME · doanh thu theo loại thẻ · lũy kế {m0:%d/%m} → {d1:%d/%m/%Y}")
else:
    d = pd.Timestamp(TU_NGAY).date()
    while d <= HOM_QUA:
        nxt = (pd.Timestamp(d) + pd.offsets.MonthBegin(1)).date()
        e = min(nxt - dt_.timedelta(days=1), HOM_QUA)
        chup(bang_ngay(d, e), "VG-NGAY", f"VIGAME · doanh thu và đơn thành công theo ngày · tháng {d:%m/%Y}")
        chup(bang_the(d, e), f"VG-THE-THANG {d:%Y-%m}", f"VIGAME · doanh thu theo loại thẻ · tháng {d:%m/%Y} ({d:%d/%m} → {e:%d/%m})")
        d = nxt
    chup(bang_loai_the_thang(pd.Timestamp(TU_NGAY).date(), HOM_QUA), "VG-LOAI-THE-THANG", "VIGAME · doanh thu thẻ game thành công theo loại thẻ × tháng (như notebook 16 mục 11.6)")
    tt = q(f"""SELECT loai_the, status AS trang_thai, count(*) AS so_don, count(*) FILTER (WHERE thanh_cong) AS tinh_thanh_cong, sum(tien) AS tien
               FROM vg_all WHERE ngay >= DATE '{HOM_QUA - dt_.timedelta(days=29)}' GROUP BY ALL ORDER BY 1, 3 DESC""")
    chup(tt, "VG-TRANG-THAI", "VIGAME · số đơn theo loại thẻ × trạng thái · 30 ngày, kể cả gói V (rỗng) (chỉ chụp lần đầu, để đối chiếu định nghĩa)")
