"""Pairs club names across sources: official (Transfermarkt) vs short (ESPN, TheSportsDB)."""

import re
from collections import Counter
from itertools import groupby
from operator import itemgetter
from typing import ClassVar
lazy import difflib  # type: ignore[syntax]

from bot.data.football.football_team_prefixes import CLUB_PREFIXES
from bot.domain.shared.text import strip_accents


class TeamNameMatcher:
    MIN_SCORE: ClassVar[float] = 0.25
    _PREFIX_MIN_LEN: ClassVar[int] = 4
    _WORD_RE: ClassVar[re.Pattern[str]] = re.compile(r'[^\W\d_]{2,}')

    @classmethod
    def best(cls, name: str, candidates: list[str]) -> str | None:
        return cls.pair([name], candidates).get(name)

    @classmethod
    def pair(cls, names: list[str], candidates: list[str]) -> dict[str, str]:
        scored = sorted(
            (
                (cls._score(name, candidate), name, candidate)
                for name in names
                for candidate in candidates
            ),
            key=itemgetter(0),
            reverse=True,
        )
        pairs: dict[str, str] = {}
        settled: set[str] = set()
        taken: set[str] = set()
        for (overlap, _), tied in groupby(scored, key=itemgetter(0)):
            if overlap < cls.MIN_SCORE:
                break
            open_pairs = [
                (name, candidate)
                for _, name, candidate in tied
                if name not in settled and candidate not in taken
            ]
            pairs.update(cls._untied(open_pairs))
            settled.update(name for name, _ in open_pairs)
            taken.update(candidate for _, candidate in open_pairs)
        return pairs

    @staticmethod
    def _untied(open_pairs: list[tuple[str, str]]) -> dict[str, str]:
        # Nothing in an exact tie is paired, now or at a weaker score: either would be a guess.
        name_counts = Counter(name for name, _ in open_pairs)
        candidate_counts = Counter(candidate for _, candidate in open_pairs)
        return {
            name: candidate
            for name, candidate in open_pairs
            if name_counts[name] == 1 and candidate_counts[candidate] == 1
        }

    @classmethod
    def _score(cls, name: str, candidate: str) -> tuple[float, float]:
        left, right = cls._tokens(name), cls._tokens(candidate)
        overlap = len(left & right) / len(left | right) if left and right else 0.0
        if overlap < cls.MIN_SCORE and cls._related(left, right):
            overlap = cls.MIN_SCORE
        ratio = difflib.SequenceMatcher(None, name.lower(), candidate.lower()).ratio()
        return overlap, ratio

    @classmethod
    def _tokens(cls, name: str) -> set[str]:
        words = set(cls._WORD_RE.findall(strip_accents(name.lower())))
        return words - CLUB_PREFIXES or words

    @classmethod
    def _related(cls, left: set[str], right: set[str]) -> bool:
        if left and right and (left <= right or right <= left):
            return True
        return any(
            a.startswith(b) or b.startswith(a)
            for a in left
            if len(a) >= cls._PREFIX_MIN_LEN
            for b in right
            if len(b) >= cls._PREFIX_MIN_LEN
        )
