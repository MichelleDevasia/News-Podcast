"""
Natural Language Processing Service.
Handles translation, token-based deduplication, extractive summarization, and sentiment analysis.
Extracted faithfully from app.py without altering rules, stopwords, or thresholds.
"""

import re
from deep_translator import GoogleTranslator
from langdetect import DetectorFactory, detect_langs, LangDetectException

DetectorFactory.seed = 0

def verified_language(text, target):
    try:
        result = detect_langs(text)[0]
        return result.lang == target and result.prob >= 0.90
    except LangDetectException:
        return False


def translate_to_target_lang(text: str, target_lang: str) -> str:
    if not text.strip():
        return ""
    if verified_language(text,target_lang):
        return text
    try:
        output = GoogleTranslator(source="auto",target=target_lang).translate(text)
    except Exception as exc:
        raise ValueError("Translation provider unavailable") from exc
    ranges = {"ml":(0xD00,0xD7F),"hi":(0x900,0x97F),"ta":(0xB80,0xBFF),"kn":(0xC80,0xCFF),"en":(65,122)}
    low,high = ranges.get(target_lang,(0,0x10FFFF))
    letters = [ord(c) for c in (output or "") if c.isalpha()]
    if not letters or sum(low<=c<=high for c in letters)/len(letters)<0.65:
        raise ValueError("Translation failed target script validation")
    if not verified_language(output,target_lang):
        raise ValueError("Translation language could not be verified")
    return output.strip()


def is_similar_to_existing(title: str, existing_titles: set | list, threshold: float = 0.45) -> bool:
    """
    Jaccard similarity de-duplicator helper.
    Tokenizes text, discards common stopwords, and compares intersection over union.
    """
    if not title or not title.strip():
        return False

    def clean_and_tokenize(text: str) -> set:
        stopwords = {
            "the", "a", "an", "and", "or", "but", "in", "on", "at", "to", "for",
            "with", "is", "are", "was", "were", "of", "by", "that", "this",
            "these", "those", "it", "its", "from", "on", "about", "against"
        }
        words = re.findall(r'\b\w+\b', text.lower())
        return set(w for w in words if w not in stopwords and len(w) > 2)

    title_words = clean_and_tokenize(title)
    if not title_words:
        return False

    for exist in existing_titles:
        exist_words = clean_and_tokenize(exist)
        if not exist_words:
            continue

        intersection = len(title_words.intersection(exist_words))
        union = len(title_words.union(exist_words))
        if union > 0:
            jaccard = intersection / union
            if jaccard >= threshold:
                return True
    return False


def summarize_text_concise(title: str, description: str = "", content: str = "") -> str:
    """
    Local extractive summarizer parsing text using local sentence splitting rules.
    Returns the first 3 concise sentences.
    """
    text_source = description if description and len(description.strip()) > 30 else content
    if not text_source or not text_source.strip():
        text_source = title

    # Split into sentences
    sentences = re.split(r'(?<=[.!?])\s+', (text_source or "").strip())
    sentences = [s.strip() for s in sentences if len(s.strip()) > 8]

    if not sentences:
        return title or "No summary available."

    # Return first 3 sentences
    return " ".join(sentences[:3])


def get_news_sentiment(title: str, description: str) -> str:
    """
    Lexicon-based news sentiment scoring.
    Returns 'Positive', 'Negative', or 'Neutral'.
    """
    text = ((title or "") + " " + (description or "")).lower()

    negative_words = {
        "kill", "die", "crash", "dead", "arrest", "scam", "crisis", "fire", "threat",
        "clash", "loss", "inflation", "protest", "strike", "court", "accuse", "warn", "suspect"
    }

    positive_words = {
        "win", "gain", "grow", "success", "launch", "develop", "benefit", "celebrate",
        "support", "peace", "summit", "achieve", "rescue", "save", "profit", "boost"
    }

    positive_words.update({"recovery","rescued","recovered","approved"})
    negative_words.update({"deaths","injuries","injured","collapse"})
    signals=set()
    for clause in re.split(r"[.,;!?]|\bbut\b", text):
        tokens = re.findall(r"\b\w+\b",clause)
        for index,word in enumerate(tokens):
            direction = 1 if word in positive_words else -1 if word in negative_words else 0
            if not direction:
                continue
            context=tokens[max(0,index-3):index]
            if any(t in {"no","never","without","not","denies","denied","avoided","prevented"} for t in context):
                continue
            signals.add(direction)
    if signals=={1}: return "Positive"
    if signals=={-1}: return "Negative"
    return "Neutral"
