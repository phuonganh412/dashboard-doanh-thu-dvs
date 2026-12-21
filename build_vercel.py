"""Dựng bản web độc lập của dashboard để đưa lên Vercel.

    python3 build_vercel.py            # dùng vercel/data.json hiện có
    python3 build_vercel.py data.json  # thay số liệu bằng file JSON khác (cùng cấu trúc)

Đầu vào:  index.html (trang của artifact "Doanh thu Dịch vụ số", bản sao mới nhất)
Đầu ra:   vercel/index.html = trang + bộ chạy thay cho runtime của artifact (dash.calc / dash.data / dash.draw / dash.onData),
          đọc số từ vercel/data.json, tự tải lại số mỗi 5 phút.
data.json: {"_cap_nhat": "...", "vg_ngay": [...], "vg_the": [...], "vg_thang": [...], "vg_khach": [...], "bh_ngay": [...], "ke_hoach": [...]}
           mỗi khóa là một bộ dữ liệu của dashboard, mỗi phần tử là một dòng (như kho dữ liệu của artifact).
"""
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "vercel"

RUNTIME = r"""<script>
/* Bộ chạy tối giản thay cho runtime của artifact Dashboard: cùng các hàm trang dùng (calc, data, draw, onData). */
window.dash = (() => {
  let D = {}, ok = false, err = null;
  const C = {}, W = [], O = [], memo = {};
  const data = (id) => {
    if (err) return { status: 'error', data: [], message: err };
    if (!ok) return { status: 'loading', data: [] };
    if (D[id]) return { status: 'ok', data: D[id] };
    const c = C[id];
    if (c) { if (!(id in memo)) memo[id] = c.fn(...c.inputs.map((i) => data(i).data)); return { status: 'ok', data: memo[id] }; }
    return { status: 'missing', data: [] };
  };
  const run = () => {
    O.forEach((f) => { try { f(); } catch (e) { console.error(e); } });
    W.forEach(([n, f]) => document.querySelectorAll('[data-draw="' + n + '"]').forEach((el) => {
      if (el.closest('[hidden]')) return;
      try { if (typeof f === 'function') f(el); else { if (!el.__m) el.__m = { v: f.mount(el) }; f.update && f.update(el, el.__m.v); } } catch (e) { console.error(n, e); }
    }));
  };
  const load = async () => {
    try {
      const r = await fetch('data.json?t=' + Date.now(), { cache: 'no-store' });
      if (!r.ok) throw new Error('HTTP ' + r.status);
      D = await r.json(); ok = true; err = null;
      Object.keys(memo).forEach((k) => delete memo[k]);
    } catch (e) { if (!ok) err = 'Không tải được số liệu: ' + e.message; console.error(e); }
    run();
  };
  let rz; addEventListener('resize', () => { clearTimeout(rz); rz = setTimeout(run, 200); });
  addEventListener('DOMContentLoaded', () => { run(); load(); setInterval(load, 5 * 60 * 1000); });
  return { calc: (id, o) => { C[id] = o; }, data, onData: (f) => O.push(f), draw: (n, f) => W.push([n, f]),
    params: () => ({}), setParams() {}, resetParams() {}, setLink() {}, refresh() { load(); }, colors: ['#2f7df6', '#27c2f0', '#8b8ff8', '#f2b33d'] };
})();
</script>"""

HEAD = """<!DOCTYPE html>
<html lang="vi"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<meta name="robots" content="noindex,nofollow">
<title>Doanh thu Dịch vụ số</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap">
<script src="https://cdnjs.cloudflare.com/ajax/libs/d3/7.9.0/d3.min.js"></script>
<style>
:root { --font-anthropic-sans: "Inter", "Segoe UI", Roboto, Arial, sans-serif; --cds-ease-out: cubic-bezier(.2,.8,.2,1); color-scheme: dark }
html, body { margin: 0; background: #060b16 }
[hidden] { display: none !important }
</style>
""" + RUNTIME + """
</head><body><div id="dash-root">
"""
TAIL = "\n</div></body></html>\n"


def main():
    page = (HERE / "index.html").read_text(encoding="utf-8")
    OUT.mkdir(exist_ok=True)
    (OUT / "index.html").write_text(HEAD + page + TAIL, encoding="utf-8")
    if len(sys.argv) > 1:
        src = Path(sys.argv[1])
        json.loads(src.read_text(encoding="utf-8"))  # phải là JSON hợp lệ
        shutil.copyfile(src, OUT / "data.json")
    d = json.loads((OUT / "data.json").read_text(encoding="utf-8"))
    print("vercel/index.html", len(HEAD + page + TAIL), "byte · data.json:", {k: len(v) for k, v in d.items() if isinstance(v, list)}, "· cập nhật", d.get("_cap_nhat"))


if __name__ == "__main__":
    main()
