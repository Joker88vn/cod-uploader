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

# Bước "Mức độ phù hợp để chạy quảng cáo" (kênh bật kiếm tiền): phải tick
# "Không chứa nội dung nào ở trên" + "Gửi thông tin đánh giá" thì nút Tiếp mới bấm được.
ADVANCE_JS = r"""async () => {
  const S = ms => new Promise(r => setTimeout(r, ms));
  const d = document.querySelector('ytcp-uploads-dialog');
  const out = [];
  const q = d && d.querySelector('ytpp-self-certification-questionnaire');
  if (q && q.offsetParent !== null) {
    const cb = q.querySelector('ytcp-checkbox-lit #checkbox, ytcp-checkbox-lit [role="checkbox"]');
    if (cb && cb.getAttribute('aria-checked') !== 'true') { cb.click(); await S(800); out.push('ads:none'); }
    const sb = d.querySelector('#submit-questionnaire-button');
    if (sb && sb.getAttribute('aria-disabled') !== 'true' && !sb.hasAttribute('disabled')) {
      (sb.querySelector('button') || sb).click(); await S(2500); out.push('ads:submit');
    }
  }
  const nb = d && d.querySelector('#next-button');
  if (nb) { nb.click(); out.push('next'); }
  return out.join(',');
}"""

FILL_JS = r"""async (a) => {
  const S = ms => new Promise(r => setTimeout(r, ms));
  const d = document.querySelector('ytcp-uploads-dialog');
  const boxes = [...d.querySelectorAll('#textbox[contenteditable="true"]')];
  const setText = (el, t) => { el.focus(); document.execCommand('selectAll'); document.execCommand('insertText', false, t); el.dispatchEvent(new Event('input', {bubbles: true})); };
  setText(boxes[0], a.title); await S(300); setText(boxes[1], a.desc); await S(300);
  const kid = d.querySelector('tp-yt-paper-radio-button[name="' + (a.kids ? 'VIDEO_MADE_FOR_KIDS_MFK' : 'VIDEO_MADE_FOR_KIDS_NOT_MFK') + '"]'); kid && kid.click();
  const more = d.querySelector('#toggle-button'); if (more && /Hiện thêm|Show more/i.test(more.innerText)) more.click();
  await S(1200);
  if (a.synthetic !== null && a.synthetic !== undefined) {
    const ai = d.querySelector('tp-yt-paper-radio-button[name="' + (a.synthetic ? 'VIDEO_HAS_ALTERED_CONTENT_YES' : 'VIDEO_HAS_ALTERED_CONTENT_NO') + '"]'); ai && ai.click();
  }
  let cnt = '';
  if (a.tags) {
    const tin = d.querySelector('ytcp-free-text-chip-bar input');
    const bar0 = d.querySelector('ytcp-free-text-chip-bar');
    for (let i = 0; i < 80 && bar0; i++) { const c = bar0.querySelectorAll('ytcp-chip'); if (!c.length) break;
      const x = c[c.length - 1].querySelector('#delete-icon, ytcp-icon-button, tp-yt-iron-icon'); if (!x) break; x.click(); await S(60); }
    if (tin) { tin.focus(); tin.value = a.tags; tin.dispatchEvent(new Event('input', {bubbles: true}));
      tin.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', keyCode: 13, bubbles: true})); await S(600);
      const bar = d.querySelector('ytcp-free-text-chip-bar');
      const over = () => { const m = d.innerText.match(/(\d+)\/500/); return m && +m[1] > 500; };
      while (over()) { const chips = bar.querySelectorAll('ytcp-chip'); if (!chips.length) break;
        const x = chips[chips.length - 1].querySelector('#delete-icon, ytcp-icon-button, tp-yt-iron-icon'); if (!x) break; x.click(); await S(150); }
      cnt = (d.innerText.match(/\d+\/500/) || [''])[0]; }
  }
  return {title: boxes[0].innerText.slice(0, 40), kids: !!kid, tags: cnt};
}"""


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


