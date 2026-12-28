"""Literature helpers, language instructions, and key encryption."""

from co_scientist.auth.secrets import decrypt_secret, encrypt_secret, key_hint
from co_scientist.i18n import language_instruction, normalize_language
from co_scientist.literature import _from_arxiv
from co_scientist.runtime import validate_base_url
from co_scientist.storage.repos.papers import to_bibtex


def test_language_defaults_to_chinese() -> None:
    assert normalize_language(None) == "zh"
    assert normalize_language("en") == "en"
    assert "Simplified Chinese" in language_instruction("zh")
    assert "English" in language_instruction("en")


def test_arxiv_https_normalization() -> None:
    paper = _from_arxiv({"title": "A", "abs_url": "http://arxiv.org/abs/1234.5678", "year": "2024"})
    assert paper["url"].startswith("https://")
    assert paper["source"] == "arxiv"


def test_secret_roundtrip_and_hint(tmp_path) -> None:
    token = encrypt_secret(tmp_path, "sk-secret-value-9876")
    assert "sk-secret-value-9876" not in token
    assert decrypt_secret(tmp_path, token) == "sk-secret-value-9876"
    assert key_hint("sk-secret-value-9876").endswith("9876")


def test_custom_base_url_rejects_private_hosts() -> None:
    assert validate_base_url("https://api.example.com/v1") == "https://api.example.com/v1"
    try:
        validate_base_url("http://127.0.0.1:8080")
        raise AssertionError("expected rejection")
    except ValueError:
        pass


def test_bibtex_contains_title() -> None:
    bib = to_bibtex({"id": "pap_1", "title": "Test Paper", "authors": ["Ada Lovelace"], "year": 1843, "url": "https://example.org"})
    assert "Test Paper" in bib
    assert bib.startswith("@article{")
