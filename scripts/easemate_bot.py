import os
import re
import glob
import time
import shutil
from playwright.sync_api import sync_playwright

EMAIL = os.environ["ACCOUNT_EMAIL"].strip()
PASSWORD = os.environ["ACCOUNT_PASSWORD"].strip()
MAX_ADS = int(os.environ.get("MAX_ADS", "10"))
VIDEO_DIR = "videos"
os.makedirs(VIDEO_DIR, exist_ok=True)


def safe_name(email: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]", "_", email)


def ensure_main_page(context, main_page):
    """Agar kisi ad ya click se extra tab khul jaaye toh use band karke main tab par wapas laata hai."""
    try:
        for p in list(context.pages):
            if p != main_page and not p.is_closed():
                p.close()
        main_page.bring_to_front()
    except Exception:
        pass


def show_click_marker(page, x, y, label=""):
    """Screen recording me dikhane ke liye exact click point par red circle banata hai."""
    try:
        page.evaluate(
            """([x, y, label]) => {
                const old = document.getElementById('bot-click-marker');
                if (old) old.remove();
                const el = document.createElement('div');
                el.id = 'bot-click-marker';
                el.style.position = 'fixed';
                el.style.left = (x - 16) + 'px';
                el.style.top = (y - 16) + 'px';
                el.style.width = '32px';
                el.style.height = '32px';
                el.style.borderRadius = '50%';
                el.style.border = '4px solid red';
                el.style.backgroundColor = 'rgba(255, 0, 0, 0.35)';
                el.style.zIndex = '2147483647';
                el.style.pointerEvents = 'none';
                document.body.appendChild(el);
                setTimeout(() => el.remove(), 2000);
            }""",
            [x, y, label],
        )
    except Exception:
        pass


def visual_click(page, locator, desc=""):
    """Element ke center par red dot dikha kar click karta hai."""
    box = locator.bounding_box()
    if box:
        cx = box["x"] + box["width"] / 2
        cy = box["y"] + box["height"] / 2
        show_click_marker(page, cx, cy, desc)
        page.mouse.move(cx, cy)
        time.sleep(0.3)
        page.mouse.click(cx, cy)
    else:
        locator.click(timeout=3000, force=True)


def claim_daily_checkin(page):
    """Login ke baad aane wale Daily Rewards Check-in popup par 'Check in' click karta hai."""
    checkin_selectors = [
        "button:has-text('Check in')",
        "button:has-text('Check-in')",
        "button:has-text('Check In')",
        "div[role='dialog'] button:has-text('Claim')",
        "text=/^Check[\\s-]?in$/i",
    ]
    for sel in checkin_selectors:
        try:
            loc = page.locator(sel)
            count = loc.count()
            for i in range(min(count, 3)):
                btn = loc.nth(i)
                if btn.is_visible(timeout=500):
                    visual_click(page, btn, "Daily Check-in")
                    print(f"[{EMAIL}] Clicked Daily Rewards Check-in ({sel})", flush=True)
                    time.sleep(2)
                    # Check-in ke baad agar OK / Got it confirmation aaye toh click karo
                    for ok_sel in ["button:has-text('OK')", "button:has-text('Ok')", "button:has-text('Got it')"]:
                        try:
                            ok_btn = page.locator(ok_sel).first
                            if ok_btn.is_visible(timeout=800):
                                visual_click(page, ok_btn, "Check-in OK")
                                time.sleep(1)
                                break
                        except Exception:
                            pass
                    return True
        except Exception:
            pass
    return False


