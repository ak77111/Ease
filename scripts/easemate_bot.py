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


def click_watch_ad_go_now(page, ad_num):
    """'Watch ad to earn credits' text ke bilkul saamne (same Y-line par) wala 'Go Now' button click karta hai."""
    dismiss_popups(page)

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


def find_and_click_in_frames(page, text_value, desc, exact=True):
    for frame in page.frames:
        try:
            loc = frame.get_by_text(text_value, exact=exact)
            count = loc.count()
            for i in range(count):
                el = loc.nth(i)
                if el.is_visible(timeout=250):
                    box = el.bounding_box()
                    if box and box["width"] > 0 and box["height"] > 0:
                        cx = box["x"] + box["width"] / 2
                        cy = box["y"] + box["height"] / 2
                        show_click_marker(page, cx, cy, desc)
                        try:
                            el.click(timeout=2500, force=True)
                        except Exception:
                            page.mouse.click(cx, cy)
                        print(f"[{EMAIL}] Clicked '{text_value}' ({desc})", flush=True)
                        return True
        except Exception:
            pass
    return False


def wait_and_click_ad_close(page, ad_num, min_initial_wait=40, resume_wait=15, max_total_wait=120):
    """
    Kam se kam 40s ad chalne deta hai, Close dabata hai.
    Agar 'Resume' aaye toh Resume dabakar 15s wait karta hai aur dobara Close dabata hai.
    """
    print(f"[{EMAIL}] Ad {ad_num}: Waiting at least {min_initial_wait}s before trying Close...", flush=True)
    time.sleep(min_initial_wait)

    start_time = time.time()
    while (time.time() - start_time) < max_total_wait:
        # Pehle check karo kya 'Resume' popup khula hua hai
        if find_and_click_in_frames(page, "Resume", f"Ad {ad_num} Resume", exact=False):
            print(f"[{EMAIL}] Ad {ad_num}: Clicked Resume, waiting {resume_wait}s without touching anything...", flush=True)
            time.sleep(resume_wait)
            continue

        # Ab 'Close' dhoondh kar click karo
        if find_and_click_in_frames(page, "Close", f"Ad {ad_num} Close", exact=True):
            time.sleep(1.5)
            # Agar Close dabane ke turant baad 'Resume' aa gaya (matlab reward abhi grant nahi hua),
            # toh Resume dabao aur 15s ruk kar dobara try karo
            if find_and_click_in_frames(page, "Resume", f"Ad {ad_num} Resume After Close", exact=False):
                print(f"[{EMAIL}] Ad {ad_num}: Reward not ready yet, resumed & waiting {resume_wait}s...", flush=True)
                time.sleep(resume_wait)
                continue

            print(f"[{EMAIL}] Ad {ad_num}: Ad closed cleanly!", flush=True)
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
                    "text=Login",
                ],
                "Login Button",
                timeout=15000,
            )
            time.sleep(2)
            dismiss_popups(page)

            # Step 2: 'Continue with email' option choose karo
            click_first_visible(
                page,
                [
                    "button:has-text('Continue with email')",
                    "button:has-text('Continue with Email')",
                    "text=Continue with email",
                    "text=Continue with Email",
                    "text=Email",
                ],
                "Continue with Email",
                timeout=15000,
            )
            time.sleep(2)
            dismiss_popups(page)

            # Step 3: Email & Password fill karo
            email_input = page.locator("input[type='email'], input[name='email'], input[placeholder*='email' i]").first
            email_input.wait_for(state="visible", timeout=15000)
            email_input.fill(EMAIL)

            pass_input = page.locator("input[type='password']").first
            if not pass_input.is_visible(timeout=2000):
                click_first_visible(
                    page,
                    ["button:has-text('Continue')", "button:has-text('Next')", "button[type='submit']"],
                    "Email Next Button",
                    timeout=8000,
                )
                time.sleep(2)
                dismiss_popups(page)

            pass_input = page.locator("input[type='password']").first
            pass_input.wait_for(state="visible", timeout=15000)
            pass_input.fill(PASSWORD)
            time.sleep(0.8)

            pass_input.press("Enter")
            time.sleep(2)

            if pass_input.is_visible():
                submit_selectors = [
                    "form button[type='submit']",
                    "div[role='dialog'] button[type='submit']",
                    "div[role='dialog'] button:has-text('Log in')",
                    "div[role='dialog'] button:has-text('Sign in')",
                    "div[role='dialog'] button:has-text('Login')",
                    "div[role='dialog'] button:has-text('Continue')",
                    "button:has-text('Log in')",
                    "button:has-text('Sign in')",
                    "button:has-text('Login')",
                    "div:text-is('Log in')",
                    "div:text-is('Sign in')",
                    "div:text-is('Login')",
                ]
                clicked = False
                for sel in submit_selectors:
                    try:
                        btn = page.locator(sel).last
                        if btn.is_visible(timeout=500):
                            visual_click(page, btn, "Submit Login")
                            print(f"[{EMAIL}] Clicked Submit Login ({sel})", flush=True)
                            clicked = True
                            break
                    except Exception:
                        pass

                if not clicked:
                    raise RuntimeError("Login submit button click nahi ho paya.")

            print(f"[{EMAIL}] Login submitted, waiting for dashboard...", flush=True)
            time.sleep(6)
            dismiss_popups(page)

            # Step 4: Profile par click karo
            click_first_visible(
                page,
                [
                    "img[alt*='avatar' i]",
                    "img[alt*='profile' i]",
                    "[class*='avatar']",
                    "[class*='profile']",
                    "button:has-text('Profile')",
                ],
                "Profile Icon",
                timeout=15000,
            )
            time.sleep(2)
            dismiss_popups(page)

            # Step 5: Earn Credit par click karo
            click_first_visible(
                page,
                [
                    "text=Earn Credit",
                    "text=Earn Credits",
                    "a:has-text('Earn')",
                    "button:has-text('Earn')",
                ],
                "Earn Credit",
                timeout=15000,
            )
            time.sleep(4)
            dismiss_popups(page)

            # Step 6: 10 Ads dekhne ka loop
            for ad_num in range(1, MAX_ADS + 1):
                print(f"[{EMAIL}] --- Starting Ad {ad_num}/{MAX_ADS} ---", flush=True)
                click_watch_ad_go_now(page, ad_num)

                # Kam se kam 40s wait, Close click, aur Resume/15s logic
                wait_and_click_ad_close(page, ad_num, min_initial_wait=40, resume_wait=15, max_total_wait=120)
                time.sleep(2)

                # '+2 credits' reward popup par 'OK' click karo
                click_first_visible(
                    page,
                    [
                        "button:has-text('OK')",
                        "button:has-text('Ok')",
                        "button:has-text('Confirm')",
                        "button:has-text('Got it')",
                        "text=OK",
                    ],
                    f"Ad {ad_num} Reward OK Button",
                    timeout=12000,
                )
                print(f"[{EMAIL}] Ad {ad_num} reward collected (+2 credits)!", flush=True)

                # OK ke baad ek baar upar scroll karo aur 3 minute wait karo
                if ad_num < MAX_ADS:
                    time.sleep(1.5)
                    try:
                        page.evaluate("window.scrollTo({ top: 0, behavior: 'smooth' })")
                        print(f"[{EMAIL}] Scrolled up after OK.", flush=True)
                    except Exception:
                        pass

                    print(f"[{EMAIL}] Waiting 3 minutes 5 seconds for cooldown timer...", flush=True)
                    for sec in range(0, 185, 30):
                        time.sleep(30)
                        dismiss_popups(page)

            print(f"[{EMAIL}] All {MAX_ADS} ads completed successfully!", flush=True)

        except Exception as e:
            print(f"[{EMAIL}] ERROR: {e}", flush=True)
            try:
                page.screenshot(path=os.path.join(VIDEO_DIR, f"{safe_name(EMAIL)}_error.png"))
            except Exception:
                pass
            time.sleep(3)
            raise
        finally:
            context.close()
            browser.close()

            webm_files = glob.glob(os.path.join(temp_video_dir, "*.webm"))
            if webm_files:
                final_path = os.path.join(VIDEO_DIR, f"{safe_name(EMAIL)}.webm")
                shutil.move(webm_files[0], final_path)
                print(f"[{EMAIL}] Saved recording: {final_path}", flush=True)


if __name__ == "__main__":
    run()
        
