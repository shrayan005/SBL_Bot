"""
Tesseract OCR extraction for bigpro427 slide images
- reads slideshow_dataset.json
- runs tesseract on each slide image locally
- saves full dataset to ocr_dataset.json
"""

import json
from pathlib import Path
import pytesseract
from PIL import Image

# ── config ───────────────────────────────────────────────────────────────────
SUMMARY_FILE = "slideshow_dataset.json"
OUTPUT_FILE  = "ocr_dataset.json"
# path to tesseract exe on windows — change if you installed somewhere else
pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
# ─────────────────────────────────────────────────────────────────────────────


def ocr_image(image_path):
    """run tesseract on an image and return extracted text"""
    try:
        img = Image.open(image_path)
        # psm 6 = assume a single uniform block of text (good for slides)
        text = pytesseract.image_to_string(img, config="--psm 6")
        return text.strip()
    except Exception as e:
        print(f"  ocr error: {e}")
        return ""


def main():
    with open(SUMMARY_FILE, encoding="utf-8") as f:
        posts = json.load(f)

    posts_with_slides = [p for p in posts if p["slides_downloaded"] > 0]
    total_slides = sum(p["slides_downloaded"] for p in posts_with_slides)

    print(f"posts to process: {len(posts_with_slides)}")
    print(f"total slides:     {total_slides}\n")

    # quick test on first image
    first_img = posts_with_slides[0]["slide_paths"][0]
    if Path(first_img).exists():
        print(f"testing tesseract on: {first_img}")
        test_text = ocr_image(first_img)
        print(f"result: {test_text[:200] if test_text else '(empty)'}\n")

    # load existing progress
    if Path(OUTPUT_FILE).exists():
        with open(OUTPUT_FILE, encoding="utf-8") as f:
            dataset = json.load(f)
        done_ids = {p["post_id"] for p in dataset}
        print(f"resuming — {len(done_ids)} posts already done\n")
    else:
        dataset = []
        done_ids = set()

    slide_count = 0

    for i, post in enumerate(posts_with_slides):
        post_id = post["post_id"]

        if post_id in done_ids:
            print(f"[{i+1}/{len(posts_with_slides)}] {post_id} already done, skipping")
            continue

        print(f"[{i+1}/{len(posts_with_slides)}] {post_id}")
        print(f"  {post['caption'][:80]}...")

        slides_text = []

        for j, slide_path in enumerate(sorted(post["slide_paths"])):
            if not Path(slide_path).exists():
                print(f"  slide {j+1} file not found")
                continue

            text = ocr_image(slide_path)
            slides_text.append({
                "slide": j + 1,
                "path": slide_path,
                "text": text
            })

            if text:
                preview = text[:60].replace("\n", " ")
                print(f"  slide {j+1}: {preview}...")
            else:
                print(f"  slide {j+1}: (no text)")

            slide_count += 1

        record = {
            "post_id": post_id,
            "url": post["url"],
            "caption": post["caption"],
            "date": post["date"],
            "likes": post["likes"],
            "saves": post["saves"],
            "slides": slides_text,
            "full_text": "\n\n".join(
                s["text"] for s in slides_text if s["text"]
            )
        }

        dataset.append(record)
        done_ids.add(post_id)

        with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
            json.dump(dataset, f, indent=2, ensure_ascii=False)

        print(f"  saved ({len(slides_text)} slides)\n")

    posts_with_text = sum(1 for p in dataset if p["full_text"].strip())
    total_chars = sum(len(p["full_text"]) for p in dataset)
    print(f"done!")
    print(f"posts processed:   {len(dataset)}")
    print(f"posts with text:   {posts_with_text}")
    print(f"total slides ocrd: {slide_count}")
    print(f"total characters:  {total_chars:,}")
    print(f"output:            {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
