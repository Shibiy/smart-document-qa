import os, json, re, time, requests
from collections import Counter

import pandas as pd
from dotenv import load_dotenv
load_dotenv()

MODEL = "openai/gpt-oss-120b"

STOPWORDS = set("""the and for that with this from are was were have has had not but you your all can
will which their they them been also into more than such these those its our other any may use used
using one two per via etc what when where who how out about would could should there then than
only some most each both over under between during after before while""".split())


def ask_llm(prompt, max_tokens=3000):
    r = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": f"Bearer {os.getenv('GROQ_API_KEY')}"},
        json={"model": MODEL,
              "max_tokens": max_tokens,
              "reasoning_effort": "low",
              "messages": [{"role": "user", "content": prompt}]},
        timeout=120)
    data = r.json()
    if "choices" not in data:
        raise RuntimeError(r.text)
    return data["choices"][0]["message"]["content"]


def doc_texts(documents):
    texts = {}
    for d in documents:
        name = d.metadata.get("doc_name", "Unknown")
        page = d.metadata.get("page", "?")
        texts[name] = texts.get(name, "") + f"\n[Page {page}] {d.page_content}"
    return texts

def doc_stats(documents):
    rows = {}
    for d in documents:
        name = d.metadata.get("doc_name", "Unknown")
        r = rows.setdefault(name, {"pages": set(), "words": 0, "chars": 0})
        r["pages"].add(d.metadata.get("page"))
        r["words"] += len(d.page_content.split())
        r["chars"] += len(d.page_content)
    table = [{"Document": name,
              "Pages": len(r["pages"]),
              "Words": r["words"],
              "Characters": r["chars"],
              "Words per page": round(r["words"] / max(len(r["pages"]), 1))}
             for name, r in rows.items()]
    return pd.DataFrame(table, columns=["Document", "Pages", "Words", "Characters", "Words per page"])


def top_words(text, n=15):
    text = re.sub(r"\[Page \d+\]", " ", text)
    words = [w for w in re.findall(r"[a-zA-Z]{3,}", text.lower()) if w not in STOPWORDS]
    return pd.DataFrame(Counter(words).most_common(n), columns=["word", "count"]).set_index("word")


def spread(text, limit=10000, parts=4):
    """Take pieces from the start, middle and end so the WHOLE document is covered."""
    if len(text) <= limit:
        return text
    size = limit // parts
    step = (len(text) - size) // (parts - 1)
    return "\n...\n".join(text[i * step: i * step + size] for i in range(parts))


def summarize(text, max_parts=6):
    if len(text) <= 10000:
        return ask_llm(
            "Write a clear summary of this document in two short paragraphs. "
            "Then list 8 key points as bullet points.\n\n" + text)

    pieces = [text[i:i + 8000] for i in range(0, len(text), 8000)]
    if len(pieces) > 1 and len(pieces[-1]) < 2000:
        pieces[-2] += pieces.pop()
    if len(pieces) > max_parts:
        picks = [round(i * (len(pieces) - 1) / (max_parts - 1)) for i in range(max_parts)]
        pieces = [pieces[i] for i in picks]

    notes = []
    for n, piece in enumerate(pieces):
        if n:
            time.sleep(20)  
        notes.append(ask_llm(
            "Summarize this part of a longer document in 5 short bullet points:\n\n" + piece,
            max_tokens=700))
    time.sleep(20)
    return ask_llm(
        "These notes come from the beginning, middle and end of one document. "
        "Combine them into a clear summary of the whole document: "
        "two short paragraphs, then 8 key points.\n\n" + "\n".join(notes))


def compare(a, b):
    return ask_llm(
        "Compare Document A and Document B. Give three sections: "
        "Similarities, Differences, and Key points unique to each. "
        "Be specific and use bullet points.\n\n"
        "Document A:\n" + spread(a, 6000) + "\n\nDocument B:\n" + spread(b, 6000))


def make_quiz(text, n=5):
    raw = ask_llm(
        f"Create exactly {n} multiple-choice questions from this document. "
        "Spread the questions across the beginning, middle and end of the text. "
        "Reply with ONLY a JSON list and nothing else. "
        'Each item: {"question": "...", "options": ["a","b","c","d"], "answer": 0, "explanation": "..."} '
        "where answer is the index (0 to 3) of the correct option.\n\n" + spread(text, 10000),
        max_tokens=4000)
    match = re.search(r"\[.*\]", raw, re.S)
    if not match:
        raise ValueError("The AI did not return a quiz. Please try again.")
    return json.loads(match.group(0))
