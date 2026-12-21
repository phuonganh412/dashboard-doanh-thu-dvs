"""Bot cập nhật dashboard từ nhóm Telegram có bot Notification_System.

Đọc bằng tài khoản Telegram của người dùng (Telethon), vì bot Telegram không đọc được tin của bot khác.

  .venv/bin/python tg_bot.py setup                  # lần đầu: nhập api_id/api_hash, đăng nhập, tự tìm nhóm có file SHOPEE_B2C_*
  .venv/bin/python tg_bot.py init-base 2026-12 2026-12-08   # nền tháng = số notebook đã nhập tay, chốt đến ngày này
  .venv/bin/python tg_bot.py once [--no-deploy]     # chạy một lượt: đọc tin mới, ghi data.json, deploy nếu số đổi
  .venv/bin/python tg_bot.py run                    # chạy mãi, 15 phút một lượt (để trong một tab Terminal)
  .venv/bin/python tg_bot.py import FILE...         # nạp file Excel có sẵn trên máy (thử / bù dữ liệu)
  .venv/bin/python tg_bot.py status

Quy tắc: REPORT trong ngày -> số tạm tính (bản mới nhất); DETAIL lúc ~8:00 hôm sau -> số chốt của ngày hôm trước.
"""
import asyncio
import contextlib
import getpass
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import core

WINDOWS = os.name == "nt"
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # tiếng Việt trên cửa sổ cmd của Windows

HERE = Path(__file__).resolve().parent
DASH = HERE.parent
DATA = DASH / "vercel" / "data.json"
CONFIG = HERE / "config.json"
STATE = HERE / "state.json"
SESSION = HERE / "telegram"          # Telethon tạo telegram.session (khoá đăng nhập: giữ kín)
INBOX = HERE / "inbox"
LOG = HERE / "bot.log"
NODE18 = Path.home() / ".nvm/versions/node/v18.17.0/bin"

DEFAULTS = {"interval_minutes": 15, "max_deploys_per_day": 80, "keep_detail_files": False,
            # số đang chạy trên web: lấy làm gốc mỗi lượt, để không ghi đè số bảo hiểm nhập tay từ máy khác
            "live_url": "https://dashboard-doanh-thu-dvs.vercel.app/data.json"}


@contextlib.contextmanager
def file_lock(path):
    """Không cho hai lượt chạy cùng lúc (Mac/Linux: fcntl, Windows: msvcrt)."""
    with open(path, "a+") as f:
        if WINDOWS:
            import msvcrt
            f.seek(0)
            while True:
                try:
                    msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
                    break
                except OSError:
                    time.sleep(1)
            try:
                yield
            finally:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX)
            yield


def keep_awake():
    """Windows: xin hệ điều hành không cho máy ngủ khi bot đang chạy (Mac dùng caffeinate trong start.sh)."""
    if WINDOWS:
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)  # ES_CONTINUOUS | ES_SYSTEM_REQUIRED


