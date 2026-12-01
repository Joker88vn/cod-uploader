# -*- coding: utf-8 -*-
"""Đăng video qua giao diện YouTube Studio (dùng Chrome riêng của app).

Dùng cho các kênh quản lý quyền kiểu "quyền trong YouTube Studio" mà API không
chọn được (vd COD Rock Ballad). App mở Chrome với hồ sơ riêng; người dùng đăng
nhập 1 lần, sau đó app tự upload như người bấm tay.
"""
import os
import re
import socket
import subprocess
import time

PORT = 9333


def find_browser():
    cands = []
    for base in (os.environ.get("PROGRAMFILES", r"C:\Program Files"),
                 os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
                 os.environ.get("LOCALAPPDATA", "")):
        if base:
            cands += [os.path.join(base, r"Google\Chrome\Application\chrome.exe"),
                      os.path.join(base, r"Microsoft\Edge\Application\msedge.exe")]
    for c in cands:
        if os.path.exists(c):
            return c
    raise RuntimeError("Không tìm thấy Google Chrome hoặc Microsoft Edge trên máy.")


def port_open(port=PORT):
    s = socket.socket()
    s.settimeout(0.5)
    try:
        s.connect(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def launch_browser(profile_dir, url="https://studio.youtube.com"):
    os.makedirs(profile_dir, exist_ok=True)
    if port_open():
        return False
    exe = find_browser()
    subprocess.Popen([exe, f"--user-data-dir={profile_dir}", f"--remote-debugging-port={PORT}",
                      "--no-first-run", "--no-default-browser-check",
                      "--window-size=1400,950", url])
    for _ in range(60):
        if port_open():
            return True
        time.sleep(0.5)
    raise RuntimeError("Không mở được Chrome để đăng qua Studio.")


def _visible_text(page, sel):
    try:
        return page.locator(sel).first.inner_text(timeout=2000)
    except Exception:
        return ""


def _set_textbox(page, box, text):
    box.click()
    page.keyboard.press("Control+A")
    page.keyboard.press("Delete")
    if text:
        page.keyboard.insert_text(text)


def _click_radio(dialog, name):
    r = dialog.locator(f'tp-yt-paper-radio-button[name="{name}"]')
    if r.count():
        r.first.scroll_into_view_if_needed()
        r.first.click()
        return True
    return False


def _switch_channel(page, ch_name, log):
    log(f"[{ch_name}]   Chuyển sang kênh {ch_name}...")
    page.goto("https://www.youtube.com/channel_switcher", wait_until="domcontentloaded")
    page.wait_for_timeout(3000)
    items = page.locator("ytd-account-item-renderer")
    for i in range(items.count()):
        it = items.nth(i)
        try:
            txt = it.inner_text(timeout=1000)
        except Exception:
            continue
        if ch_name.lower() in txt.lower():
            it.click()
            page.wait_for_timeout(4000)
            return True
    return False


def studio_upload(ch, video_path, title, desc, tags, privacy, thumb_path, made_for_kids,
                  synthetic, profile_dir, log, keep_open=False):
    from playwright.sync_api import sync_playwright
    name = ch["name"]
    cid = ch["channel_id"]
    launched = launch_browser(profile_dir)
    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{PORT}")
        ctx = browser.contexts[0] if browser.contexts else browser.new_context()
        page = ctx.new_page()
        page.set_default_timeout(60000)
        try:
            up_url = f"https://studio.youtube.com/channel/{cid}/videos/upload?d=ud"
            page.goto(up_url, wait_until="domcontentloaded")
            if "accounts.google.com" in page.url:
                raise RuntimeError("Chrome của app chưa đăng nhập YouTube. Bấm 'Đăng nhập Studio' trong app, đăng nhập 1 lần rồi thử lại.")
            dialog = page.locator("ytcp-uploads-dialog")
            picker = page.locator('ytcp-uploads-file-picker input[type="file"], input[name="Filedata"]')
            try:
                picker.first.wait_for(state="attached", timeout=25000)
            except Exception:
                if not _switch_channel(page, name, log):
                    raise RuntimeError(f"Tài khoản trong Chrome của app không có quyền với kênh {name}.")
                page.goto(up_url, wait_until="domcontentloaded")
                picker.first.wait_for(state="attached", timeout=30000)

            log(f"[{name}] Bắt đầu tải lên (Studio): {title} ({os.path.getsize(video_path)/1048576:.1f} MB)")
            picker.first.set_input_files(video_path)
            page.locator("ytcp-uploads-dialog #title-textarea #textbox").wait_for(timeout=120000)
            page.wait_for_timeout(2500)

            _set_textbox(page, dialog.locator("#title-textarea #textbox").first, title[:100])
            _set_textbox(page, dialog.locator("#description-textarea #textbox").first, desc[:5000])

            if thumb_path and os.path.exists(thumb_path):
                try:
                    dialog.locator('input#file-loader, input[type="file"][accept*="image"]').first.set_input_files(thumb_path)
                    page.wait_for_timeout(3000)
                    log(f"[{name}]   Đã đặt ảnh bìa.")
                except Exception as e:
                    log(f"[{name}]   ⚠️ Không đặt được ảnh bìa: {e}")

            _click_radio(dialog, "VIDEO_MADE_FOR_KIDS_MFK" if made_for_kids else "VIDEO_MADE_FOR_KIDS_NOT_MFK")

            more = dialog.locator("#toggle-button")
            if more.count():
                try:
                    t = more.first.inner_text(timeout=2000)
                    if re.search(r"Hiện thêm|Show more", t, re.I):
                        more.first.click()
                        page.wait_for_timeout(1200)
                except Exception:
                    pass

            if synthetic is not None:
                _click_radio(dialog, "VIDEO_HAS_ALTERED_CONTENT_YES" if synthetic else "VIDEO_HAS_ALTERED_CONTENT_NO")

            if tags:
                tin = dialog.locator("ytcp-free-text-chip-bar input").first
                try:
                    tin.scroll_into_view_if_needed()
                    tin.click()
                    page.keyboard.insert_text(",".join(tags) + ",")
                    page.keyboard.press("Enter")
                    page.wait_for_timeout(800)
                    txt = _visible_text(page, "ytcp-uploads-dialog ytcp-free-text-chip-bar")
                    m = re.search(r"(\d+)/500", txt)
                    if m and int(m.group(1)) > 500:
                        log(f"[{name}]   ⚠️ Tag vượt 500 ký tự, xoá bớt tag cuối.")
                        chips = dialog.locator("ytcp-free-text-chip-bar ytcp-chip")
                        while chips.count() and int(re.search(r"(\d+)/500", _visible_text(page, "ytcp-uploads-dialog ytcp-free-text-chip-bar")).group(1)) > 500:
                            chips.last.locator("#delete-icon, ytcp-icon-button").first.click()
                            page.wait_for_timeout(200)
                except Exception as e:
                    log(f"[{name}]   ⚠️ Không điền được tag: {e}")

            for _ in range(3):
                dialog.locator("#next-button").click()
                page.wait_for_timeout(2000)

            vis = {"public": "PUBLIC", "unlisted": "UNLISTED", "private": "PRIVATE"}.get(privacy, "PUBLIC")
            if not _click_radio(dialog, vis):
                raise RuntimeError("Không tìm thấy mục chọn chế độ hiển thị trong Studio.")
            page.wait_for_timeout(800)

            url = None
            try:
                url = dialog.locator('a[href*="youtu.be"], a[href*="youtube.com/shorts"], a[href*="watch?v="]').first.get_attribute("href", timeout=10000)
            except Exception:
                pass

            # chờ tải lên xong rồi mới xuất bản (đóng Chrome giữa chừng sẽ mất video)
            t0, last = time.time(), ""
            while True:
                txt = _visible_text(page, "ytcp-uploads-dialog ytcp-video-upload-progress") or _visible_text(page, "ytcp-uploads-dialog .left-button-area")
                m = re.search(r"(\d+)\s*%", txt)
                pct = int(m.group(1)) if m else None
                uploading = (pct is not None and pct < 100) or (re.search(r"Đang tải lên|Uploading", txt, re.I) and not re.search(r"100\s*%", txt))
                if m and txt != last:
                    log(f"[{name}]   ... {txt.strip()[:60]}")
                    last = txt
                if not uploading:
                    break
                if time.time() - t0 > 3 * 3600:
                    raise RuntimeError("Tải lên quá 3 giờ chưa xong.")
                time.sleep(5)

            dialog.locator("#done-button").click()
            page.wait_for_timeout(3000)
            for _ in range(3):
                anyway = page.locator("ytcp-button, button").filter(has_text=re.compile(r"Vẫn xuất bản|Publish anyway|Vẫn lưu|Save anyway", re.I))
                if anyway.count() and anyway.first.is_visible():
                    anyway.first.click()
                    page.wait_for_timeout(3000)
                    break
                page.wait_for_timeout(1000)

            share = page.locator("ytcp-video-share-dialog")
            try:
                share.wait_for(state="visible", timeout=60000)
                href = share.locator('a[href*="youtu"]').first.get_attribute("href", timeout=5000)
                url = href or url
            except Exception:
                pass
            if not url:
                raise RuntimeError("Đã bấm Xuất bản nhưng không xác nhận được video (kiểm tra lại trong Studio).")
            vid = re.search(r"(?:youtu\.be/|shorts/|v=)([\w-]{11})", url)
            vid = vid.group(1) if vid else ""
            log(f"[{name}] ✅ Xong (Studio): {url}")
            return {"video_id": vid, "url": f"https://youtu.be/{vid}" if vid else url,
                    "title": title, "channel": name, "privacy": privacy, "method": "studio"}
        finally:
            try:
                page.close()
            except Exception:
                pass
            if launched and not keep_open:
                try:
                    s = browser.new_browser_cdp_session()
                    s.send("Browser.close")
                except Exception:
                    pass
