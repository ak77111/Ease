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


def dismiss_popups(page):
    """Google consent, random popup ads, aur side wale floating promo cards hatata hai."""
    # 1. Cookie / Google consent popups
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
                btn.click(timeout=1500)
                print(f"[{EMAIL}] Dismissed consent: {sel}", flush=True)
                time.sleep(0.4)
        except Exception:
            pass

    # 2. Random popup modals ke close/cross buttons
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
                        el.click(timeout=1000, force=True)
                        print(f"[{EMAIL}] Closed popup: {sel}", flush=True)
                        time.sleep(0.3)
        except Exception:
            pass

    # 3. Bottom-right floating promo card (jaise MAGI-2 wala popup) ko seedha DOM se hata do
    try:
        removed = page.evaluate("""() => {
            let count = 0;
            const els = document.querySelectorAll('div, aside, section');
            for (const el of els) {
                const style = window.getComputedStyle(el);
                if (style.position === 'fixed' || style.position === 'sticky') {
                    const rect = el.getBoundingClientRect();
                    // Right side par chipka hua floating box (header/full-screen modal nahi)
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

    try:
        page.keyboard.press("Escape")
    except Exception:
        pass


def click_first_visible(page, selectors, desc, timeout=8000):
    end_time = time.time() + (timeout / 1000)
    while time.time() < end_time:
        for sel in selectors:
            try:
                loc = page.locator(sel).first
                if loc.is_visible(timeout=400):
                    loc.click(timeout=3000)
                    print(f"[{EMAIL}] Clicked {desc} ({sel})", flush=True)
                    return True
            except Exception:
                pass
        time.sleep(0.5)
    raise RuntimeError(f"Could not find/click: {desc}")


def click_watch_ad_go_now(page, ad_num):
    """'Watch ad to earn credits' wali row ke andar ka orange 'Go Now' button click karta hai."""
    dismiss_popups(page)

    # Exact row dhoondho jisme 'Watch ad to earn credits' likha hai
    row_xpaths = [
        "xpath=//*[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'watch ad to earn credits')]/ancestor::*[.//button[contains(., 'Go Now')] or .//*[text()='Go Now']][1]",
        "xpath=//*[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'abcdefghijklmnopqrstuvwxyz'), 'watch ad')]/ancestor::*[.//button[contains(., 'Go Now')] or .//*[text()='Go Now']][1]",
    ]

    for row_xpath in row_xpaths:
        try:
            row = page.locator(row_xpath).first
            if row.is_visible(timeout=4000):
                # Row ko screen ke center me scroll karo
                row.evaluate("el => el.scrollIntoView({block: 'center', inline: 'nearest'})")
                time.sleep(0.8)
                dismiss_popups(page)

                go_btn = row.locator("button:has-text('Go Now'), a:has-text('Go Now'), div:text-is('Go Now'), span:text-is('Go Now')").first
                if go_btn.is_visible(timeout=3000):
                    go_btn.click(timeout=5000, force=True)
                    print(f"[{EMAIL}] Ad {ad_num}: Clicked 'Go Now' inside Watch Ad row!", flush=True)
                    return True
        except Exception as e:
            print(f"[{EMAIL}] Row attempt failed ({row_xpath}): {e}", flush=True)

    raise RuntimeError(f"Ad {ad_num}: 'Watch ad to earn credits' wala 'Go Now' button nahi mila.")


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

            # Enter press karke submit try karo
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
                            btn.click(timeout=3000, force=True)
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

                # Ad 35-45 seconds tak chalega
                print(f"[{EMAIL}] Watching ad for 46 seconds...", flush=True)
                time.sleep(46)

                # Ad popup ke right side wala 'Close' button click karo
                click_first_visible(
                    page,
                    [
                        "button:has-text('Close')",
                        "span:has-text('Close')",
                        "div:has-text('Close')",
                        "button[aria-label='Close']",
                        "text=Close",
                    ],
                    f"Ad {ad_num} Close Button",
                    timeout=15000,
                )
                time.sleep(2)

                # '+2 credits' reward popup par 'OK' click karo
                click_first_visible(
                    page,
                    [
                        "button:has-text('OK')",
                        "button:has-text('Ok')",
                        "button:has-text('Confirm')",
                        "text=OK",
                    ],
                    f"Ad {ad_num} Reward OK Button",
                    timeout=12000,
                )
                print(f"[{EMAIL}] Ad {ad_num} reward collected (+2 credits)!", flush=True)

                # 3 minute (180s) ka cooldown timer wait karo
                if ad_num < MAX_ADS:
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
            