def log(*a):
    line = core.now_str() + " " + " ".join(str(x) for x in a)
    print(line, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def cfg():
    c = dict(DEFAULTS)
    c.update(core.load_json(CONFIG, {}))
    return c


def private(p):
    try:
        os.chmod(p, 0o600)
    except FileNotFoundError:
        pass


def client(c):
    from telethon import TelegramClient
    return TelegramClient(str(SESSION), int(c["api_id"]), c["api_hash"])


# ---------- setup ----------
async def _setup():
    c = core.load_json(CONFIG, {})
    if not c.get("api_id") or not c.get("api_hash"):
        print("Lấy api_id và api_hash tại https://my.telegram.org -> API development tools (tự tạo, không chia sẻ cho ai).")
        c["api_id"] = int(input("api_id: ").strip())
        c["api_hash"] = getpass.getpass("api_hash (không hiện khi gõ): ").strip()
        core.save_json(CONFIG, c)
        private(CONFIG)
    cl = client(c)
    await cl.start()   # hỏi số điện thoại, mã đăng nhập, mật khẩu 2 lớp (nếu có) ngay trong Terminal
    private(str(SESSION) + ".session")
    me = await cl.get_me()
    print("Đã đăng nhập:", me.first_name)
    print("Đang tìm nhóm có file SHOPEE_B2C_* ...")
    found = []
    async for dlg in cl.iter_dialogs(limit=300):
        n = 0
        async for m in cl.iter_messages(dlg.entity, limit=40):
            if m.file and core.file_info(m.file.name or ""):
                n += 1
        if n:
            found.append((dlg.id, dlg.name, n))
    if not found:
        print("Không thấy nhóm nào có file SHOPEE_B2C_* trong 40 tin gần nhất. Điền tay 'chat_id' vào config.json.")
    else:
        for i, (cid, name, n) in enumerate(found, 1):
            print(f"  {i}. {name}  (id {cid}, {n} file)")
        k = 1 if len(found) == 1 else int(input("Chọn số thứ tự nhóm: ").strip())
        c["chat_id"], c["chat_name"] = found[k - 1][0], found[k - 1][1]
        core.save_json(CONFIG, c)
        private(CONFIG)
        print("Đã lưu nhóm:", c["chat_name"])
    await cl.disconnect()


# ---------- một lượt ----------
def ingest(state, path, name, c):
    if not state.get("salt"):
        state["salt"] = os.urandom(16).hex()   # muối riêng của máy này cho mã băm khách
    rep = core.parse_file(path, name, state["salt"])
    if rep.get("lo10") is not None:
        L = rep["lo10"]
        if not L["cot_khach"]:
            log("  CHÚ Ý: file DETAIL không có cột email/SĐT, khách lẻ tính theo đơn. Các cột:", ", ".join(L["cot"]))
        log(f"  {name}: đơn 10 thẻ {L['don_10']} đơn, {L['dt_10']:,} đ (cột khách: {L['cot_khach'] or 'không có'})")
        L.pop("cot", None)
    took = core.add_report(state, rep)
    tot = sum(x["doanh_thu"] for x in rep["cards"])
    log(f"  {name}: ngày {rep['day']} {'CHỐT' if rep['final'] else 'tạm tính'} {tot:,} đ {'-> dùng' if took else '(bỏ qua, đã có bản tốt hơn)'}")
    if rep["kind"] == "DETAIL" and not c.get("keep_detail_files"):
        Path(path).unlink(missing_ok=True)   # file chi tiết có email/SĐT khách: không giữ lại
    return took


async def fetch(state, c):
    INBOX.mkdir(exist_ok=True)
    os.chmod(INBOX, 0o700)
    cl = client(c)
    await cl.connect()
    if not await cl.is_user_authorized():
        raise SystemExit("Chưa đăng nhập Telegram: chạy  .venv/bin/python tg_bot.py setup")
    ent = await cl.get_entity(int(c["chat_id"]))
    last = int(state.get("last_msg_id") or 0)
    if last:
        msgs = cl.iter_messages(ent, min_id=last, reverse=True)
    else:  # lần đầu: đọc từ ngày sau mốc nền sớm nhất (hoặc 2 ngày gần nhất)
        cut = min((b["cutoff"] for b in state.get("base", {}).values()), default=None)
        start = datetime.fromisoformat(cut) + timedelta(days=1) if cut else datetime.now() - timedelta(days=2)
        msgs = cl.iter_messages(ent, offset_date=start.replace(tzinfo=timezone(timedelta(hours=7))), reverse=True)
    changed = False
    async for m in msgs:
        state["last_msg_id"] = max(int(state.get("last_msg_id") or 0), m.id)
        name = m.file.name if m.file else None
        if not core.file_info(name or ""):
            continue
        path = INBOX / name
        await m.download_media(file=str(path))
        changed |= ingest(state, path, name, c)
    await cl.disconnect()
    return changed


def deploy(state, c):
    today = datetime.now().strftime("%Y-%m-%d")
    n = state.setdefault("deploys", {}).get(today, 0)
    if n >= c["max_deploys_per_day"]:
        log(f"  bỏ qua deploy: đã deploy {n} lần hôm nay (giới hạn {c['max_deploys_per_day']})")
        return False
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    if NODE18.is_dir():   # Mac của người dùng: vercel CLI cần Node >= 18
        env["PATH"] = f"{NODE18}{os.pathsep}{env.get('PATH', '')}"
    vercel = shutil.which("vercel", path=env["PATH"])
    if not vercel:
        log("  DEPLOY LỖI: không thấy lệnh vercel (cài: npm install -g vercel, rồi vercel login)")
        return False
    steps = [([sys.executable, str(DASH / "build_vercel.py")], DASH),
             ([vercel, "deploy", "--prod", "--yes"], DASH / "vercel")]
    for cmd, cwd in steps:
        r = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=900)
        if r.returncode:
            log("  DEPLOY LỖI:", (r.stderr or r.stdout)[-600:])
            return False
    state["deploys"] = {today: n + 1}
    want = core.load_json(DATA, {}).get("_cap_nhat")
    for _ in range(6):   # kiểm tra web đã nhận bản mới; nếu chưa, lượt sau tự deploy lại vì số trên web vẫn khác
        time.sleep(5)
        live = live_data(c) or {}
        if live.get("_cap_nhat") == want:
            log(f"  đã deploy Vercel (lần {n + 1} hôm nay), web đã có số mới")
            return True
    log(f"  deploy xong nhưng web chưa hiện số mới (web: {live.get('_cap_nhat')}); lượt sau thử lại")
    return True