def dismiss_popups(page):
    """Google consent, random popup ads, aur side wale floating promo cards hatata hai."""
    consent_selectors = [
        "button:has-text('Accept all')",
        "button:has-text('Accept All')",
        "button:has-text('Accept')",
        "button:has-text('Agree')",
        "button:has-text('I agree')",
        "button:has-text('Reject all')",
        "button:has-text('Got it')",
    ]
    for sel in consent_selectors:
        try:
            btn = page.locator(sel).first
            if btn.is_visible(timeout=400):
                visual_click(page, btn, "consent")
                print(f"[{EMAIL}] Dismissed consent: {sel}", flush=True)
                time.sleep(0.4)
        except Exception:
            pass

    close_selectors = [
        "button[aria-label='Close']",
        "button[aria-label='close']",
        "[class*='close-btn']",
        "[class*='closeBtn']",
        "[class*='modal-close']",
        "[class*='popup-close']",
        "div[role='dialog'] button:has(svg)",
        ".ant-modal-close",
        "button:has-text('×')",
        "button:has-text('✕')",
    ]
    for sel in close_selectors:
        try:
            loc = page.locator(sel)
            count = loc.count()
            for i in range(min(count, 3)):
                el = loc.nth(i)
                if el.is_visible(timeout=300):
                    box = el.bounding_box()
                    if box and box["width"] <= 60 and box["height"] <= 60:
                        visual_click(page, el, "close-popup")
                        print(f"[{EMAIL}] Closed popup: {sel}", flush=True)
                        time.sleep(0.3)
        except Exception:
            pass

    # Bottom-right floating promo card (jaise MAGI-2 wala popup) ko seedha DOM se hata do
    try:
        removed = page.evaluate("""() => {
            let count = 0;
            const els = document.querySelectorAll('div, aside, section');
            for (const el of els) {
                const txt = (el.innerText || '').toLowerCase();
                if (txt.includes('watch ad to earn credits')) continue;
                const style = window.getComputedStyle(el);
                if (style.position === 'fixed' || style.position === 'sticky') {
                    const rect = el.getBoundingClientRect();
                    if (
                        rect.width > 120 && rect.width < 520 &&
                        rect.height > 120 && rect.height < 650 &&
                        rect.right >= window.innerWidth - 120 &&
                        rect.top > 60
                    ) {
                        el.remove();
                        count++;
                    }
                }
            }
            return count;
        }""")
        if removed:
            print(f"[{EMAIL}] Removed {removed} floating side promo/ad widget(s)", flush=True)
    except Exception:
        pass


def click_first_visible(page, selectors, desc, timeout=8000):
    end_time = time.time() + (timeout / 1000)
    while time.time() < end_time:
        for sel in selectors:
            try:
                loc = page.locator(sel).first
                if loc.is_visible(timeout=400):
                    visual_click(page, loc, desc)
                    print(f"[{EMAIL}] Clicked {desc} ({sel})", flush=True)
                    return True
            except Exception:
                pass
        time.sleep(0.5)
    raise RuntimeError(f"Could not find/click: {desc}")


def click_top_right_profile(page):
    """Sirf top-right header ke andar wala Profile/Avatar icon click karta hai (homepage ke random icons nahi)."""
    profile_selectors = [
        "header img[alt*='avatar' i]",
        "header img[alt*='profile' i]",
        "header [class*='avatar']",
        "header [class*='profile']",
        "nav [class*='avatar']",
        "img[alt*='avatar' i]",
        "img[alt*='profile' i]",
        "[class*='avatar']",
        "[class*='profile']",
        "button:has-text('Profile')",
    ]

    # Pass 1: Top-right corner (y <= 120 aur x >= 700) me exact profile icon dhoondho
    for sel in profile_selectors:
        try:
            loc = page.locator(sel)
            count = loc.count()
            for i in range(min(count, 6)):
                el = loc.nth(i)
                if el.is_visible(timeout=300):
                    box = el.bounding_box()
                    if box and box["y"] <= 120 and box["x"] >= 700 and box["width"] <= 120:
                        visual_click(page, el, "Top-Right Profile Icon")
                        print(f"[{EMAIL}] Clicked Top-Right Profile ({sel}) at ({box['x']:.0f}, {box['y']:.0f})", flush=True)
                        return True
        except Exception:
            pass

    # Pass 2: Fallback agar layout alag ho
    return click_first_visible(page, profile_selectors, "Profile Icon (Fallback)", timeout=10000)


def navigate_to_earn_credits(page, context, max_attempts=3):
    """Profile -> Earn Credit par jata hai aur verify karta hai ki 'Watch ad to earn credits' page hi khula hai."""
    for attempt in range(1, max_attempts + 1):
        print(f"[{EMAIL}] Navigating to Earn Credits page (attempt {attempt}/{max_attempts})...", flush=True)
        ensure_main_page(context, page)

        # Agar pehle se sahi page par hain toh seedha return
        try:
            if page.get_by_text("Watch ad to earn credits", exact=False).first.is_visible(timeout=1500):
                print(f"[{EMAIL}] Already on Earn Credits page!", flush=True)
                return True
        except Exception:
            pass

        # Agar galat website ya galat subpage par chale gaye ho toh EaseMate home kholo
        if "easemate.ai" not in page.url.lower() or attempt > 1:
            page.goto("https://www.easemate.ai/", wait_until="domcontentloaded", timeout=60000)
            time.sleep(4)

        claim_daily_checkin(page)
        dismiss_popups(page)

        try:
            click_top_right_profile(page)
            time.sleep(2)
            dismiss_popups(page)

            # Specific 'Earn Credit' / 'Earn Credits' ko priority do
            click_first_visible(
                page,
                [
                    "text=Earn Credits",
                    "text=Earn Credit",
                    "a:has-text('Earn Credit')",
                    "button:has-text('Earn Credit')",
                    "div:text-is('Earn Credits')",
                    "div:text-is('Earn Credit')",
                    "a:has-text('Earn')",
                    "button:has-text('Earn')",
                ],
                "Earn Credit",
                timeout=12000,
            )
            time.sleep(4)
            ensure_main_page(context, page)
            claim_daily_checkin(page)
            dismiss_popups(page)

            # Verify karo ki sahi page ('Watch ad to earn credits') khula hai
            watch_loc = page.get_by_text("Watch ad to earn credits", exact=False).first
            watch_loc.wait_for(state="visible", timeout=10000)
            print(f"[{EMAIL}] Verified Earn Credits page: {page.url}", flush=True)
            return True
        except Exception as e:
            print(f"[{EMAIL}] Attempt {attempt} Earn Credits verification failed (url={page.url}): {e}", flush=True)

    raise RuntimeError("Earn Credits page ('Watch ad to earn credits') par nahi pahunch paye.")


