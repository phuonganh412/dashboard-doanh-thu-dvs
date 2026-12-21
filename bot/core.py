"""Đọc file Excel của bot Notification_System và ghi số Vigame vào vercel/data.json.

Hai loại file bot gửi vào nhóm Telegram:
  SHOPEE_B2C_REPORT_<YYYYMMDD>_<HHMMSS>.xlsx  số lũy kế trong ngày, gửi nhiều lần/ngày, gộp theo loại thẻ
                                             (NGAY, PRICE, PRODUCT_NAME, TOTAL_QTY, DISCOUNTED_PRICE, COST, PROVIDER_CODE)
  SHOPEE_B2C_DETAIL_<YYYYMMDD>_<HHMMSS>.xlsx  từng giao dịch của ngày <YYYYMMDD>, gửi lúc ~8:00 hôm sau
                                             (NGAY, PRICE, DISCOUNTED_PRICE, BILL_ID, PACKAGE_NAME, ..., QUANTITY, COST)
  REPORT  -> số tạm tính của ngày (lấy bản mới nhất).
  DETAIL  -> số chốt của ngày (đã đối chiếu: khớp số chốt notebook 16 các ngày 04, 06, 07/12/2026).
Doanh thu = cột COST (giá sau chiết khấu), cùng cách tính với dashboard.
File DETAIL có email/SĐT khách: chỉ lấy số tổng hợp, không ghi gì của khách ra ngoài.

Khách mua 10 thẻ (từ DETAIL): đơn 10 thẻ = đơn (BILL_ID) có tổng QUANTITY = 10. Khách mua 10 thẻ = khách có ít nhất một
đơn 10 thẻ trong tháng (trong các ngày bot đọc); khách lẻ = các khách còn lại. Để nhận ra cùng một khách qua các ngày,
bot chỉ giữ mã băm một chiều (sha256 có muối riêng) của email/SĐT trong state.json trên máy; data.json chỉ có số tổng theo ngày.

Số tháng: các tháng đã nhập tay từ notebook có "nền" (base) chốt đến một ngày (cutoff). Bot chỉ ghi các ngày sau cutoff,
tổng tháng = nền + các ngày của bot. Mỗi lần ghi đều tính lại từ nền nên chạy lại bao nhiêu lần cũng ra cùng kết quả.
"""
import copy
import hashlib
import json
import re
from collections import defaultdict
from datetime import datetime

FILE_RE = re.compile(r"^SHOPEE_B2C_(REPORT|DETAIL)_(\d{8})_(\d{6})\.xlsx$", re.I)
NPH_RE = [  # (mẫu tên thẻ, nhà phát hành, tên chuẩn)
    (re.compile(r"(?i)^\s*garena"), "GARENA", "Garena"),
    (re.compile(r"(?i)^\s*zing"), "VINAGAME", "ZingCard"),
    (re.compile(r"(?i)^\s*vcoin"), "VTC", "Vcoin"),
    (re.compile(r"(?i)^\s*scoin"), "SCOIN", "Scoin"),
]
CUST_COLS = ("MSISDN", "PHONE", "SDT", "SO_DIEN_THOAI", "MOBILE", "EMAIL", "CUSTOMER", "USER")  # cột nhận diện khách, ưu tiên theo thứ tự
NPH_FIELD = {"GARENA": "garena", "VINAGAME": "vinagame", "VTC": "vtc", "SCOIN": "scoin"}


def file_info(name):
    """('REPORT'|'DETAIL', 'YYYY-MM-DD', 'YYYYMMDD_HHMMSS') hoặc None nếu không phải file của bot."""
    m = FILE_RE.match(name or "")
    if not m:
        return None
    k, d, t = m.groups()
    return k.upper(), f"{d[:4]}-{d[4:6]}-{d[6:]}", f"{d}_{t}"


