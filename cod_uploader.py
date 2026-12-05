# -*- coding: utf-8 -*-
"""COD Uploader - tự động đăng video lên YouTube cho nhiều kênh.

Cách dùng:
  watch_root/<KÊNH>/ten-video.mp4  +  ten-video.json   -> app tự đăng
  Kết quả: chuyển vào watch_root/<KÊNH>/_done (hoặc _failed) kèm ten-video.result.json
"""
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
import traceback
from datetime import datetime

APP_NAME = "COD Uploader"
APP_VERSION = "1.3.4"
APPDATA = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), APP_NAME)
CONFIG_PATH = os.path.join(APPDATA, "config.json")
TOKEN_DIR = os.path.join(APPDATA, "tokens")
STUDIO_PROFILE = os.path.join(APPDATA, "studio_chrome")
LOG_PATH = os.path.join(APPDATA, "uploader.log")
SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube",
]
REPO = "Joker88vn/cod-uploader"
BUSY = threading.Event()


def build_number():
    for base in (getattr(sys, "_MEIPASS", ""), os.path.dirname(os.path.abspath(__file__))):
        p = os.path.join(base, "build.txt")
        if base and os.path.exists(p):
            try:
                return int(open(p).read().strip())
            except Exception:
                pass
    return 0


def kill_other_instances():
    """Tắt các bản COD Uploader cũ đang chạy (trừ chính mình)."""
    if os.name != "nt" or not getattr(sys, "frozen", False):
        return
    me, parent = os.getpid(), os.getppid()
    name = os.path.basename(sys.executable)
    subprocess.run(["taskkill", "/F", "/IM", name, "/FI", f"PID ne {me}", "/FI", f"PID ne {parent}"],
                   capture_output=True, creationflags=0x08000000)
    time.sleep(1.5)


def check_update(log, force=False):
    """Tự cập nhật từ GitHub Releases khi có bản mới và app đang rảnh."""
    import urllib.request
    if not getattr(sys, "frozen", False):
        return
    try:
        req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/releases/latest",
                                     headers={"User-Agent": "COD-Uploader"})
        rel = json.load(urllib.request.urlopen(req, timeout=20))
        latest = int(rel["tag_name"].rsplit(".", 1)[-1])
        if latest <= build_number():
            return
        if BUSY.is_set():
            return
        url = next(a["browser_download_url"] for a in rel["assets"] if a["name"].lower().endswith(".exe"))
        exe = sys.executable
        new = exe + ".new"
        log(f"⬇️ Có bản mới (build {latest}), đang tải về...")
        urllib.request.urlretrieve(url, new)
        if os.path.getsize(new) < 5_000_000:
            raise RuntimeError("File tải về không hợp lệ")
        bat = os.path.join(os.environ.get("TEMP", APPDATA), "cod_uploader_update.bat")
        with open(bat, "w", encoding="utf-8") as f:
            f.write(f'@echo off\r\ntimeout /t 3 /nobreak >nul\r\n'
                    f'taskkill /F /PID {os.getpid()} >nul 2>&1\r\ntaskkill /F /PID {os.getppid()} >nul 2>&1\r\n'
                    f'timeout /t 2 /nobreak >nul\r\n'
                    f'move /Y "{new}" "{exe}" >nul\r\nstart "" "{exe}"\r\ndel "%~f0"\r\n')
        log("🔄 Cập nhật xong, app sẽ tự khởi động lại.")
        # bản exe mới phải chạy như một tiến trình độc lập: bỏ biến môi trường PyInstaller của bản cũ
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("_MEI", "_PYI"))}
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
        subprocess.Popen(["cmd", "/c", bat], creationflags=0x08000000 | 0x00000008, env=env)
        time.sleep(1)
        os._exit(0)
    except Exception as e:
        log(f"⚠️ Kiểm tra cập nhật lỗi: {e}")


VIDEO_EXTS = (".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v")

