"""Tests pour les règles de chaînes de caractères."""
from __future__ import annotations

import re
from math import nextafter

import pytest

from functions.rules import StringalRules


@pytest.mark.parametrize(
    "left, right, expected",
    [
        pytest.param("concordia", "con", True, id="starts_with_true"),
        pytest.param("concordia", "cord", False, id="starts_with_false"),
        pytest.param("concordia", "", True, id="starts_with_empty"),
    ],
)
def test_starts_with(left: str, right: str, expected: bool) -> None:
    """Vérifie le contrat starts_with."""
    assert StringalRules(left, right).starts_with() is expected


@pytest.mark.parametrize(
    "left, right, expected",
    [
        pytest.param("concordia", "dia", True, id="ends_with_true"),
        pytest.param("concordia", "cord", False, id="ends_with_false"),
        pytest.param("concordia", "", True, id="ends_with_empty"),
    ],
)
def test_ends_with(left: str, right: str, expected: bool) -> None:
    """Vérifie le contrat ends_with."""
    assert StringalRules(left, right).ends_with() is expected


@pytest.mark.parametrize(
    "left, right, threshold, expected",
    [
        pytest.param("kitten", "sitting", 4 / 7, True, id="levenshtein_boundary"),
        pytest.param("kitten", "sitting", 0.58, False, id="levenshtein_below_threshold"),
        pytest.param("same", "same", 1.0, True, id="identical_strings"),
        pytest.param("", "", 1.0, True, id="empty_strings"),
        pytest.param("A", "a", 0.5, False, id="case_sensitive"),
    ],
)
def test_string_similarity(left: str, right: str, threshold: float, expected: bool) -> None:
    """Vérifie la similarité normalisée et son seuil inclusif."""
    assert StringalRules(left, right).string_similarity(threshold=threshold) is expected


@pytest.mark.parametrize(
    ("algorithm", "left", "right", "expected"),
    [
        ("jaro_winkler", "MARTHA", "MARHTA", 0.9611111111111111),
        ("jaro_winkler", "DIXON", "DICKSONX", 0.8133333333333332),
        ("jaro_winkler", "A", "a", 0.0),
        ("jaro_winkler", "", "", 1.0),
        ("jaro_winkler", "", "abc", 0.0),
        ("token_set_ratio", "York New", "New York", 1.0),
        ("token_set_ratio", "chat chat noir", "chat noir blanc", 1.0),
        ("token_set_ratio", "ab", "ac", 0.5),
        ("token_set_ratio", "A", "a", 0.0),
        ("token_set_ratio", "", "", 1.0),
        ("token_set_ratio", "", "abc", 0.0),
    ],
)
def test_string_similarity_algorithms_known_scores(
    algorithm: str, left: str, right: str, expected: float
) -> None:
    """Les scores connus sont stables et le seuil reste inclusif."""
    passed, score = StringalRules(left, right).evaluate_similarity(
        threshold=0, algorithm=algorithm
    )
    assert passed
    assert score == pytest.approx(expected, rel=0, abs=1e-12)
    assert StringalRules(left, right).string_similarity(threshold=score, algorithm=algorithm)
    if score < 1:
        assert not StringalRules(left, right).string_similarity(
            threshold=nextafter(score, 1.0), algorithm=algorithm
        )


@pytest.mark.parametrize("threshold", [-0.01, 1.01])
def test_string_similarity_rejects_out_of_range_threshold(threshold: float) -> None:
    """Vérifie que le seuil de similarité reste dans l'intervalle de 0 à 1."""
    with pytest.raises(ValueError, match="compris entre 0 et 1"):
        StringalRules("a", "a").string_similarity(threshold=threshold)


def test_string_similarity_rejects_unknown_algorithm() -> None:
    """Vérifie qu'un algorithme non pris en charge est signalé."""
    with pytest.raises(ValueError, match="non pris en charge"):
        StringalRules("a", "a").string_similarity(threshold=0.5, algorithm="unknown")


@pytest.mark.parametrize(
    "left, right, regex_expression, regex_flags, expected",
    [
        pytest.param("abc123", "xyz456", r"\d+", "", True, id="both_match"),
        pytest.param("abc123", "xyz", r"\d+", "", False, id="only_left_matches"),
        pytest.param("abc", "ABC", "abc", "i", True, id="case_insensitive"),
        pytest.param("abc", "ABC", "abc", "", False, id="case_sensitive"),
    ],
)
def test_regex_match(
    left: str,
    right: str,
    regex_expression: str,
    regex_flags: str,
    expected: bool,
) -> None:
    """Vérifie que la regex est recherchée dans les deux chaînes."""
    assert StringalRules(left, right).regex_match(
        regex_expression=regex_expression,
        regex_flags=regex_flags,
    ) is expected


def test_regex_match_rejects_unknown_flag() -> None:
    """Vérifie qu'un drapeau regex inconnu est signalé."""
    with pytest.raises(ValueError, match="Drapeau regex non pris en charge"):
        StringalRules("a", "a").regex_match(regex_expression="a", regex_flags="z")


def test_regex_match_propagates_invalid_expression() -> None:
    """Vérifie qu'une expression régulière invalide remonte son erreur."""
    with pytest.raises(re.error):
        StringalRules("a", "a").regex_match(regex_expression="[")