def _cdp_set_files(page, ctx, js_expr, path):
    """Gán file bằng CDP (trình duyệt tự đọc file trên máy) – không giới hạn 50 MB."""
    cdp = ctx.new_cdp_session(page)
    try:
        r = cdp.send("Runtime.evaluate", {"expression": js_expr})
        oid = r.get("result", {}).get("objectId")
        if not oid:
            raise RuntimeError("Không tìm thấy ô chọn file trong Studio.")
        cdp.send("DOM.setFileInputFiles", {"files": [os.path.abspath(path)], "objectId": oid})
    finally:
        try:
            cdp.detach()
        except Exception:
            pass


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


def _parse_publish_at(publish_at):
    from datetime import datetime
    if not publish_at:
        return None
    dt = datetime.fromisoformat(str(publish_at).replace("Z", "+00:00"))
    if dt.tzinfo is not None:
        dt = dt.astimezone().replace(tzinfo=None)   # giờ của máy (Studio hiển thị theo múi giờ kênh/máy)
    return dt


def _set_schedule(page, dt, log, name):
    """Chọn 'Lên lịch' ở bước Chế độ hiển thị: ngày + giờ."""
    d = "ytcp-uploads-dialog"
    page.evaluate("""() => { const d=document.querySelector('ytcp-uploads-dialog');
        const c=d.querySelector('#second-container');
        const b=d.querySelector('#second-container-expand-button');
        if (c && !c.querySelector('ytcp-datetime-picker')?.offsetParent && b) b.click(); }""")
    page.wait_for_timeout(1500)
    trig = page.locator(f"{d} #datepicker-trigger").first
    trig.wait_for(state="visible", timeout=15000)
    cur = trig.inner_text()
    if "thg" in cur:
        dtxt = f"{dt.day} thg {dt.month}, {dt.year}"
    else:
        dtxt = dt.strftime("%b ") + f"{dt.day}, {dt.year}"
    trig.click()
    page.wait_for_timeout(1200)
    inp = page.locator("ytcp-date-picker input").first
    inp.wait_for(state="visible", timeout=10000)
    inp.click()
    page.keyboard.press("Control+A")
    page.keyboard.type(dtxt, delay=40)
    page.keyboard.press("Enter")
    page.wait_for_timeout(1000)
    # KHÔNG bấm Escape: Escape đóng luôn hộp tải lên -> video thành bản nháp.
    # Enter đã đóng lịch chọn ngày; nếu còn mở thì bấm vào tiêu đề mục Lên lịch để đóng.
    page.evaluate("() => { const t=document.querySelector('ytcp-uploads-dialog #second-container #visibility-title'); t && t.click(); }")
    page.wait_for_timeout(800)
    # ô giờ bị Studio vẽ lại liên tục -> chọn bằng JS ô đang hiển thị, rồi gõ phím
    TIME_JS = """(act) => { const d=document.querySelector('ytcp-uploads-dialog');
        const ins=[...d.querySelectorAll('#time-of-day-container input')].filter(i=>i.offsetParent && !i.disabled);
        const i=ins[0]; if(!i) return null; if(act){ i.scrollIntoView({block:'center'}); i.focus(); i.select(); } return i.value; }"""
    curt = page.evaluate(TIME_JS, False) or ""
    if re.search(r"AM|PM|SA|CH", curt, re.I):
        h12 = dt.hour % 12 or 12
        ttxt = f"{h12}:{dt.minute:02d} " + ("PM" if dt.hour >= 12 else "AM")
        if re.search(r"SA|CH", curt):
            ttxt = f"{h12}:{dt.minute:02d} " + ("CH" if dt.hour >= 12 else "SA")
    else:
        ttxt = f"{dt.hour:02d}:{dt.minute:02d}"
    for _ in range(3):
        if page.evaluate(TIME_JS, True) is None:
            raise RuntimeError("Không tìm thấy ô giờ lên lịch trong Studio.")
        page.keyboard.press("Control+A")
        page.keyboard.type(ttxt, delay=40)
        page.keyboard.press("Enter")
        page.wait_for_timeout(1200)
        if (page.evaluate(TIME_JS, False) or "").replace(" ", "") == ttxt.replace(" ", ""):
            break
        # cách 2: mở danh sách giờ của Studio và bấm đúng mục (vd "20:00")
        page.evaluate("""(t) => { const d=document.querySelector('ytcp-uploads-dialog');
            const i=[...d.querySelectorAll('#time-of-day-container input')].filter(x=>x.offsetParent && !x.disabled)[0];
            if(!i) return; i.click(); i.focus(); }""", ttxt)
        page.wait_for_timeout(800)
        page.evaluate("""(t) => { const os=[...document.querySelectorAll('tp-yt-paper-item, [role=option]')].filter(o=>o.innerText.trim()===t);
            const o=os.find(x=>x.offsetParent)||os[0]; o && o.click(); }""", ttxt)
        page.wait_for_timeout(1000)
        if (page.evaluate(TIME_JS, False) or "").replace(" ", "") == ttxt.replace(" ", ""):
            break
    got_d = page.evaluate("() => document.querySelector('ytcp-uploads-dialog #datepicker-trigger').innerText.trim()")
    got_t = (page.evaluate(TIME_JS, False) or "").strip()
    log(f"[{name}]   Lên lịch: {got_d} {got_t}")
    if got_d.replace(" ", "") != dtxt.replace(" ", "") or got_t.replace(" ", "") != ttxt.replace(" ", ""):
        raise RuntimeError(f"Không đặt được lịch đăng (muốn {dtxt} {ttxt}, Studio đang là {got_d} {got_t}).")