DEFAULT_CONFIG = {
    "watch_root": r"G:\My Drive\05_CA NHAN\Am nhac\_COD_Upload",
    "client_secret": os.path.join(APPDATA, "client_secret.json"),
    "poll_seconds": 20,
    "auto_start_watch": True,
    "channels": {
        "PhuongNhiBolero": {
            "name": "Phương Nhi Bolero",
            "channel_id": "UCyHVtwi90NcrZR5Fg5vA1MQ",
            "privacy": "public",
            "category_id": "10",
            "language": "vi",
            "made_for_kids": False,
            "synthetic_media": True,
            "playlist_id": "",
            "default_tags": [
                "Phương Nhi Bolero", "Phuong Nhi Bolero", "bolero", "bolero trữ tình",
                "nhạc bolero", "nhạc vàng", "nhạc vàng xưa", "nhạc trữ tình", "nhạc xưa",
                "tình ca bolero", "bolero nữ", "Vietnamese bolero"
            ],
            "description_footer": "🔔 Đăng ký kênh Phương Nhi Bolero để nghe thêm những tình khúc Bolero, Nhạc Vàng trữ tình mỗi tuần.\n⚠️ Giọng hát và hình ảnh trong video được tạo bằng AI.\n#PhuongNhiBolero #Bolero #NhacVang"
        },
        "CODRockBallad": {
            "name": "COD Rock Ballad",
            "channel_id": "UCdiPsNr0nPRsiYSp9JWdtAw",
            "method": "studio",
            "privacy": "public",
            "category_id": "10",
            "language": "vi",
            "made_for_kids": False,
            "synthetic_media": True,
            "playlist_id": "",
            "default_tags": [
                "COD Rock Ballad", "rock ballad", "rock ballad Việt", "nhạc rock ballad",
                "rock ballad cover", "nhạc xưa rock ballad", "Vietnamese rock ballad"
            ],
            "description_footer": "🔔 Đăng ký COD Rock Ballad để nghe thêm những ca khúc xưa phiên bản Rock Ballad mỗi tuần.\n⚠️ Bản phối và giọng hát được tạo bằng AI.\n#CODRockBallad #RockBallad"
        }
    }
}


# ----------------------------------------------------------------- utilities
def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def load_config():
    os.makedirs(APPDATA, exist_ok=True)
    os.makedirs(TOKEN_DIR, exist_ok=True)
    if not os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_CONFIG, f, ensure_ascii=False, indent=2)
    with open(CONFIG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)
    for k, v in DEFAULT_CONFIG.items():
        cfg.setdefault(k, v)
    changed = False
    for key, dch in DEFAULT_CONFIG["channels"].items():
        ch = cfg["channels"].setdefault(key, dict(dch))
        for k, v in dch.items():
            if k not in ch:
                ch[k] = v
                changed = True
    if changed:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
    return cfg


def tags_len(tags):
    # YouTube tính dấu phẩy giữa các thẻ và thêm 2 ký tự ngoặc cho thẻ có dấu cách
    return sum(len(t) + (2 if " " in t else 0) for t in tags) + max(0, len(tags) - 1)


def merge_tags(job_tags, default_tags, limit=490):
    out, seen = [], set()
    for t in list(job_tags or []) + list(default_tags or []):
        t = str(t).strip().replace(",", " ")
        if not t or t.lower() in seen or len(t) > 100:
            continue
        if tags_len(out + [t]) > limit:
            continue
        seen.add(t.lower())
        out.append(t)
    return out


# ----------------------------------------------------------------- youtube
def token_path(key):
    return os.path.join(TOKEN_DIR, f"{key}.json")


def get_credentials(key, cfg, interactive=False):
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    creds = None
    tp = token_path(key)
    if os.path.exists(tp):
        creds = Credentials.from_authorized_user_file(tp, SCOPES)
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except Exception:
            creds = None
    if (not creds or not creds.valid) and interactive:
        from google_auth_oauthlib.flow import InstalledAppFlow
        cs = cfg["client_secret"]
        if not os.path.exists(cs):
            raise RuntimeError(f"Chưa có file client_secret.json tại:\n{cs}")
        flow = InstalledAppFlow.from_client_secrets_file(cs, SCOPES)
        creds = flow.run_local_server(port=0, prompt="consent select_account",
                                      authorization_prompt_message="",
                                      success_message="Đã kết nối kênh. Bạn có thể đóng tab này.")
    if creds and creds.valid:
        with open(tp, "w", encoding="utf-8") as f:
            f.write(creds.to_json())
        return creds
    return None


