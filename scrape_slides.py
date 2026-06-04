"""
bigpro427 TikTok Slideshow Scraper
- reads the apify json
- visits each slideshow post url
- extracts all slide image urls from the page
- downloads images using playwright (same browser session = cookies included)
- saves images into posts/<post_id>/slide_01.jpg etc
- saves a summary json at the end
"""

import json
import re
import time
import random
from pathlib import Path
from playwright.sync_api import sync_playwright

# ── config ───────────────────────────────────────────────────────────────────
INPUT_JSON = "dataset_tiktok-profile-scraper_2026-06-03_11-40-35-920.json"
OUTPUT_DIR   = Path("posts")
SUMMARY_FILE = Path("slideshow_dataset.json")
DELAY_MIN    = 3.0
DELAY_MAX    = 6.0
# ─────────────────────────────────────────────────────────────────────────────


def get_post_id(url):
    match = re.search(r'/video/(\d+)', url)
    return match.group(1) if match else url.split("/")[-1]


def extract_slide_urls(page, url):
    """visit post page and extract all slideshow image urls"""
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=30000)
        time.sleep(4)  # wait for js to render slides

        content = page.content()

        found = set()

        # pattern: tiktok photomode images
        pattern = r'(https://p\d+-[a-z0-9\-]+\.tiktokcdn[a-z0-9\-\.]*\.com/[^"\'<>\s]+~tplv-photomode[^"\'<>\s]+)'
        matches = re.findall(pattern, content)
        for m in matches:
            clean = m.replace('\\u002F', '/').replace('\\/', '/')
            # exclude avatar/cropcenter images
            if 'cropcenter' not in clean and 'avatar' not in clean.lower():
                found.add(clean)

        # also try to intercept image requests directly
        # by looking at all img src tags
        imgs = page.query_selector_all("img")
        for img in imgs:
            src = img.get_attribute("src") or ""
            if "photomode" in src and "cropcenter" not in src:
                found.add(src)

        return list(found)

    except Exception as e:
        print(f"  page error: {e}")
        return []


def download_image_playwright(url, path, context):
    """download image using the playwright browser context (has session cookies)"""
    try:
        response = context.request.get(
            url,
            headers={
                "Referer": "https://www.tiktok.com/",
                "Accept": "image/webp,image/apng,image/*,*/*;q=0.8",
                "Accept-Language": "en-US,en;q=0.9",
            },
            timeout=20000,
        )
        if response.status == 200:
            data = response.body()
            if len(data) > 2000:  # real image, not an error page
                path.write_bytes(data)
                return True
            else:
                print(f"  too small ({len(data)}b)")
        else:
            print(f"  http {response.status}")
    except Exception as e:
        print(f"  download error: {e}")
    return False


def main():
    with open(INPUT_JSON, encoding="utf-8") as f:
        posts = json.load(f)

    slideshows = [p for p in posts if p.get("videoMeta.duration", 0) == 0]
    print(f"found {len(slideshows)} slideshow posts out of {len(posts)} total\n")

    OUTPUT_DIR.mkdir(exist_ok=True)
    summary = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/137.0.0.0 Safari/537.36",
            viewport={"width": 1280, "height": 900},
        )
        page = context.new_page()

        # visit tiktok homepage first to pick up cookies
        print("loading tiktok homepage to get session cookies...")
        page.goto("https://www.tiktok.com", wait_until="domcontentloaded", timeout=30000)
        time.sleep(3)
        print("ready, starting scrape...\n")

        for i, post in enumerate(slideshows):
            url = post["webVideoUrl"]
            post_id = get_post_id(url)
            caption = post.get("text", "")

            print(f"[{i+1}/{len(slideshows)}] {post_id}")
            print(f"  {caption[:90]}...")

            # skip if already done
            post_dir = OUTPUT_DIR / post_id
            existing = list(post_dir.glob("*.jpg")) if post_dir.exists() else []
            if existing:
                print(f"  already have {len(existing)} slides, skipping")
                summary.append({
                    "post_id": post_id,
                    "url": url,
                    "caption": caption,
                    "date": post.get("createTimeISO", ""),
                    "slides_downloaded": len(existing),
                    "slide_paths": [str(f) for f in sorted(existing)],
                    "likes": post.get("diggCount", 0),
                    "saves": post.get("collectCount", 0),
                })
                continue

            slide_urls = extract_slide_urls(page, url)
            print(f"  found {len(slide_urls)} slide urls")

            if not slide_urls:
                print("  no slides found")
                summary.append({
                    "post_id": post_id,
                    "url": url,
                    "caption": caption,
                    "date": post.get("createTimeISO", ""),
                    "slides_downloaded": 0,
                    "slide_paths": [],
                    "likes": post.get("diggCount", 0),
                    "saves": post.get("collectCount", 0),
                })
                time.sleep(random.uniform(DELAY_MIN, DELAY_MAX))
                continue

            post_dir.mkdir(exist_ok=True)
            downloaded = []

            for j, img_url in enumerate(slide_urls):
                img_path = post_dir / f"slide_{j+1:02d}.jpg"
                ok = download_image_playwright(img_url, img_path, context)
                if ok:
                    downloaded.append(str(img_path))
                    print(f"  slide {j+1} ok")
                else:
                    print(f"  slide {j+1} failed")

            summary.append({
                "post_id": post_id,
                "url": url,
                "caption": caption,
                "date": post.get("createTimeISO", ""),
                "slides_downloaded": len(downloaded),
                "slide_paths": downloaded,
                "likes": post.get("diggCount", 0),
                "saves": post.get("collectCount", 0),
            })

            # save progress after each post
            with open(SUMMARY_FILE, "w", encoding="utf-8") as f:
                json.dump(summary, f, indent=2, ensure_ascii=False)

            time.sleep(random.uniform(DELAY_MIN, DELAY_MAX))

        browser.close()

    total_slides = sum(p["slides_downloaded"] for p in summary)
    posts_ok = sum(1 for p in summary if p["slides_downloaded"] > 0)
    print(f"\ndone!")
    print(f"posts processed:   {len(summary)}")
    print(f"posts with slides: {posts_ok}")
    print(f"total slides:      {total_slides}")
    print(f"summary:           {SUMMARY_FILE}")


if __name__ == "__main__":
    main()