def card_name(raw, price=None, provider=None):
    """Chuẩn hoá tên thẻ: 'VCOIN 1000.000' -> ('VTC', 'Vcoin 1.000.000'). File cũ không có tên thì dựng từ mệnh giá."""
    raw = (raw or "").strip()
    if not raw and price and (provider or "SHOPEE").upper() == "SHOPEE":
        raw = f"Garena {price}"
    for pat, nph, canon in NPH_RE:
        if pat.match(raw):
            digits = re.sub(r"\D", "", raw)
            if digits:
                return nph, f"{canon} {int(digits):,}".replace(",", ".")
            return nph, f"{canon} (chưa rõ mệnh giá)"
    return "IMEDIA_KHAC", raw or "Thẻ khác (chưa rõ)"


def _rows(path):
    import openpyxl
    ws = openpyxl.load_workbook(path, read_only=True, data_only=True).active
    it = ws.iter_rows(values_only=True)
    head = [str(h or "").strip().upper() for h in next(it)]
    for r in it:
        if r and r[0] not in (None, "") and str(r[0]).strip().upper() != "TOTAL":
            yield dict(zip(head, r))


def _cust_col(head):
    for want in CUST_COLS:
        for h in head:
            if want in h:
                return h
    return None


def parse_file(path, name, salt=""):
    """Đọc một file của bot -> dict báo cáo của một ngày (chỉ số tổng hợp; DETAIL thêm phần khách mua 10 thẻ, khách chỉ là mã băm)."""
    kind, day, gen = file_info(name)
    cards = defaultdict(lambda: {"doanh_thu": 0, "so_the": 0, "bills": set()})
    bills = defaultdict(lambda: {"qty": 0, "cost": 0, "cust": None})
    rows = list(_rows(path))
    head = list(rows[0].keys()) if rows else []
    ccol = _cust_col(head) if kind == "DETAIL" else None
    for i, r in enumerate(rows):
        if kind == "DETAIL":
            b = bills[str(r.get("BILL_ID") or f"_row{i}")]
            b["qty"] += int(r.get("QUANTITY") or 0)
            b["cost"] += int(r.get("COST") or 0)
            v = str(r.get(ccol) or "").strip().lower() if ccol else ""
            if v and not b["cust"]:
                b["cust"] = hashlib.sha256((salt + v).encode()).hexdigest()[:16]
        if kind == "REPORT" and r.get("NGAY") and str(r["NGAY"])[:10] != day:
            day = str(r["NGAY"])[:10]  # REPORT ghi ngày trong cột NGAY: tin theo nội dung file
        nph, lt = card_name(r.get("PRODUCT_NAME") or r.get("PACKAGE_NAME"), r.get("PRICE"), r.get("PROVIDER_CODE"))
        c = cards[(nph, lt)]
        c["doanh_thu"] += int(r.get("COST") or 0)
        c["so_the"] += int(r.get("TOTAL_QTY") or r.get("QUANTITY") or 0)
        if r.get("BILL_ID"):
            c["bills"].add(str(r["BILL_ID"]))
    out = []
    for (nph, lt), c in sorted(cards.items(), key=lambda x: -x[1]["doanh_thu"]):
        row = {"nha_phat_hanh": nph, "loai_the": lt, "doanh_thu": c["doanh_thu"], "so_the": c["so_the"]}
        if kind == "DETAIL":
            row["don_tc"] = len(c["bills"])
        out.append(row)
    rep = {"day": day, "kind": kind, "gen": gen, "file": name, "final": kind == "DETAIL", "cards": out}
    if kind == "DETAIL":
        khach = defaultdict(lambda: [0, 0])          # mã băm -> [tiền đơn 10 thẻ, tiền đơn khác]
        dt10 = don10 = khong_ma = 0
        for b in bills.values():
            is10 = b["qty"] == 10
            dt10 += b["cost"] if is10 else 0
            don10 += 1 if is10 else 0
            if b["cust"]:
                khach[b["cust"]][0 if is10 else 1] += b["cost"]
            elif not is10:
                khong_ma += b["cost"]                # đơn không có mã khách: tính vào khách lẻ
        rep["lo10"] = {"cot_khach": ccol, "dt_10": dt10, "don_10": don10, "khong_ma": khong_ma, "khach": dict(khach), "cot": head}
    return rep


