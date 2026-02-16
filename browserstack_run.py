import os
import threading
import time

from dotenv import load_dotenv
load_dotenv()

from selenium import webdriver
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.firefox.options import Options as FirefoxOptions

from main import (
    extract_article,
    ELPAIS_OPINION_URL,
    check_spanish,
    find_opinion_links,
    accept_cookies,
    safe_get,
)


BROWSERSTACK_USERNAME = os.getenv("BROWSERSTACK_USERNAME")
BROWSERSTACK_ACCESS_KEY = os.getenv("BROWSERSTACK_ACCESS_KEY")

if not BROWSERSTACK_USERNAME or not BROWSERSTACK_ACCESS_KEY:
    raise RuntimeError(
        "Missing BrowserStack credentials. "
        "Set BROWSERSTACK_USERNAME and BROWSERSTACK_ACCESS_KEY in your .env file."
    )


BROWSERSTACK_HUB_URL = (
    f"https://{BROWSERSTACK_USERNAME}:{BROWSERSTACK_ACCESS_KEY}"
    "@hub-cloud.browserstack.com/wd/hub"
)


def create_remote_driver(capabilities: dict, retries: int = 2, backoff: int = 2):
    """
    Create a BrowserStack remote driver with retries.
    This helps handle flaky mobile VM startups.
    """
    last_exception = None

    for attempt in range(1, retries + 2):
        try:
            caps = capabilities.copy()

            browser_name = (caps.get("browserName") or "").lower()
            options = FirefoxOptions() if browser_name == "firefox" else ChromeOptions()

            bstack_options = caps.get("bstack:options", {}) or {}
            bstack_options.setdefault("projectName", "El Pais Opinion Scraper")
            bstack_options.setdefault("buildName", "Cross-browser test run")
            bstack_options.setdefault("sessionName", f"Thread-{threading.get_ident()}")

            caps["bstack:options"] = bstack_options

            for key, value in caps.items():
                options.set_capability(key, value)

            driver = webdriver.Remote(
                command_executor=BROWSERSTACK_HUB_URL,
                options=options,
            )

            driver.set_page_load_timeout(60)
            return driver

        except Exception as exc:
            last_exception = exc
            print(f"[warn] Remote driver failed (attempt {attempt}): {exc}")

            if attempt <= retries:
                time.sleep(backoff * attempt)

    raise RuntimeError(f"Could not create remote driver: {last_exception}")


def run_browserstack_session(capabilities: dict, index: int):
    print(f"[thread-{index}] Starting BrowserStack session with caps: {capabilities}")

    driver = None

    try:
        driver = create_remote_driver(capabilities, retries=2, backoff=2)
        session_id = getattr(driver, "session_id", None)

        print(f"[thread-{index}] Session started: {session_id}")

        if session_id:
            print(
                f"[thread-{index}] Session URL: "
                f"https://automate.browserstack.com/sessions/{session_id}"
            )

        if not safe_get(driver, ELPAIS_OPINION_URL, retries=2):
            print(f"[thread-{index}] Failed to load El País opinion page")
            return

        accept_cookies(driver)
        check_spanish(driver)

        links = find_opinion_links(driver, max_links=5)

        if not links:
            print(f"[thread-{index}] No opinion links found")
            return

        print(f"[thread-{index}] Found {len(links)} articles")

        for article_index, link in enumerate(links[:5]):
            try:
                article = extract_article(driver, link, article_index)
                title = article.get("title") or "(no title)"
                print(f"[thread-{index}] Article {article_index + 1}: {title}")

            except Exception as exc:
                print(f"[thread-{index}] Error scraping article {article_index + 1}: {exc}")

    except Exception as exc:
        print(f"[thread-{index}] Failed to start BrowserStack session: {exc}")

    finally:
        if driver:
            try:
                driver.quit()
            except Exception:
                pass

        print(f"[thread-{index}] Session finished")


def main():
    capability_sets = [
        {"browserName": "Chrome", "browserVersion": "latest", "platformName": "Windows 11"},
        {"browserName": "Firefox", "browserVersion": "latest", "platformName": "Windows 10"},
        {"browserName": "Edge", "browserVersion": "latest", "platformName": "Windows 11"},
        {
            "browserName": "Safari",
            "browserVersion": "16.0",
            "bstack:options": {"os": "OS X", "osVersion": "Ventura"},
        },
        {
            "browserName": "Chrome",
            "browserVersion": "latest",
            "platformName": "Android",
            "bstack:options": {"deviceName": "Google Pixel 6", "realMobile": "true"},
        },
    ]

    threads = []

    for index, capabilities in enumerate(capability_sets, start=1):
        thread = threading.Thread(
            target=run_browserstack_session,
            args=(capabilities, index),
            daemon=False,
        )
        threads.append(thread)
        thread.start()
        time.sleep(0.6)

    for thread in threads:
        thread.join()

    print("\nAll BrowserStack sessions completed.")


if __name__ == "__main__":
    main()