def click_watch_ad_go_now(page, context, ad_num):
    """'Watch ad to earn credits' text ke bilkul saamne (same Y-line par) wala 'Go Now' button click karta hai."""
    ensure_main_page(context, page)
    dismiss_popups(page)

    watch_text = page.get_by_text("Watch ad to earn credits", exact=False).first
    if not watch_text.is_visible(timeout=4000):
        navigate_to_earn_credits(page, context)
        watch_text = page.get_by_text("Watch ad to earn credits", exact=False).first

    watch_text.wait_for(state="visible", timeout=15000)
    watch_text.scroll_into_view_if_needed()
    time.sleep(0.8)
    dismiss_popups(page)

    text_box = watch_text.bounding_box()
    if not text_box:
        raise RuntimeError(f"Ad {ad_num}: 'Watch ad to earn credits' ka position nahi mila.")

    target_y = text_box["y"] + text_box["height"] / 2
    print(f"[{EMAIL}] 'Watch ad to earn credits' found at y={target_y:.1f}", flush=True)

    go_now_loc = page.get_by_text("Go Now", exact=False)
    count = go_now_loc.count()
    best_btn = None
    best_diff = 9999

    for i in range(count):
        el = go_now_loc.nth(i)
        try:
            if not el.is_visible(timeout=300):
                continue
            box = el.bounding_box()
            if not box:
                continue
            btn_y = box["y"] + box["height"] / 2
            diff = abs(btn_y - target_y)
            print(f"[{EMAIL}] Candidate 'Go Now' #{i} at y={btn_y:.1f} (diff={diff:.1f})", flush=True)
            if diff < best_diff:
                best_diff = diff
                best_btn = el
        except Exception:
            pass

    if best_btn and best_diff <= 75:
        visual_click(page, best_btn, f"Watch Ad Go Now #{ad_num}")
        print(f"[{EMAIL}] Ad {ad_num}: Clicked exact 'Watch ad' Go Now button (diff={best_diff:.1f}px)!", flush=True)
        return True

    raise RuntimeError(
        f"Ad {ad_num}: 'Watch ad to earn credits' ke saamne wala 'Go Now' button nahi mila (min diff={best_diff:.1f}px)."
    )


def is_reward_ok_visible(page):
    """Check karta hai ki '+2 credits' reward popup ka OK button screen par aa gaya hai ya nahi."""
    ok_selectors = [
        "button:has-text('OK')",
        "button:has-text('Ok')",
        "div[role='dialog'] button:has-text('Confirm')",
        "div[role='dialog'] button:has-text('Got it')",
    ]
    for sel in ok_selectors:
        try:
            btn = page.locator(sel).first
            if btn.is_visible(timeout=200):
                return True
        except Exception:
            pass
    return False


def click_strict_resume_in_frames(page, ad_num):
    """Sirf ad ke andar exact 'Resume' / 'Resume video' / 'Resume ad' button ko click karta hai."""
    resume_pattern = re.compile(r"^Resume(\s+(video|ad))?$", re.IGNORECASE)
    for frame in page.frames:
        try:
            loc = frame.get_by_text(resume_pattern)
            count = loc.count()
            for i in range(count):
                el = loc.nth(i)
                if el.is_visible(timeout=200):
                    box = el.bounding_box()
                    if box and 0 < box["width"] < 300 and 0 < box["height"] < 100:
                        cx = box["x"] + box["width"] / 2
                        cy = box["y"] + box["height"] / 2
                        show_click_marker(page, cx, cy, f"Ad {ad_num} Resume")
                        try:
                            el.click(timeout=2000, force=True)
                        except Exception:
                            page.mouse.click(cx, cy)
                        print(f"[{EMAIL}] Ad {ad_num}: Clicked strict Resume button!", flush=True)
                        return True
        except Exception:
            pass
    return False