def youtube_for(key, cfg, interactive=False):
    from googleapiclient.discovery import build
    creds = get_credentials(key, cfg, interactive)
    if not creds:
        return None
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def channel_info(yt):
    r = yt.channels().list(part="snippet", mine=True).execute()
    items = r.get("items", [])
    if not items:
        return None, None
    return items[0]["id"], items[0]["snippet"]["title"]


def build_meta(ch, video_path, job):
    title = str(job.get("title") or os.path.splitext(os.path.basename(video_path))[0])[:100]
    desc = str(job.get("description", "")).strip()
    footer = ch.get("description_footer", "")
    if footer and job.get("append_footer", True) and footer.strip() not in desc:
        desc = (desc + "\n\n" + footer).strip()
    desc = desc.replace("<", "‹").replace(">", "›")[:5000]
    tags = merge_tags(job.get("tags"), ch.get("default_tags") if job.get("use_default_tags", True) else [])
    return title, desc, tags


def upload_job(key, ch, cfg, video_path, job, log):
    if ch.get("method") == "studio":
        from studio_upload import studio_upload
        title, desc, tags = build_meta(ch, video_path, job)
        thumb = job.get("thumbnail")
        tpath = (thumb if os.path.isabs(thumb) else os.path.join(os.path.dirname(video_path), thumb)) if thumb else None
        res = studio_upload(ch, video_path, title, desc, tags, job.get("privacy", ch.get("privacy", "public")),
                            tpath, bool(job.get("made_for_kids", ch.get("made_for_kids", False))),
                            job.get("synthetic_media", ch.get("synthetic_media", True)), STUDIO_PROFILE, log,
                            debug_dir=os.path.join(os.path.dirname(job.get("_job_path") or video_path), "_failed"),
                            publish_at=job.get("publish_at"))
        res.update({"uploaded_at": now(), "warnings": []})
        return res
    from googleapiclient.http import MediaFileUpload
    from googleapiclient.errors import HttpError
    yt = youtube_for(key, cfg)
    if yt is None:
        raise RuntimeError("Kênh chưa được kết nối (bấm 'Kết nối' trong app).")
    cid, ctitle = channel_info(yt)
    if ch.get("channel_id") and cid != ch["channel_id"]:
        raise RuntimeError(f"Tài khoản đang kết nối là kênh '{ctitle}' ({cid}), không phải {ch['name']}. Hãy kết nối lại đúng kênh.")

    title = str(job.get("title") or os.path.splitext(os.path.basename(video_path))[0])[:100]
    desc = str(job.get("description", "")).strip()
    footer = ch.get("description_footer", "")
    if footer and job.get("append_footer", True) and footer.strip() not in desc:
        desc = (desc + "\n\n" + footer).strip()
    desc = desc.replace("<", "‹").replace(">", "›")[:5000]
    tags = merge_tags(job.get("tags"), ch.get("default_tags") if job.get("use_default_tags", True) else [])
    privacy = job.get("privacy", ch.get("privacy", "public"))
    status = {
        "privacyStatus": privacy,
        "selfDeclaredMadeForKids": bool(job.get("made_for_kids", ch.get("made_for_kids", False))),
        "containsSyntheticMedia": bool(job.get("synthetic_media", ch.get("synthetic_media", True))),
        "embeddable": True,
    }
    if job.get("publish_at"):
        status["privacyStatus"] = "private"
        status["publishAt"] = job["publish_at"]
    lang = job.get("language", ch.get("language", "vi"))
    body = {
        "snippet": {
            "title": title,
            "description": desc,
            "tags": tags,
            "categoryId": str(job.get("category_id", ch.get("category_id", "10"))),
            "defaultLanguage": lang,
            "defaultAudioLanguage": lang,
        },
        "status": status,
    }
    size_mb = os.path.getsize(video_path) / 1048576
    log(f"[{ch['name']}] Bắt đầu tải lên: {title} ({size_mb:.1f} MB)")
    media = MediaFileUpload(video_path, chunksize=8 * 1024 * 1024, resumable=True)
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp, retries, last = None, 0, -1
    while resp is None:
        try:
            st, resp = req.next_chunk()
            if st:
                p = int(st.progress() * 100)
                if p // 10 != last // 10:
                    log(f"[{ch['name']}]   ... {p}%")
                    last = p
        except HttpError as e:
            if e.resp.status in (500, 502, 503, 504) and retries < 8:
                retries += 1
                time.sleep(2 ** retries)
                continue
            raise
        except (ConnectionError, TimeoutError, OSError):
            if retries < 8:
                retries += 1
                time.sleep(2 ** retries)
                continue
            raise
    vid = resp["id"]
    result = {"video_id": vid, "url": f"https://youtu.be/{vid}", "title": title,
              "channel": ctitle, "privacy": status["privacyStatus"],
              "publish_at": status.get("publishAt"), "uploaded_at": now(), "warnings": []}

    thumb = job.get("thumbnail")
    if thumb:
        tpath = thumb if os.path.isabs(thumb) else os.path.join(os.path.dirname(video_path), thumb)
        if os.path.exists(tpath):
            try:
                yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(tpath)).execute()
                log(f"[{ch['name']}]   Đã đặt ảnh bìa.")
                result["thumbnail_file"] = tpath
            except Exception as e:
                result["warnings"].append(f"Ảnh bìa lỗi: {e}")
        else:
            result["warnings"].append(f"Không thấy ảnh bìa: {tpath}")

    pl = job.get("playlist_id", ch.get("playlist_id"))
    if pl:
        try:
            yt.playlistItems().insert(part="snippet", body={"snippet": {
                "playlistId": pl, "resourceId": {"kind": "youtube#video", "videoId": vid}}}).execute()
        except Exception as e:
            result["warnings"].append(f"Thêm vào playlist lỗi: {e}")

    try:
        s = yt.videos().list(part="status", id=vid).execute()["items"][0]["status"]
        result["status_after_upload"] = s
    except Exception:
        pass
    log(f"[{ch['name']}] ✅ Xong: {result['url']}")
    return result