def better(new, old):
    """Bản báo cáo nào dùng cho ngày: DETAIL thắng REPORT; cùng loại thì bản sinh sau thắng."""
    if old is None:
        return True
    if new["final"] != old["final"]:
        return new["final"]
    return new["gen"] > old["gen"]


def add_report(state, rep):
    days = state.setdefault("days", {})
    if better(rep, days.get(rep["day"])):
        days[rep["day"]] = rep
        return True
    return False


def init_base(data, month, cutoff):
    """Chụp nền của tháng từ data.json hiện tại (số notebook chốt đến cutoff). Chỉ gọi khi data.json chưa có số bot của tháng."""
    doc = next((r for r in data["vg_thang"] if r.get("thang") == month), None)
    rows = [r for r in data["vg_the"] if r.get("loai_ky") == "thang" and r.get("ky") == month]
    days = [r for r in data["vg_ngay"] if r.get("ngay", "")[:7] == month and r["ngay"] > cutoff]
    if days:
        raise SystemExit(f"data.json đã có số Vigame sau {cutoff} ({days[0]['ngay']}…): xoá các ngày đó hoặc chọn cutoff khác trước khi chụp nền")
    return {"cutoff": cutoff, "thang": copy.deepcopy(doc), "the_thang": copy.deepcopy(rows)}


def _ddmm(d):
    return f"{d[8:10]}/{d[5:7]}"


def apply(data, state):
    """Ghi các ngày của bot vào data (dict của data.json). Trả về data đã sửa (sửa tại chỗ)."""
    bases = state.get("base", {})
    days = {d: r for d, r in state.get("days", {}).items()
            if not (d[:7] in bases and d <= bases[d[:7]]["cutoff"])}  # ngày đã có số notebook: không đụng
    if not days:
        return data
    months = sorted({d[:7] for d in days})

    # --- từng ngày ---
    data["vg_ngay"] = [r for r in data["vg_ngay"] if r.get("ngay") not in days]
    data["vg_the"] = [r for r in data["vg_the"] if not (r.get("loai_ky") == "ngay" and r.get("ky") in days)]
    for d, rep in sorted(days.items()):
        cs = rep["cards"]
        g = [c for c in cs if c["nha_phat_hanh"] == "GARENA"]
        o = [c for c in cs if c["nha_phat_hanh"] != "GARENA"]
        row = {"ngay": d, "doanh_thu": sum(c["doanh_thu"] for c in cs),
               "dt_garena": sum(c["doanh_thu"] for c in g), "dt_imedia": sum(c["doanh_thu"] for c in o),
               "so_the": sum(c["so_the"] for c in cs), "nguon": "bot " + rep["file"]}
        if rep["final"]:
            row.update(don_tc=sum(c["don_tc"] for c in cs), don_garena=sum(c["don_tc"] for c in g), don_imedia=sum(c["don_tc"] for c in o))
        else:
            row["tam_tinh"] = True
        data["vg_ngay"].append(row)
        for c in cs:
            r = {"ky": d, "loai_ky": "ngay", "nha_phat_hanh": c["nha_phat_hanh"], "loai_the": c["loai_the"], "doanh_thu": c["doanh_thu"], "so_the": c["so_the"]}
            if "don_tc" in c:
                r["don_tc"] = c["don_tc"]
            if not rep["final"]:
                r["tam_tinh"] = True
            data["vg_the"].append(r)
    data["vg_ngay"].sort(key=lambda r: r["ngay"])

    # --- từng tháng: nền + các ngày của bot ---
    for M in months:
        base = bases.get(M) or {"thang": None, "the_thang": []}
        mdays = [days[d] for d in sorted(days) if d[:7] == M]
        agg = {}
        for r in copy.deepcopy(base["the_thang"]):
            agg[r["loai_the"]] = r
        for rep in mdays:
            for c in rep["cards"]:
                r = agg.setdefault(c["loai_the"], {"ky": M, "loai_ky": "thang", "nha_phat_hanh": c["nha_phat_hanh"], "loai_the": c["loai_the"], "doanh_thu": 0, "don_tc": 0})
                r["doanh_thu"] = r.get("doanh_thu", 0) + c["doanh_thu"]
                r["don_tc"] = r.get("don_tc", 0) + c.get("don_tc", 0)
        data["vg_the"] = [r for r in data["vg_the"] if not (r.get("loai_ky") == "thang" and r.get("ky") == M)] + list(agg.values())

        doc = copy.deepcopy(base["thang"]) or {"thang": M}
        for k in ["doanh_thu", "dt_garena", "dt_imedia", "don_garena", "don_imedia"] + [p + f for f in NPH_FIELD.values() for p in ("dt_the_", "don_the_")]:
            doc.setdefault(k, 0)
        for rep in mdays:
            for c in rep["cards"]:
                f = NPH_FIELD.get(c["nha_phat_hanh"])
                doc["doanh_thu"] += c["doanh_thu"]
                doc["dt_garena" if f == "garena" else "dt_imedia"] += c["doanh_thu"]
                if f:
                    doc["dt_the_" + f] += c["doanh_thu"]
                if "don_tc" in c:
                    doc["don_garena" if f == "garena" else "don_imedia"] += c["don_tc"]
                    if f:
                        doc["don_the_" + f] += c["don_tc"]
        doc["den_ngay"] = mdays[-1]["day"]
        if doc.get("don_garena"):
            doc["aov"] = doc["dt_garena"] / doc["don_garena"]
        data["vg_thang"] = [r for r in data["vg_thang"] if r.get("thang") != M] + [doc]
    data["vg_thang"].sort(key=lambda r: r["thang"])

    apply_lo10(data, state)

    # --- dòng "số liệu đến" ---
    last = max(days)
    fin = [d for d in days if days[d]["final"]]
    chot = max(fin) if fin else max(b["cutoff"] for b in bases.values()) if bases else None
    vg = f"Vigame chốt đến {_ddmm(chot)}/{chot[:4]}" if chot else "Vigame"
    if not days[last]["final"]:
        g = days[last]["gen"]
        vg += f", {_ddmm(last)} tạm tính ({g[9:11]}:{g[11:13]})"
    rest = (data.get("_cap_nhat") or "").split(";", 1)
    data["_cap_nhat"] = vg + (";" + rest[1] if len(rest) > 1 else "")
    return data


