# SBLbot

A science-based lifting chatbot trained on real TikTok content from expert hypertrophy coaches. Ask anything about training, nutrition, sleep, or exercise mechanics and get answers grounded in actual coaching content.

**Live demo**: [huggingface.co/spaces/Shrayan/SBLbot](https://huggingface.co/spaces/Shrayan/SBLbot)

---

## What it does

SBLbot uses Retrieval-Augmented Generation (RAG) to answer gym questions. Instead of relying on generic LLM knowledge, it retrieves relevant content from a dataset of 3,145 slide texts scraped from science-based lifting creators on TikTok, then uses an LLM to synthesize a proper answer from that context.

It also detects the topic of your question (chest, back, legs, nutrition, sleep, programming etc.) and searches topic-filtered content first for more precise retrieval.

---

## How it works

```
User question
      |
Topic detection (chest / sleep / nutrition / etc.)
      |
Embed question -> search ChromaDB vector store
      |
Retrieve top 5 relevant slide chunks
      |
Feed context + conversation history -> Groq (Llama 3.1)
      |
Synthesized natural language answer
```

---

## Dataset pipeline

| Step | Tool | Output |
|---|---|---|
| Scrape TikTok post metadata | Apify TikTok Scraper | 587 posts |
| Download slide images | Playwright (scrape_slides.py) | 5,168 JPEGs |
| Extract text from images | Tesseract OCR (ocr_slides.py) | Raw text per slide |
| Clean and deduplicate | clean_dataset.py | 3,145 clean slides |
| Merge creators | Python | merged_dataset.json |

Creators scraped: **@bigpro427** (443 posts) and **@ri0lifts** (144 posts)

---

## Embedding model comparison

Four models were tested on 8 gym retrieval queries, scored on keyword hit rate (60%) and cosine similarity (40%):

| Model | Score |
|---|---|
| MiniLM-L6-v2 (baseline) | 0.7573 |
| **all-mpnet-base-v2 (used)** | **0.8047** |
| multi-qa-mpnet-base-dot-v1 | 0.7254 |

`all-mpnet-base-v2` was the clear winner and is used in production.

---

## Tech stack

| Layer | Tool |
|---|---|
| Data scraping | Apify + Playwright |
| OCR | Tesseract |
| Embeddings | all-mpnet-base-v2 (sentence-transformers) |
| Vector store | ChromaDB (persistent) |
| LLM | Groq API — Llama 3.1 8B Instant |
| Conversation memory | Last 4 turns in context |
| UI | Gradio |
| Hosting | HuggingFace Spaces (free) |

---

## Project structure

```
SBLbot/
|-- app.py                            main app — RAG + LLM + Gradio UI
|-- requirements.txt                  dependencies
|-- merged_dataset.json               combined clean dataset (587 posts)
|-- chroma_db.zip                     pre-built vector index
|-- scrape_slides.py                  downloads TikTok slide images
|-- ocr_slides.py                     tesseract OCR on slide images
|-- clean_dataset.py                  cleans and deduplicates OCR output
|-- notebooks/
    |-- hyperbot_step_by_step.ipynb   EDA + model comparison
    |-- hyperbot_explorer.ipynb       dataset browser + OCR fix tool
```

---

## Dataset stats

| | @bigpro427 | @ri0lifts | combined |
|---|---|---|---|
| Posts | 443 | 144 | 587 |
| Clean slides | 2,199 | 946 | 3,145 |
| Characters | 657K | 271K | 928K |
| Avg likes/post | 2,615 | 660 | — |

---

## Running locally

```bash
git clone https://github.com/yourusername/SBLbot
cd SBLbot
pip install -r requirements.txt
export groq=your_groq_api_key
python app.py
```

Get a free Groq API key at [console.groq.com](https://console.groq.com).