# ----------------------------------------------------------------- watcher
class Watcher(threading.Thread):
    def __init__(self, cfg, log):
        super().__init__(daemon=True)
        self.cfg, self.log = cfg, log
        self.stop_evt = threading.Event()
        self.sizes = {}

    def ensure_dirs(self):
        root = self.cfg["watch_root"]
        for key in self.cfg["channels"]:
            for sub in ("", "_done", "_failed"):
                os.makedirs(os.path.join(root, key, sub), exist_ok=True)
        readme = os.path.join(root, "HUONG_DAN.txt")
        if not os.path.exists(readme):
            with open(readme, "w", encoding="utf-8") as f:
                f.write(JOB_HELP)

    def stable(self, path):
        try:
            st = os.stat(path)
        except OSError:
            return False
        sig = (st.st_size, st.st_mtime)
        prev = self.sizes.get(path)
        self.sizes[path] = sig
        return prev == sig and st.st_size > 0

    def write_status(self, entry):
        p = os.path.join(self.cfg["watch_root"], "_status.json")
        try:
            data = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else []
        except Exception:
            data = []
        data.append(entry)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(data[-200:], f, ensure_ascii=False, indent=2)

    def find_jobs(self, folder):
        jobs = []
        for name in sorted(os.listdir(folder)):
            if not name.lower().endswith(".json") or name.lower().endswith(".result.json"):
                continue
            jpath = os.path.join(folder, name)
            try:
                job = json.load(open(jpath, encoding="utf-8-sig"))
            except Exception:
                continue  # có thể đang ghi dở
            stem = os.path.splitext(name)[0]
            vname = job.get("video")
            if not vname:
                for ext in VIDEO_EXTS:
                    if os.path.exists(os.path.join(folder, stem + ext)):
                        vname = stem + ext
                        break
            if vname and os.path.exists(os.path.join(folder, vname)):
                jobs.append((jpath, os.path.join(folder, vname), job))
        return jobs

    def move_all(self, dest, *paths):
        os.makedirs(dest, exist_ok=True)
        for p in paths:
            if p and os.path.exists(p):
                tgt = os.path.join(dest, os.path.basename(p))
                if os.path.exists(tgt):
                    base, ext = os.path.splitext(tgt)
                    tgt = f"{base}_{int(time.time())}{ext}"
                shutil.move(p, tgt)

    def run(self):
        try:
            self.ensure_dirs()
        except Exception as e:
            self.log(f"⚠️ Không tạo được thư mục theo dõi: {e}")
        self.log(f"Đang theo dõi: {self.cfg['watch_root']}")
        while not self.stop_evt.is_set():
            for key, ch in self.cfg["channels"].items():
                folder = os.path.join(self.cfg["watch_root"], key)
                if not os.path.isdir(folder):
                    continue
                for jpath, vpath, job in self.find_jobs(folder):
                    if self.stop_evt.is_set():
                        break
                    if not (self.stable(vpath) and self.stable(jpath)):
                        continue
                    stem = os.path.splitext(os.path.basename(jpath))[0]
                    job["_job_path"] = jpath
                    # video/ảnh bìa nằm ngoài thư mục theo dõi (đường dẫn tuyệt đối) thì để nguyên chỗ cũ
                    mv_v = vpath if os.path.normcase(os.path.dirname(os.path.abspath(vpath))) == os.path.normcase(os.path.abspath(folder)) else None
                    thumb = job.get("thumbnail")
                    tpath = os.path.join(folder, thumb) if thumb and not os.path.isabs(thumb) else None
                    BUSY.set()
                    try:
                        res = upload_job(key, ch, self.cfg, vpath, job, self.log)
                        res.update({"ok": True, "job": stem, "channel_key": key})
                        rpath = os.path.join(folder, stem + ".result.json")
                        json.dump(res, open(rpath, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
                        self.move_all(os.path.join(folder, "_done"), mv_v, jpath, rpath, tpath)
                        self.write_status(res)
                    except Exception as e:
                        err = {"ok": False, "job": stem, "channel_key": key, "error": str(e),
                               "trace": traceback.format_exc()[-1500:], "time": now()}
                        self.log(f"[{ch['name']}] ❌ Lỗi '{stem}': {e}")
                        rpath = os.path.join(folder, stem + ".result.json")
                        json.dump(err, open(rpath, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
                        self.move_all(os.path.join(folder, "_failed"), mv_v, jpath, rpath, tpath)
                        self.write_status(err)
                    finally:
                        BUSY.clear()
            self.stop_evt.wait(self.cfg.get("poll_seconds", 20))
        self.log("Đã dừng theo dõi.")


JOB_HELP = """COD UPLOADER - CÁCH ĐĂNG VIDEO
================================
Bỏ vào thư mục của kênh (vd: PhuongNhiBolero\\ hoặc CODRockBallad\\) 2 file cùng tên:
  ten-bai.mp4
  ten-bai.json
(tuỳ chọn) ảnh bìa: ten-bai.jpg  -> khai báo trong json "thumbnail"

Nội dung ten-bai.json (chỉ cần "title", còn lại tuỳ chọn):
{
  "title": "HAI MÙA NOEL – Phương Nhi Bolero | Sáng tác: Đài Phương Trang",
  "description": "Mô tả video...",
  "tags": ["hai mùa noel", "đài phương trang"],
  "thumbnail": "ten-bai.jpg",
  "privacy": "public",                 (public / unlisted / private)
  "publish_at": "2026-12-24T19:00:00+07:00",   (hẹn giờ - bỏ trống để đăng ngay)
  "playlist_id": "",
  "use_default_tags": true,            (gộp tag mặc định của kênh)
  "append_footer": true                (thêm đoạn chân mô tả của kênh)
}

App kiểm tra mỗi 20 giây. Đăng xong -> chuyển vào _done\\ kèm ten-bai.result.json (có link).
Lỗi -> chuyển vào _failed\\ kèm lý do.
"""


# ----------------------------------------------------------------- startup
def startup_bat_path():
    return os.path.join(os.environ.get("APPDATA", ""), r"Microsoft\Windows\Start Menu\Programs\Startup",
                        "COD Uploader.bat")


def set_autostart(on):
    p = startup_bat_path()
    if on:
        exe = sys.executable if getattr(sys, "frozen", False) else f'"{sys.executable}" "{os.path.abspath(__file__)}"'
        with open(p, "w", encoding="utf-8") as f:
            f.write(f'@echo off\nstart "" "{exe}" --minimized\n' if getattr(sys, "frozen", False)
                    else f'@echo off\nstart "" {exe} --minimized\n')
    elif os.path.exists(p):
        os.remove(p)


# ----------------------------------------------------------------- GUI
def single_instance():
    import socket as _s
    global _LOCK_SOCK
    _LOCK_SOCK = _s.socket(_s.AF_INET, _s.SOCK_STREAM)
    try:
        _LOCK_SOCK.bind(("127.0.0.1", 9334))
        return True
    except OSError:
        return False


def run_gui():
    import tkinter as tk
    kill_other_instances()
    if not single_instance():
        from tkinter import messagebox
        r = tk.Tk(); r.withdraw()
        messagebox.showinfo(APP_NAME, "COD Uploader đang chạy rồi (xem trên thanh tác vụ).")
        return
    from tkinter import ttk, messagebox, filedialog

    cfg = load_config()
    q = queue.Queue()

    def log(msg):
        line = f"{now()}  {msg}"
        q.put(line)
        try:
            with open(LOG_PATH, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except Exception:
            pass

    root = tk.Tk()
    root.title(f"{APP_NAME} {APP_VERSION} (build {build_number()})")
    root.geometry("820x560")
    root.configure(bg="#14161c")
    style = ttk.Style()
    try:
        style.theme_use("clam")
    except Exception:
        pass
    style.configure("TFrame", background="#14161c")
    style.configure("TLabel", background="#14161c", foreground="#e8e8e8", font=("Segoe UI", 10))
    style.configure("H.TLabel", font=("Segoe UI Semibold", 14), foreground="#ffcc66")
    style.configure("TButton", font=("Segoe UI", 10), padding=6)

    top = ttk.Frame(root, padding=12)
    top.pack(fill="x")
    ttk.Label(top, text="COD Uploader – tự động đăng YouTube", style="H.TLabel").pack(anchor="w")
    ttk.Label(top, text="Thư mục theo dõi: " + cfg["watch_root"]).pack(anchor="w", pady=(4, 0))

    chf = ttk.Frame(root, padding=(12, 4))
    chf.pack(fill="x")
    status_vars = {}

    def refresh_channel(key):
        if cfg["channels"][key].get("method") == "studio":
            ok = os.path.isdir(os.path.join(STUDIO_PROFILE, "Default"))
            status_vars[key].set("🌐 Đăng qua Studio" + (" – ✅ đã kết nối (hồ sơ Chrome)" if ok else " – bấm Kết nối để đăng nhập"))
            return
        def work():
            try:
                yt = youtube_for(key, cfg)
                if yt is None:
                    status_vars[key].set("❌ Chưa kết nối")
                    return
                cid, title = channel_info(yt)
                ok = (not cfg["channels"][key].get("channel_id")) or cid == cfg["channels"][key]["channel_id"]
                status_vars[key].set(("✅ " if ok else "⚠️ Sai kênh: ") + f"{title}")
            except Exception as e:
                status_vars[key].set(f"⚠️ {e}"[:80])
        threading.Thread(target=work, daemon=True).start()

    def connect(key):
        if cfg["channels"][key].get("method") == "studio":
            def w2():
                try:
                    from studio_upload import launch_browser
                    launch_browser(STUDIO_PROFILE, "https://studio.youtube.com")
                    log("Đã mở Chrome của app. Đăng nhập tài khoản quản lý kênh " + cfg["channels"][key]["name"] + " rồi đóng cửa sổ Chrome đó (chỉ làm 1 lần).")
                except Exception as e:
                    log(f"❌ {e}")
                refresh_channel(key)
            threading.Thread(target=w2, daemon=True).start()
            return
        def work():
            try:
                log(f"Mở trình duyệt để đăng nhập kênh {cfg['channels'][key]['name']}... (chọn đúng kênh)")
                yt = youtube_for(key, cfg, interactive=True)
                cid, title = channel_info(yt)
                want = cfg["channels"][key].get("channel_id")
                if want and cid != want:
                    log(f"⚠️ Bạn vừa chọn kênh '{title}', không phải {cfg['channels'][key]['name']}. Bấm Kết nối lại và chọn đúng kênh.")
                    os.remove(token_path(key))
                else:
                    log(f"✅ Đã kết nối {title}")
            except Exception as e:
                log(f"❌ Kết nối lỗi: {e}")
            refresh_channel(key)
        threading.Thread(target=work, daemon=True).start()

    for i, (key, ch) in enumerate(cfg["channels"].items()):
        ttk.Label(chf, text=ch["name"], width=22).grid(row=i, column=0, sticky="w", pady=3)
        v = tk.StringVar(value="…")
        status_vars[key] = v
        ttk.Label(chf, textvariable=v, width=48).grid(row=i, column=1, sticky="w")
        ttk.Button(chf, text="Kết nối", command=lambda k=key: connect(k)).grid(row=i, column=2, padx=4)
        refresh_channel(key)

    btns = ttk.Frame(root, padding=(12, 6))
    btns.pack(fill="x")
    state = {"watcher": None}

    def start():
        if state["watcher"] and state["watcher"].is_alive():
            return
        state["watcher"] = Watcher(cfg, log)
        state["watcher"].start()
        run_btn.configure(text="⏸ Dừng theo dõi")

    def stop():
        if state["watcher"]:
            state["watcher"].stop_evt.set()
        run_btn.configure(text="▶ Bắt đầu theo dõi")

    def toggle():
        stop() if (state["watcher"] and state["watcher"].is_alive() and not state["watcher"].stop_evt.is_set()) else start()

    def pick_secret():
        p = filedialog.askopenfilename(title="Chọn file client_secret.json", filetypes=[("JSON", "*.json")])
        if p:
            shutil.copy(p, cfg["client_secret"])
            log("Đã lưu client_secret.json")

    def open_folder():
        os.makedirs(cfg["watch_root"], exist_ok=True)
        os.startfile(cfg["watch_root"])

    def open_config():
        os.startfile(CONFIG_PATH)

    auto_var = tk.BooleanVar(value=os.path.exists(startup_bat_path()))

    run_btn = ttk.Button(btns, text="▶ Bắt đầu theo dõi", command=toggle)
    run_btn.pack(side="left")
    ttk.Button(btns, text="Chọn client_secret.json", command=pick_secret).pack(side="left", padx=6)
    ttk.Button(btns, text="Mở thư mục đăng", command=open_folder).pack(side="left")
    ttk.Button(btns, text="Sửa cấu hình kênh", command=open_config).pack(side="left", padx=6)
    tk.Checkbutton(btns, text="Chạy cùng Windows", variable=auto_var, bg="#14161c", fg="#e8e8e8",
                   selectcolor="#14161c", activebackground="#14161c",
                   command=lambda: set_autostart(auto_var.get())).pack(side="left", padx=6)

    txt = tk.Text(root, bg="#0d0f13", fg="#cfe3ff", font=("Consolas", 10), relief="flat")
    txt.pack(fill="both", expand=True, padx=12, pady=(4, 12))

    def pump():
        while not q.empty():
            txt.insert("end", q.get() + "\n")
            txt.see("end")
        root.after(400, pump)
    pump()

    if not os.path.exists(cfg["client_secret"]):
        log("👉 Bước 1: bấm 'Chọn client_secret.json' (file tải từ Google Cloud).")
    log("👉 Bấm 'Kết nối' cho từng kênh để đăng nhập (chỉ làm 1 lần).")
    if cfg.get("auto_start_watch", True):
        start()

    def updater():
        time.sleep(30)
        while True:
            check_update(log)
            time.sleep(1800)
    threading.Thread(target=updater, daemon=True).start()
    if "--minimized" in sys.argv:
        root.iconify()
    root.mainloop()


# ----------------------------------------------------------------- CLI
def cli():
    """Chạy không giao diện (cửa sổ dòng lệnh)."""
    cfg = load_config()
    w = Watcher(cfg, lambda m: print(f"{now()}  {m}", flush=True))
    w.start()
    try:
        while w.is_alive():
            time.sleep(1)
    except KeyboardInterrupt:
        w.stop_evt.set()


if __name__ == "__main__":
    if "--cli" in sys.argv:
        cli()
    else:
        run_gui()