def studio_upload(ch, video_path, title, desc, tags, privacy, thumb_path, made_for_kids,
                  synthetic, profile_dir, log, keep_open=False, debug_dir=None, publish_at=None):
    from playwright.sync_api import sync_playwright
    name = ch["name"]
    cid = ch["channel_id"]
    launched = launch_browser(profile_dir)
    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{PORT}")
        ctx = browser.contexts[0] if browser.contexts else browser.new_context()
        page = ctx.new_page()
        page.set_default_timeout(60000)
        started = False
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
            started = True
            _cdp_set_files(page, ctx, "document.querySelector('ytcp-uploads-file-picker input[type=\"file\"]') || document.querySelector('input[name=\"Filedata\"]')", video_path)
            page.locator("ytcp-uploads-dialog #title-textarea #textbox").wait_for(timeout=120000)
            page.wait_for_timeout(2500)

            page.wait_for_function(
                "() => document.querySelectorAll('ytcp-uploads-dialog #textbox[contenteditable=\"true\"]').length >= 2",
                timeout=120000)
            page.wait_for_timeout(3000)
            res = page.evaluate(FILL_JS, {"title": title[:100], "desc": desc[:5000], "kids": bool(made_for_kids),
                                          "synthetic": synthetic, "tags": ",".join(tags or []) + ("," if tags else "")})
            log(f"[{name}]   Đã điền thông tin: {res}")

            if thumb_path and os.path.exists(thumb_path):
                try:
                    _cdp_set_files(page, ctx, "document.querySelector('ytcp-uploads-dialog input#file-loader') || document.querySelector('ytcp-uploads-dialog input[type=\"file\"][accept*=\"image\"]')", thumb_path)
                    page.wait_for_timeout(3000)
                    log(f"[{name}]   Đã đặt ảnh bìa.")
                except Exception as e:
                    log(f"[{name}]   ⚠️ Không đặt được ảnh bìa: {e}")

            vis = {"public": "PUBLIC", "unlisted": "UNLISTED", "private": "PRIVATE"}.get(privacy, "PUBLIC")
            found = False
            for _ in range(14):
                if page.evaluate("n => !!document.querySelector('ytcp-uploads-dialog tp-yt-paper-radio-button[name=\"'+n+'\"]')", vis):
                    found = True
                    break
                step = page.evaluate(ADVANCE_JS)
                if "ads" in step:
                    log(f"[{name}]   Đã khai báo mức độ phù hợp quảng cáo (không chứa nội dung nhạy cảm).")
                page.wait_for_timeout(2500)
            if not found:
                raise RuntimeError("Không tìm thấy mục chọn chế độ hiển thị trong Studio.")
            sched = _parse_publish_at(publish_at)
            if sched:
                _set_schedule(page, sched, log, name)
            else:
                page.evaluate("n => document.querySelector('ytcp-uploads-dialog tp-yt-paper-radio-button[name=\"'+n+'\"]').click()", vis)
            page.wait_for_timeout(1000)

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

            share = page.locator("ytcp-video-share-dialog")
            ok = False
            for attempt in range(4):
                page.evaluate("() => { const b=document.querySelector('ytcp-uploads-dialog #done-button'); b && b.click(); }")
                page.wait_for_timeout(3000)
                anyway = page.locator("ytcp-button, button").filter(has_text=re.compile(r"Vẫn xuất bản|Publish anyway|Vẫn lưu|Save anyway|Vẫn lên lịch|Schedule anyway", re.I))
                if anyway.count() and anyway.first.is_visible():
                    anyway.first.click()
                    page.wait_for_timeout(3000)
                try:
                    share.wait_for(state="visible", timeout=30000)
                    ok = True
                    break
                except Exception:
                    log(f"[{name}]   Chưa thấy xác nhận xuất bản/lên lịch, thử bấm lại ({attempt + 1})...")
            if not ok:
                raise RuntimeError("Đã bấm Xuất bản/Lên lịch nhưng Studio không xác nhận – video có thể vẫn là bản nháp.")
            txt = share.first.inner_text(timeout=5000)
            log(f"[{name}]   Studio: {' '.join(txt.split())[:120]}")
            try:
                href = share.locator('a[href*="youtu"]').first.get_attribute("href", timeout=5000)
                url = href or url
            except Exception:
                pass
            if not url:
                raise RuntimeError("Không lấy được link video sau khi xuất bản.")
            vid = re.search(r"(?:youtu\.be/|shorts/|v=)([\w-]{11})", url)
            vid = vid.group(1) if vid else ""
            log(f"[{name}] ✅ Xong (Studio): {url}")
            return {"video_id": vid, "url": f"https://youtu.be/{vid}" if vid else url,
                    "title": title, "channel": name, "privacy": "scheduled" if sched else privacy,
                    "publish_at": publish_at if sched else None, "method": "studio"}
        except Exception:
            if started:
                # lỗi giữa chừng: vẫn chờ tải xong rồi mới đóng Chrome để bản nháp trên Studio dùng được
                try:
                    log(f"[{name}]   Có lỗi – chờ tải video lên xong để giữ bản nháp trong Studio...")
                    t1 = time.time()
                    while time.time() - t1 < 2 * 3600:
                        txt = _visible_text(page, "ytcp-uploads-dialog ytcp-video-upload-progress") or _visible_text(page, "ytcp-uploads-dialog .left-button-area")
                        m = re.search(r"(\d+)\s*%", txt)
                        if not ((m and int(m.group(1)) < 100) or re.search(r"Đang tải lên|Uploading", txt, re.I)):
                            break
                        time.sleep(5)
                except Exception:
                    pass
            if debug_dir:
                try:
                    os.makedirs(debug_dir, exist_ok=True)
                    page.screenshot(path=os.path.join(debug_dir, "studio_error_%d.png" % int(time.time())), full_page=False)
                except Exception:
                    pass
            raise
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
