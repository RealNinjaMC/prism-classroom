import re
from collections import Counter

import numpy as np

from prism.summary.models import LectureSummary, Term

SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
WORD = re.compile(r"[a-z][a-z'-]{2,}")
_STOPWORD_LIST = """about above after again against also because been before being below
    between both
    called could does doing down during each from further have having here into itself just
    like made make many more most much must only other over same should some such than that
    their them then there these they this those through under until very want were what when
    where which while will with would your the and for are but not you all any can had her
    was one our out has his how its may new now see two who did get let put say she too use
    really going know think thing things right okay well something"""
STOPWORDS = frozenset(_STOPWORD_LIST.split())


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in SENTENCE_END.split(text) if s.strip()]


def _words(sentence: str) -> list[str]:
    return [w for w in WORD.findall(sentence.lower()) if w not in STOPWORDS]


class TextRankSummarizer:
    def __init__(self, damping: float = 0.85, iterations: int = 50) -> None:
        self._damping = damping
        self._iterations = iterations

    def summarise(self, text: str, n_points: int = 5, n_terms: int = 6) -> LectureSummary:
        sentences = split_sentences(text)
        if not sentences:
            return LectureSummary()
        tokens = [_words(s) for s in sentences]
        vectors, vocabulary = self._tfidf(tokens)
        scores = self._rank(vectors)
        chosen = sorted(np.argsort(-scores)[:n_points])
        points = [sentences[i] for i in chosen]
        weights = vectors.sum(axis=0)
        terms = [
            Term(term=vocabulary[i], meaning="")
            for i in np.argsort(-weights)
            if len(vocabulary[i]) >= 5
        ][:n_terms]
        overview = " ".join(points[:3])
        return LectureSummary(key_points=points, simple=overview, standard=overview, terms=terms)

    @staticmethod
    def _tfidf(tokens: list[list[str]]) -> tuple[np.ndarray, list[str]]:
        vocabulary = sorted({w for sentence in tokens for w in sentence})
        index = {w: i for i, w in enumerate(vocabulary)}
        matrix = np.zeros((len(tokens), len(vocabulary)))
        for row, sentence in enumerate(tokens):
            for word, count in Counter(sentence).items():
                matrix[row, index[word]] = count
        document_frequency = (matrix > 0).sum(axis=0)
        idf = np.log((1 + len(tokens)) / (1 + document_frequency)) + 1
        return matrix * idf, vocabulary

    def _rank(self, vectors: np.ndarray) -> np.ndarray:
        n = len(vectors)
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        unit = np.divide(vectors, norms, out=np.zeros_like(vectors), where=norms > 0)
        similarity = unit @ unit.T
        np.fill_diagonal(similarity, 0)
        row_sums = similarity.sum(axis=1, keepdims=True)
        transition = np.divide(
            similarity, row_sums, out=np.full_like(similarity, 1 / n), where=row_sums > 0
        )
        scores = np.full(n, 1 / n)
        for _ in range(self._iterations):
            scores = (1 - self._damping) / n + self._damping * transition.T @ scores
        return scores