def apply_lo10(data, state):
    """Ghi vg_khach_lo_ngay cho các ngày chốt (DETAIL) sau mốc lo10_cutoff: tiền đơn 10 thẻ, đơn khác của khách mua 10 thẻ, khách lẻ.
    Các ngày đến mốc là số notebook, không đụng. Khách mua 10 thẻ xác định theo cả tháng (trong các ngày bot đọc)."""
    cut = state.get("lo10_cutoff", "")
    days = {d: r for d, r in state.get("days", {}).items() if d > cut and r.get("final") and r.get("lo10")}
    if not days:
        return
    rows = [r for r in data.get("vg_khach_lo_ngay", []) if r.get("ngay") not in days]
    for M in sorted({d[:7] for d in days}):
        md = {d: r for d, r in days.items() if d[:7] == M}
        lo = {h for r in md.values() for h, v in r["lo10"]["khach"].items() if v[0] > 0}
        for d, r in sorted(md.items()):
            L = r["lo10"]
            tc = sum(c["doanh_thu"] for c in r["cards"])
            b = sum(v[1] for h, v in L["khach"].items() if h in lo)
            rows.append({"ngay": d, "dt_tc": tc, "dt_don_10_the": L["dt_10"], "don_10_the": L["don_10"],
                         "dt_don_khac_khach_10_the": b, "dt_khach_le": tc - L["dt_10"] - b, "nguon": "bot " + r["file"]})
    data["vg_khach_lo_ngay"] = sorted(rows, key=lambda r: r["ngay"])


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def save_json(path, obj):
    import os
    tmp = str(path) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
