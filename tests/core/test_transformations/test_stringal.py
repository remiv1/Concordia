"""Tests for the string type transformation."""
from __future__ import annotations

import re

import pytest

from functions.transformation import StringalTransfo, get_class_and_method

@pytest.mark.parametrize(
    "method, value, params, expected",
    [
        pytest.param("strip", "   hello  ", {}, "hello", id="strip complet"),
        pytest.param("lstrip", "   hello  ", {}, "hello  ", id="strip gauche"),
        pytest.param("rstrip", "   hello  ", {}, "   hello", id="strip droite"),
        pytest.param("lower", "HELLO", {}, "hello", id="minuscules"),
        pytest.param("upper", "hello", {}, "HELLO", id="majuscules"),
        pytest.param("capitalize", "hello", {}, "Hello", id="capitalisation"),
        pytest.param("casefold", "HELLO Straße", {}, "hello strasse", id="fold des minuscules"),
        pytest.param(
            "replace",
            "hello world",
            {"old": "world", "new": "there"},
            "hello there",
            id="remplacement",
        ),
        pytest.param(
            "regex_replace",
            "hello world 987",
            {"pattern": "[0-9]{1,3}", "replacement": "[old-numerical]"},
            "hello world [old-numerical]",
            id="remplacement regex",
        ),
        pytest.param(
            "regex_replace",
            "hello world1",
            {"pattern": "[0-9]{2,3}", "replacement": "[old-numerical]"},
            "hello world1",
            id="remplacement regex sans correspondance",
        ),
        pytest.param(
            "remove_prefix",
            "unittest",
            {"prefix": "unit"},
            "test",
            id="suppression prefix",
        ),
        pytest.param("remove_prefix", "test", {"prefix": ""}, "test", id="prefix vide"),
        pytest.param("remove_prefix", "test", {"prefix": "test"}, "", id="prefix complet"),
        pytest.param("remove_prefix", "test", {"prefix": "anchor"}, "test", id="prefix inexistant"),
        pytest.param(
            "remove_suffix",
            "unittest",
            {"suffix": "test"},
            "unit",
            id="suppression suffix",
        ),
        pytest.param("remove_suffix", "test", {"suffix": ""}, "test", id="suffix vide"),
        pytest.param("remove_suffix", "test", {"suffix": "test"}, "", id="suffix complet"),
        pytest.param("remove_suffix", "test", {"suffix": "anchor"}, "test", id="suffix inexistant"),
        pytest.param(
            "substring",
            "hello world",
            {"start": 6, "end": 11},
            "world",
            id="sous-chaîne",
        ),
        pytest.param(
            "substring",
            "hello world",
            {"start": 0, "end": -1},
            "hello worl",
            id="indices négatifs et nuls",
        ),
        pytest.param(
            "substring",
            "hello",
            {"start": 6, "end": -7},
            "",
            id="indices positionnels absents dans la chaîne",
        ),
        pytest.param(
            "normalize_whitespace",
            "   hello   world   ",
            {},
            "hello world",
            id="normalisation espaces",
        ),
        pytest.param(
            "normalize_whitespace",
            "hello\tworld",
            {},
            "hello world",
            id="normalisation tabulation",
        ),
        pytest.param(
            "normalize_whitespace",
            "hello\nworld",
            {},
            "hello world",
            id="normalisation saut de ligne",
        ),
        pytest.param(
            "normalize_whitespace",
            " hello \n\t  world  ",
            {},
            "hello world",
            id="normalisation espaces multiples",
        ),
        pytest.param(
            "remove_accents",
            "ÀÉÎÖÙ",
            {},
            "AEIOU",
            id="suppression accents",
        ),
        pytest.param(
            "alphanumeric_only",
            "abc123!@#éä",
            {},
            "abc123",
            id="alphanumérique uniquement",
        ),
    ],
)

def test_stringal(method: str, value: str, params: dict[str, str | int], expected: str):
    """Test the Stringal transformations."""
    cls, method_name = get_class_and_method(method)
    assert cls == StringalTransfo
    assert method_name == method
    assert getattr(StringalTransfo(value), method)(**params) == expected

def test_regex_replace_raises_on_invalid_pattern():
    """Test that regex_replace rejects invalid patterns."""
    with pytest.raises(re.PatternError):
        StringalTransfo("hello world").regex_replace(pattern="[", replacement="")
