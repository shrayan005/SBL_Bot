import json
import re
import os
import requests
import gradio as gr
from sentence_transformers import SentenceTransformer
import chromadb

# ── config ────────────────────────────────────────────────────────────────────
GROQ_API_KEY = os.environ.get("groq")
GROQ_URL     = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL   = "llama3-8b-8192"
CHROMA_PATH  = "chroma_db"

TOPIC_KWS = {
    "chest":       ["chest","pec","incline","bench","decline","fly"],
    "back":        ["back","lat","row","pulldown","pullup","deadlift","hinge"],
    "shoulders":   ["shoulder","delt","lateral","overhead","raise"],
    "arms":        ["bicep","tricep","curl","extension","pushdown"],
    "legs":        ["quad","hamstring","glute","squat","lunge","adductor"],
    "nutrition":   ["calorie","protein","carb","macro","deficit","surplus","bulk","cut"],
    "sleep":       ["sleep","recovery","melatonin","rest","circadian"],
    "programming": ["volume","frequency","split","sets","reps","overload","mesocycle"],
    "supplements": ["creatine","supplement","caffeine","preworkout"],
    "technique":   ["form","range","tempo","eccentric","concentric","stretch"],
}

def detect_topic(question):
    q = question.lower()
    scores = {t: sum(q.count(kw) for kw in kws) for t, kws in TOPIC_KWS.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else None

# ── clean text ────────────────────────────────────────────────────────────────
def aggressive_clean(text):
    for p, r in [(r'\bGogether\b','together'),(r'\bbo\b','to'),(r'\bGhe\b','the')]:
        text = re.sub(p, r, text)
    lines = text.split("\n")
    good = []
    for line in lines:
        line = line.strip()
        if not line: continue
        alpha = len(re.findall(r"[a-zA-Z0-9 ,\'\"\.!?]", line)) / max(len(line), 1)
        if alpha < 0.6: continue
        if len([w for w in line.split() if len(w) > 1]) < 3: continue
        good.append(line)
    return " ".join(good).strip()

# ── load dataset ──────────────────────────────────────────────────────────────
print("loading dataset...")
with open("merged_dataset.json", encoding="utf-8") as f:
    data = json.load(f)

chunks = []
for post in data:
    caption = post["caption"]
    for slide in post["slides"]:
        text = aggressive_clean(slide["text"])
        if not text or len(text) < 40: continue
        topic = detect_topic(text + " " + caption) or "general"
        combined = f"{caption}. {text}" if caption.strip() else text
        chunks.append({
            "id":        f"{post['post_id']}_slide{slide['slide']}",
            "text":      text,
            "combined":  combined,
            "topic":     topic,
            "caption":   caption,
        })

print(f"chunks: {len(chunks)}")

# ── build vector store ────────────────────────────────────────────────────────
print("loading embedding model (all-mpnet-base-v2)...")
embedder = SentenceTransformer("all-mpnet-base-v2")

client = chromadb.PersistentClient(path=CHROMA_PATH)

try:
    collection = client.get_collection("hyperbot_v2")
    print(f"loaded existing index: {collection.count()} chunks")
except:
    print(f"building index for {len(chunks)} chunks...")
    collection = client.create_collection("hyperbot_v2")
    for i in range(0, len(chunks), 100):
        batch = chunks[i:i+100]
        embeddings = embedder.encode([c["combined"] for c in batch]).tolist()
        collection.add(
            ids        = [c["id"] for c in batch],
            embeddings = embeddings,
            documents  = [c["text"] for c in batch],
            metadatas  = [{"topic": c["topic"], "caption": c["caption"]} for c in batch],
        )
        print(f"  {min(i+100, len(chunks))}/{len(chunks)}")
    print("index built!")

# ── topic-aware retrieval ─────────────────────────────────────────────────────
def retrieve(question, top_k=6):
    topic = detect_topic(question)
    q_emb = embedder.encode([question]).tolist()

    # if topic detected, try topic-filtered retrieval first
    if topic:
        filtered = collection.query(
            query_embeddings=q_emb,
            n_results=top_k,
            where={"topic": topic},
        )
        if filtered["documents"][0] and len(filtered["documents"][0]) >= 3:
            return filtered["documents"][0], topic

    # fallback to full collection
    results = collection.query(query_embeddings=q_emb, n_results=top_k)
    return results["documents"][0], topic or "general"

# ── groq llm call ─────────────────────────────────────────────────────────────
def call_groq(messages):
    if not GROQ_API_KEY:
        return "Groq API key not configured."
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type":  "application/json",
    }
    payload = {
        "model":       GROQ_MODEL,
        "messages":    messages,
        "max_tokens":  600,
        "temperature": 0.4,
    }
    try:
        r = requests.post(GROQ_URL, headers=headers, json=payload, timeout=20)
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]
    except Exception as e:
        return f"Error calling Groq: {e}"

# ── system prompt ─────────────────────────────────────────────────────────────
SYSTEM_PROMPT = """You are HyperBot, a science-based hypertrophy and strength training assistant.

You answer questions using the provided context — real content from expert lifting coaches.

Rules:
- Answer directly and clearly. No fluff.
- Use the context provided. Don't make things up.
- If the context doesn't cover the question well, say so honestly.
- Keep answers concise but complete (3-6 sentences normally).
- Use bullet points only when listing multiple distinct items.
- Never mention where the information comes from — just answer naturally."""

# ── main chat function ────────────────────────────────────────────────────────
def chat(question, history):
    if not question.strip():
        return history, ""

    # retrieve relevant chunks (topic-aware)
    docs, topic = retrieve(question, top_k=5)
    context = "\n\n".join(f"- {doc}" for doc in docs)

    # build message history for groq (last 4 turns for memory)
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]

    # add conversation history (last 4 exchanges)
    for turn in history[-4:]:
        messages.append({"role": "user",      "content": turn["content"] if isinstance(turn, dict) else turn[0]})
        if len(history) > 1:
            pass

    # rebuild properly from gradio history format
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for turn in history[-4:]:
        if isinstance(turn, dict):
            messages.append({"role": turn["role"], "content": turn["content"]})

    # add context + current question
    messages.append({
        "role": "user",
        "content": f"Context (topic: {topic}):\n{context}\n\nQuestion: {question}"
    })

    answer = call_groq(messages)

    history.append({"role": "user",      "content": question})
    history.append({"role": "assistant", "content": answer})
    return history, ""

# ── gradio ui ─────────────────────────────────────────────────────────────────
with gr.Blocks(title="HyperBot") as demo:
    gr.Markdown("## HyperBot 🏋️")
    gr.Markdown("Science-based hypertrophy assistant. Ask anything about training, nutrition, sleep, or supplements.")

    chatbot = gr.Chatbot(height=520, type="messages")

    with gr.Row():
        msg = gr.Textbox(
            placeholder="e.g. how do i set up my incline press?",
            label="Your question",
            scale=4
        )
        btn = gr.Button("Ask", scale=1, variant="primary")

    gr.Examples(
        examples=[
            "how much sleep do i need for muscle growth?",
            "do i need a calorie surplus to build muscle?",
            "how should i set up my incline press?",
            "what supplements should i take?",
            "how do i train my hamstrings?",
            "how many sets per week do i need?",
            "should i do cardio while bulking?",
            "how do i fix a muscle imbalance?",
        ],
        inputs=msg
    )

    btn.click(chat, [msg, chatbot], [chatbot, msg])
    msg.submit(chat, [msg, chatbot], [chatbot, msg])

demo.launch()
