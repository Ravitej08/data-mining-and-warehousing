from __future__ import annotations

import re
import unicodedata


_DOI_PREFIX = re.compile(r"^(?:(?:https?://)?(?:dx\.)?doi\.org/|doi:\s*)", re.IGNORECASE)
_DOI = re.compile(r"^10\.\d{4,9}/\S+$", re.IGNORECASE)
_ARXIV_PREFIX = re.compile(r"^(?:(?:https?://)?arxiv\.org/(?:abs|pdf)/|arxiv:\s*)", re.IGNORECASE)
_OPENALEX_ID = re.compile(r"\bW\d+\b", re.IGNORECASE)
_ARXIV_ID = re.compile(r"(?:[a-z][a-z.-]*/)?\d{4}\.\d{4,5}(?:v\d+)?", re.IGNORECASE)
_LEGACY_ARXIV_ID = re.compile(r"[a-z][a-z.-]*/\d{7}(?:v\d+)?", re.IGNORECASE)


def _ascii_fold(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value)
    return "".join(character for character in decomposed if not unicodedata.combining(character))


def normalize_doi(value: str | None) -> str | None:
    if not value:
        return None
    normalized = _DOI_PREFIX.sub("", value.strip()).lower().rstrip(".,;)")
    return normalized if _DOI.fullmatch(normalized) else None


def normalize_arxiv_id(value: str | None) -> str | None:
    if not value:
        return None
    candidate = _ARXIV_PREFIX.sub("", value.strip()).removesuffix(".pdf")
    match = _ARXIV_ID.search(candidate) or _LEGACY_ARXIV_ID.search(candidate)
    if not match:
        return None
    return re.sub(r"v\d+$", "", match.group(0), flags=re.IGNORECASE).lower()


def normalize_openalex_id(value: str | None) -> str | None:
    if not value:
        return None
    match = _OPENALEX_ID.search(value.strip())
    return match.group(0).upper() if match else None


def normalize_title(value: str | None) -> str:
    if not value:
        return ""
    folded = _ascii_fold(value).casefold()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", folded).split())


def normalize_author_name(value: str | None) -> str:
    return normalize_title(value)


def author_name_features(value: str) -> tuple[str, str] | None:
    tokens = normalize_author_name(value).split()
    if len(tokens) < 2:
        return None
    return tokens[0][0], tokens[-1]
