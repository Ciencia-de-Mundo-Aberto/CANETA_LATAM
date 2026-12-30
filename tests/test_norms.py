"""Limits read from pasted author guidelines, in the three languages, without AI."""

import pytest

from caneta import norms

PT = """Diretrizes para autores
A avaliação é feita por pares, em sistema duplo-cego. Os artigos devem ter entre 5.000 e 8.000 palavras, incluindo
referências.
O título deve ter no máximo 15 palavras.
Resumo: de 150 a 250 palavras, em português, inglês e espanhol, seguido de três a cinco palavras-chave.
As resenhas terão até 1.500 palavras.
Informar as fontes de financiamento e declarar conflitos de interesse. É obrigatório o ORCID de todos os autores.
"""
ES = """El resumen no debe superar las 200 palabras y se presentará en español e inglés. Palabras clave: entre 4 y 6.
Extensión máxima del artículo: 50.000 caracteres con espacios. Evaluación por doble ciego.
Se debe declarar el uso de inteligencia artificial."""
EN = """Abstracts of no more than 300 words. Provide up to 6 keywords. Manuscripts should not exceed 7000 words.
Include a data availability statement and author contributions."""


def test_portuguese():
    got = norms.read(PT)
    assert got["limits"] == {"total_words": 8000, "title_words": 15, "abstract_min_words": 150, "abstract_words": 250,
                             "keywords_min": 3, "keywords_max": 5}
    assert sorted(got["languages"]) == ["en", "es", "pt"] and got["blind"]
    assert set(got["statements"]) == {"funding", "conflict", "orcid"}
    assert got["found"]["abstract_words"].startswith("Resumo: de 150 a 250")


def test_spanish():
    got = norms.read(ES)
    assert got["limits"] == {"abstract_words": 200, "keywords_min": 4, "keywords_max": 6, "total_chars": 50000}
    assert sorted(got["languages"]) == ["en", "es"] and got["blind"] and got["statements"] == ["ai_use"]


def test_english():
    got = norms.read(EN)
    assert got["limits"] == {"abstract_words": 300, "keywords_max": 6, "total_words": 7000}
    assert not got["blind"] and set(got["statements"]) == {"data", "contributions"}


@pytest.mark.parametrize("text, limits", [
    ("Resumo\nDeve conter no mínimo 100 e no máximo 200 palavras.", {"abstract_min_words": 100, "abstract_words": 200}),
    ("O resumo do artigo terá até 250 palavras.", {"abstract_words": 250}),
    ("Resumo de até 250 palavras e texto de até 6 000 palavras.", {"abstract_words": 250, "total_words": 6000}),
    ("Até 250 palavras no resumo.", {"abstract_words": 250}),
    ("Mínimo de 3 palavras-chave.", {"keywords_min": 3}),
    ("Citações com mais de 40 palavras vão em bloco.", {}),
    ("A revista foi criada em 1998 e publica 4 números por ano.", {}),
    ("", {})])
def test_wordings(text, limits):
    assert norms.read(text)["limits"] == limits