def live_data(c):
    """data.json đang chạy trên web, hoặc None nếu không tải được."""
    try:
        url = f"{c['live_url']}?t={int(time.time())}"
        with urllib.request.urlopen(urllib.request.Request(url, headers={"Cache-Control": "no-cache"}), timeout=20) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception as e:
        log("  không tải được số trên web, dùng data.json trên máy:", repr(e))
        return None


def write_data(state, c):
    """Ghi số bot lên số gốc (ưu tiên số đang chạy trên web). Trả về True nếu kết quả khác số trên web (cần deploy)."""
    canon = lambda d: json.dumps(d, ensure_ascii=False, sort_keys=True)
    live = live_data(c) if c.get("live_url") else None
    base = live if live is not None else core.load_json(DATA, None)
    before = canon(base)
    data = core.apply(json.loads(before), state)
    if canon(data) != canon(core.load_json(DATA, None)):
        core.save_json(DATA, data)
    return canon(data) != before


def once(do_deploy=True, files=None):
    c = cfg()
    with file_lock(HERE / ".lock"):
        state = core.load_json(STATE, {})
        if files:
            for f in files:
                p = Path(f)
                if core.file_info(p.name):
                    ingest(state, p, p.name, dict(c, keep_detail_files=True))   # file người dùng tự đưa: không xoá
                else:
                    log("  bỏ qua (không phải file SHOPEE_B2C_*):", p.name)
        else:
            asyncio.run(fetch(state, c))
        changed = write_data(state, c)
        if changed:
            log("  data.json đổi:", core.load_json(DATA, {}).get("_cap_nhat"))
        if changed and do_deploy:
            deploy(state, c)
        state["lan_chay_cuoi"] = core.now_str()
        core.save_json(STATE, state)
    return changed


def main():
    a = sys.argv[1:]
    cmd = a[0] if a else "status"
    if cmd == "setup":
        asyncio.run(_setup())
    elif cmd == "init-base":
        month, cutoff = a[1], a[2]
        state = core.load_json(STATE, {})
        state.setdefault("base", {})[month] = core.init_base(core.load_json(DATA, None), month, cutoff)
        core.save_json(STATE, state)
        b = state["base"][month]["thang"] or {}
        print(f"Đã chụp nền {month} đến {cutoff}: doanh thu {b.get('doanh_thu', 0):,} đ")
    elif cmd == "once":
        log("== một lượt")
        once("--no-deploy" not in a)
    elif cmd == "import":
        log("== nạp file trên máy")
        once("--no-deploy" not in a, files=[x for x in a[1:] if not x.startswith("--")])
    elif cmd == "run":
        mins = cfg()["interval_minutes"]
        log(f"== chạy liên tục, {mins} phút một lượt (Ctrl+C để dừng)")
        keep_awake()
        while True:
            try:
                once(True)
            except SystemExit as e:
                log("DỪNG:", e)
                raise
            except Exception as e:  # mất mạng, Telegram lỗi tạm thời... -> thử lại lượt sau
                log("LỖI (thử lại lượt sau):", repr(e))
            # Ngủ theo giờ đồng hồ thật: máy ngủ rồi thức dậy (gập Mac) thì chạy bù ngay, không chờ thêm 15 phút
            due = time.time() + mins * 60
            while time.time() < due:
                time.sleep(20)
    elif cmd == "status":
        s, c = core.load_json(STATE, {}), cfg()
        print("Nhóm:", c.get("chat_name") or c.get("chat_id") or "chưa cài (chạy setup)")
        print("Nền:", {m: b["cutoff"] for m, b in s.get("base", {}).items()})
        for d, r in sorted(s.get("days", {}).items())[-7:]:
            print(f"  {d}: {'CHỐT' if r['final'] else 'tạm tính'} {sum(x['doanh_thu'] for x in r['cards']):,} đ  ({r['file']})")
        print("Lần chạy cuối:", s.get("lan_chay_cuoi"))
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
