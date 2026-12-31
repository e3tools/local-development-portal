"""How much two titles of needs look alike (accents, apostrophes, small words ignored)."""

import re
import unicodedata
from difflib import SequenceMatcher

STOPWORDS = {
    "de", "du", "des", "la", "le", "les", "l", "un", "une", "et", "à",
    "a", "au", "aux", "d", "en", "pour", "sur", "dans", "avec", "plus",
}


def normalize_text(s):
    s = str(s or "")
    s = s.replace("’", "'").replace("ʼ", "'").replace("‘", "'").replace("`", "'")
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    s = s.lower()
    s = re.sub(r"[^a-z0-9' ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def tokenize(s):
    return [t for t in normalize_text(s).split() if t not in STOPWORDS and len(t) > 1]


def jaccard(a_tokens, b_tokens):
    a, b = set(a_tokens), set(b_tokens)
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def similarity(title_a, title_b):
    norm_a, norm_b = normalize_text(title_a), normalize_text(title_b)
    tok_a, tok_b = tokenize(title_a), tokenize(title_b)
    return max(jaccard(tok_a, tok_b), SequenceMatcher(None, norm_a, norm_b).ratio())
