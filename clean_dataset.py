"""
cleans ocr_dataset.json and produces clean_dataset.json
fixes:
  1. | -> I (pipe/capital I confusion from tesseract)
  2. removes diagram noise lines (random chars from anatomy images)
  3. removes duplicate slides within same post
  4. removes slides that are too short to be useful
  5. fixes common ocr word errors
  6. strips social media fluff from captions
"""

import json
import re
from pathlib import Path

INPUT  = "ocr_dataset.json"
OUTPUT = "clean_dataset.json"


def fix_pipe_confusion(text):
    """fix | being read as I"""
    # '| ' at start of word -> 'I '
    text = re.sub(r'\| ', 'I ', text)
    # ' |' at end of word -> ' I'
    text = re.sub(r' \|', ' I', text)
    # '|' at start of line
    text = re.sub(r'^\|', 'I', text, flags=re.MULTILINE)
    return text


def remove_diagram_noise(text):
    """remove lines that are clearly OCR garbage from anatomy diagrams"""
    lines = text.split('\n')
    clean_lines = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        # skip lines that are mostly symbols/backslashes/random caps
        symbol_ratio = len(re.findall(r'[\\\/\|\(\)\{\}\[\]~^]', line)) / max(len(line), 1)
        if symbol_ratio > 0.2:
            continue
        # skip lines with 3+ consecutive uppercase non-words (diagram labels)
        if re.search(r'[A-Z]{3,}\s+[A-Z\\\/\)\(]{2,}', line):
            continue
        # skip very short lines that are just numbers or symbols
        if len(line) < 4 and not line[0].isalpha():
            continue
        clean_lines.append(line)
    return '\n'.join(clean_lines)


def fix_common_ocr_errors(text):
    """fix known tesseract mistakes on this style of content"""
    fixes = [
        (r'\bim\b', 'I\'m'),
        (r'\bdont\b', 'don\'t'),
        (r'\bcant\b', 'can\'t'),
        (r'\bwont\b', 'won\'t'),
        (r'\bisnt\b', 'isn\'t'),
        (r'\barent\b', 'aren\'t'),
        (r'\byoure\b', 'you\'re'),
        (r'\bthats\b', 'that\'s'),
        (r'\bits\b(?!\s+\w+ing)', "it's"),  # its -> it's (when not possessive)
        (r'\bweve\b', "we've"),
        (r'\bwouldnt\b', "wouldn't"),
        (r'\bshouldnt\b', "shouldn't"),
        (r'\bcouldnt\b', "couldn't"),
        # common word splits from OCR
        (r'\bhy pertrophy\b', 'hypertrophy'),
        (r'\bmus cle\b', 'muscle'),
        (r'\bex ercise\b', 'exercise'),
        (r'\bpro gressive\b', 'progressive'),
        (r'\bover load\b', 'overload'),
    ]
    for pattern, replacement in fixes:
        text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)
    return text


def clean_caption(caption):
    """strip social fluff from captions, keep the actual topic"""
    # remove everything after ' - coaching', ' - good lifting', ' #'
    caption = re.split(r'\s*-\s*coaching\s+on\s+profile', caption)[0]
    caption = re.split(r'\s*-\s*good\s+li[fi]t', caption)[0]
    caption = re.split(r'\s+#\w+', caption)[0]
    caption = re.split(r'\s*@\w+', caption)[0]
    return caption.strip()


def is_duplicate(text, seen_texts, threshold=0.85):
    """check if text is too similar to something already seen in this post"""
    text_words = set(text.lower().split())
    for seen in seen_texts:
        seen_words = set(seen.lower().split())
        if not text_words or not seen_words:
            continue
        overlap = len(text_words & seen_words) / max(len(text_words), len(seen_words))
        if overlap > threshold:
            return True
    return False


def clean_slide_text(text):
    """apply all cleaning steps to a single slide's text"""
    text = fix_pipe_confusion(text)
    text = remove_diagram_noise(text)
    text = fix_common_ocr_errors(text)
    # normalize whitespace
    text = re.sub(r'\n{3,}', '\n\n', text)
    text = re.sub(r' {2,}', ' ', text)
    return text.strip()


def main():
    with open(INPUT, encoding='utf-8') as f:
        data = json.load(f)

    print(f'input: {len(data)} posts')

    cleaned_data = []
    total_slides_before = 0
    total_slides_after  = 0
    removed_short       = 0
    removed_duplicate   = 0

    for post in data:
        caption = clean_caption(post['caption'])
        cleaned_slides = []
        seen_texts = []

        for slide in post['slides']:
            total_slides_before += 1
            text = clean_slide_text(slide['text'])

            # skip if too short after cleaning
            if len(text) < 25:
                removed_short += 1
                continue

            # skip if near-duplicate of another slide in same post
            if is_duplicate(text, seen_texts):
                removed_duplicate += 1
                continue

            seen_texts.append(text)
            cleaned_slides.append({
                'slide':    slide['slide'],
                'text':     text,
            })
            total_slides_after += 1

        if not cleaned_slides:
            continue

        cleaned_data.append({
            'post_id':   post['post_id'],
            'url':       post['url'],
            'caption':   caption,
            'date':      post['date'],
            'likes':     post['likes'],
            'saves':     post['saves'],
            'slides':    cleaned_slides,
            'full_text': '\n\n'.join(s['text'] for s in cleaned_slides),
        })

    with open(OUTPUT, 'w', encoding='utf-8') as f:
        json.dump(cleaned_data, f, indent=2, ensure_ascii=False)

    total_chars = sum(len(p['full_text']) for p in cleaned_data)

    print(f'\ncleaning complete:')
    print(f'  posts:             {len(cleaned_data)}')
    print(f'  slides before:     {total_slides_before}')
    print(f'  slides after:      {total_slides_after}')
    print(f'  removed (short):   {removed_short}')
    print(f'  removed (dupes):   {removed_duplicate}')
    print(f'  total characters:  {total_chars:,}')
    print(f'  output:            {OUTPUT}')

    # show before/after sample
    print(f'\n--- sample cleaned post ---')
    sample = cleaned_data[5]
    print(f'caption: {sample["caption"]}')
    for s in sample['slides'][:2]:
        print(f'slide {s["slide"]}: {s["text"][:200].replace(chr(10), " ")}')


if __name__ == '__main__':
    main()
