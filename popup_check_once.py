import os
import sys
import requests
from playwright.sync_api import sync_playwright

TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID   = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
RAW_URLS           = os.environ.get("BOOKING_URLS", "").strip()

SOLD_OUT_WORDS = ["마감", "품절", "매진", "예약마감", "대기", "불가", "종료"]


def send_telegram(text):
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    try:
        requests.post(url, data={"chat_id": TELEGRAM_CHAT_ID, "text": text}, timeout=10)
    except Exception as e:
        print(f"[!] 텔레그램 전송 실패: {e}")


def parse_urls(raw):
    items = []
    for chunk in raw.replace(",", "\n").splitlines():
        u = chunk.strip()
        if u.startswith("http"):
            items.append(u)
    return items


def check_one(page, url):
    page.goto(url, wait_until="networkidle", timeout=60000)
    page.wait_for_timeout(4000)
    try:
        body_text = page.inner_text("body")
    except Exception:
        body_text = ""
    print("-" * 40)
    print(f"[진단] {url}")
    print(body_text[:800])
    print("-" * 40)

    available, seen = [], set()
    for sel in ["button", "li", "a[role='button']", "[class*='time']", "[class*='slot']"]:
        try:
            els = page.query_selector_all(sel)
        except Exception:
            continue
        for el in els:
            try:
                t = (el.inner_text() or "").strip()
            except Exception:
                continue
            if not t or len(t) > 40 or t in seen:
                continue
            if not ((":" in t) or ("시" in t) or any(c.isdigit() for c in t) or ("예약" in t)):
                continue
            seen.add(t)
            if any(w in t for w in SOLD_OUT_WORDS):
                continue
            try:
                if el.get_attribute("disabled") is not None:
                    continue
                if el.get_attribute("aria-disabled") == "true":
                    continue
                cls = (el.get_attribute("class") or "").lower()
                if any(x in cls for x in ["disabled", "soldout", "done"]):
                    continue
            except Exception:
                pass
            available.append(t)

    if available:
        return True, available
    return False, None


def main():
    urls = parse_urls(RAW_URLS)
    if not (TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID and urls):
        print("[!] 설정값이 비어 있습니다.")
        print(f"    URL 개수: {len(urls)}")
        sys.exit(1)

    print(f"감시할 팝업 {len(urls)}개")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        ctx = browser.new_context(
            user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1",
            locale="ko-KR",
        )
        page = ctx.new_page()

        for i, url in enumerate(urls, 1):
            name = f"{i}번 팝업"
            try:
                ok, slots = check_one(page, url)
            except Exception as e:
                print(f"[{name}] 확인 중 오류: {e}")
                continue

            if ok:
                slot_text = "\n".join(f"  - {s}" for s in slots[:10])
                print(f"[OK] {name} 예약 가능: {slots}")
                send_telegram(f"🎉 '{name}' 자리 떴어요!\n\n{slot_text}\n\n👉 빨리 예약: {url}")
            else:
                print(f"... {name} 아직 마감")

            page.wait_for_timeout(3000)


if __name__ == "__main__":
    main()