def click_exact_close_in_frames(page, ad_num):
    """Main page aur sabhi iframes me exact 'Close' button dhoondh kar click karta hai."""
    for frame in page.frames:
        try:
            loc = frame.get_by_text("Close", exact=True)
            count = loc.count()
            for i in range(count):
                el = loc.nth(i)
                if el.is_visible(timeout=200):
                    box = el.bounding_box()
                    if box and 0 < box["width"] < 200 and 0 < box["height"] < 100:
                        cx = box["x"] + box["width"] / 2
                        cy = box["y"] + box["height"] / 2
                        show_click_marker(page, cx, cy, f"Ad {ad_num} Close")
                        try:
                            el.click(timeout=2000, force=True)
                        except Exception:
                            page.mouse.click(cx, cy)
                        print(f"[{EMAIL}] Ad {ad_num}: Clicked 'Close' at ({cx:.0f}, {cy:.0f})", flush=True)
                        return True
        except Exception:
            pass
    return False


def wait_and_click_ad_close(page, context, ad_num, min_initial_wait=40, resume_wait=15, max_total_wait=120):
    """
    Ad shuru hone ke 40s baad har 2s me Close dabata hai.
    Agar Close ke baad OK popup aa jaaye toh turant return karta hai.
    Agar strict Resume aaye toh Resume dabakar 15s rukta hai aur phir har 2s me Close try karta hai.
    """
    print(f"[{EMAIL}] Ad {ad_num}: Waiting {min_initial_wait}s for ad to play...", flush=True)
    time.sleep(min_initial_wait)

    start_time = time.time()
    close_clicked_once = False

    while (time.time() - start_time) < max_total_wait:
        ensure_main_page(context, page)

        # 1. Agar reward OK popup pehle hi aa gaya hai toh loop khatam
        if is_reward_ok_visible(page):
            print(f"[{EMAIL}] Ad {ad_num}: Reward OK popup visible!", flush=True)
            return True

        # 2. Har 2 second me 'Close' dabane ki koshish karo
        if click_exact_close_in_frames(page, ad_num):
            close_clicked_once = True
            time.sleep(1.5)

            # Close dabane ke baad agar reward OK aa gaya -> done!
            if is_reward_ok_visible(page):
                print(f"[{EMAIL}] Ad {ad_num}: Closed cleanly & OK popup appeared!", flush=True)
                return True

            # Agar reward ready nahi tha aur exact Resume popup aaya -> Resume dabao aur 15s wait karo
            if click_strict_resume_in_frames(page, ad_num):
                print(f"[{EMAIL}] Ad {ad_num}: Resumed ad, waiting {resume_wait}s...", flush=True)
                time.sleep(resume_wait)
                continue

            # Agar na Resume aaya aur na Close button ab bacha hai -> ad band ho chuka hai
            time.sleep(1)
            if is_reward_ok_visible(page):
                return True

        else:
            # Agar pehle Close dab chuka tha aur ab Close gayab hai (aur Resume bhi nahi hai)
            if close_clicked_once:
                if click_strict_resume_in_frames(page, ad_num):
                    print(f"[{EMAIL}] Ad {ad_num}: Resumed ad, waiting {resume_wait}s...", flush=True)
                    time.sleep(resume_wait)
                    continue
                print(f"[{EMAIL}] Ad {ad_num}: Ad overlay gone after Close, moving to OK check.", flush=True)
                return True

        time.sleep(2)

    raise RuntimeError(f"Ad {ad_num}: Ad close nahi ho paya ({max_total_wait}s timeout).")


def run():
    temp_video_dir = os.path.join(VIDEO_DIR, "tmp")
    os.makedirs(temp_video_dir, exist_ok=True)

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=False,
            args=[
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-blink-features=AutomationControlled",
                "--autoplay-policy=no-user-gesture-required",
                "--window-size=1280,720",
            ],
        )
        context = browser.new_context(
            viewport={"width": 1280, "height": 720},
            record_video_dir=temp_video_dir,
            record_video_size={"width": 1280, "height": 720},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            ),
        )
        page = context.new_page()

        try:
            print(f"[{EMAIL}] Opening EaseMate AI...", flush=True)
            page.goto("https://www.easemate.ai/", wait_until="domcontentloaded", timeout=60000)
            time.sleep(4)
            dismiss_popups(page)

            # Step 1: Login button click
            click_first_visible(
                page,
                [
                    "button:has-text('Sign in')",
                    "button:has-text('Log in')",
                    "button:has-text('Login')",
                    "a:has-text('Sign in')",
                    "a:has-text('Log in')",
                    "text=Sign In",
   
