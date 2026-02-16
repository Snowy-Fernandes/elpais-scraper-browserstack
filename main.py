import os
import time
import argparse
import requests
import threading
from urllib.parse import urlparse
from datetime import datetime

from dotenv import load_dotenv
load_dotenv()

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait
from selenium.common.exceptions import TimeoutException

from utils import translate_text, clean_and_tokenize


IMAGES_DIR = "images"
os.makedirs(IMAGES_DIR, exist_ok=True)

ELPAIS_OPINION_URL = "https://elpais.com/opinion/"


def setup_local_driver(headless: bool = False):
    chrome_options = Options()

    if headless:
        chrome_options.add_argument("--headless=new")

    chrome_options.add_argument("--disable-gpu")
    chrome_options.add_argument("--no-sandbox")
    chrome_options.add_argument("--disable-dev-shm-usage")
    chrome_options.add_argument("--disable-features=RendererCodeIntegrity")
    chrome_options.add_argument("--log-level=3")

    driver = webdriver.Chrome(service=Service(), options=chrome_options)
    driver.set_page_load_timeout(60)

    return driver


def safe_get(driver, url, retries: int = 2, backoff: int = 2) -> bool:
    for attempt in range(1, retries + 2):
        try:
            driver.get(url)

            try:
                WebDriverWait(driver, 6).until(
                    EC.presence_of_element_located((By.TAG_NAME, "body"))
                )
            except Exception:
                pass

            return True

        except Exception as exc:
            print(f"[warn] page load failed (attempt {attempt}): {exc}")

            if attempt > retries:
                return False

            time.sleep(backoff * attempt)

    return False


def accept_cookies(driver, timeout: int = 2) -> bool:
    selectors = [
        "//button[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'aceptar')]",
        "//button[contains(translate(., 'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'accept')]",
        "//button[contains(., 'Aceptar') or contains(., 'Aceptar todo')]",
        "//button[contains(., 'Accept') or contains(., 'Accept all')]",
        "//div[contains(@class,'cookie')]//button",
        "//button[@id and contains(translate(@id,'ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'),'cookie')]",
    ]

    for selector in selectors:
        try:
            button = WebDriverWait(driver, timeout).until(
                EC.element_to_be_clickable((By.XPATH, selector))
            )

            try:
                button.click()
            except Exception:
                driver.execute_script("arguments[0].click();", button)

            time.sleep(0.2)
            return True

        except Exception:
            continue

    return False


def scroll_down(driver, pause: float = 0.3, times: int = 3):
    try:
        last_height = driver.execute_script("return document.body.scrollHeight")
    except Exception:
        last_height = 0

    for _ in range(times):
        try:
            driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
        except Exception:
            pass

        time.sleep(pause)

        try:
            new_height = driver.execute_script("return document.body.scrollHeight")
        except Exception:
            new_height = last_height

        if new_height == last_height:
            break

        last_height = new_height


def find_opinion_links(driver, max_links: int = 5, attempts: int = 2):
    for _ in range(attempts):
        try:
            WebDriverWait(driver, 6).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, "a[href*='/opinion/']"))
            )
        except Exception:
            pass

        scroll_down(driver)

        anchors = driver.find_elements(By.CSS_SELECTOR, "a[href*='/opinion/']")
        links = []
        seen = set()

        for anchor in anchors:
            href = anchor.get_attribute("href")
            if not href:
                continue

            href = href.split("#")[0].strip()
            parsed = urlparse(href)

            if "elpais.com" not in (parsed.netloc or ""):
                continue

            if "/20" not in parsed.path:
                continue

            if href in seen:
                continue

            seen.add(href)
            links.append(href)

            if len(links) >= max_links:
                break

        if links:
            return links

        try:
            driver.refresh()
        except Exception:
            pass

        time.sleep(0.5)

    return []


def extract_article(driver, url: str, index: int):
    thread_id = threading.get_ident()
    timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")

    print(f"\n[fetch] Article {index + 1}: {url}")

    if not safe_get(driver, url):
        print("[warn] could not load article")
        return {"url": url, "title": "", "content": "", "image": None}

    accept_cookies(driver)

    title = ""
    content = ""
    image_url = None

    try:
        try:
            h1 = WebDriverWait(driver, 4).until(
                EC.presence_of_element_located((By.TAG_NAME, "h1"))
            )
            title = (h1.text or "").strip()
        except TimeoutException:
            title = driver.title or ""
    except Exception as exc:
        print("[warn] title extraction failed:", exc)

    try:
        paragraphs = driver.find_elements(By.TAG_NAME, "p")
        text_blocks = []

        for p in paragraphs:
            text = (p.text or "").strip()
            if text:
                text_blocks.append(text)

        content = "\n\n".join(text_blocks)

    except Exception as exc:
        print("[warn] content extraction failed:", exc)

    try:
        meta_img = driver.find_element(By.CSS_SELECTOR, 'meta[property="og:image"]')
        image_url = meta_img.get_attribute("content")
    except Exception:
        pass

    saved_image_path = None

    if image_url:
        try:
            response = requests.get(image_url, timeout=12)

            if response.status_code == 200:
                ext = ".jpg"
                filename = f"thread_{thread_id}_article_{index + 1}_{timestamp}{ext}"
                filepath = os.path.join(IMAGES_DIR, filename)

                with open(filepath, "wb") as file:
                    file.write(response.content)

                saved_image_path = filepath
                print(f"[ok] image saved -> {filepath}")

        except Exception as exc:
            print("[warn] image download failed:", exc)

    return {
        "url": url,
        "title": title.strip(),
        "content": content.strip(),
        "image": saved_image_path,
    }


def main(headless: bool = False):
    print(">>> launching browser")
    driver = setup_local_driver(headless=headless)

    try:
        if not safe_get(driver, ELPAIS_OPINION_URL):
            print("[error] failed to load El País opinion page")
            return

        accept_cookies(driver)

        links = find_opinion_links(driver)

        if not links:
            print("[error] no articles found")
            return

        results = []

        for idx, link in enumerate(links):
            article = extract_article(driver, link, idx)
            results.append(article)

        print("\nTranslating titles...\n")

        translated_titles = []

        for article in results:
            title = article["title"]

            if not title:
                translated_titles.append("")
                continue

            translated = translate_text(title, source="es", target="en")
            print(f'{title}  ->  {translated}')
            translated_titles.append(translated)
            time.sleep(1.2)

        combined_titles = " ".join(translated_titles)
        tokens = clean_and_tokenize(combined_titles)

        word_counts = {}
        for token in tokens:
            word_counts[token] = word_counts.get(token, 0) + 1

        repeated_words = {k: v for k, v in word_counts.items() if v > 2}

        print("\nRepeated words (more than twice):")

        if not repeated_words:
            print("None")

        for word, count in sorted(repeated_words.items(), key=lambda x: -x[1]):
            print(f"{word}: {count}")

    finally:
        driver.quit()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--headless", action="store_true", help="Run browser headless")

    args = parser.parse_args()
    main(headless=args.headless)
