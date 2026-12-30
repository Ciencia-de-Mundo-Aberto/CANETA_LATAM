"""The literature search: the starting query, and telling a failed search from one that found nothing."""

import pytest

from caneta import discovery


@pytest.mark.parametrize("title, intro, query", [
    ("Hidrodinâmica de aquíferos e colunas de substratos poluentes", "", "hidrodinâmica aquíferos colunas substratos"),
    ("Análise do uso de LLM na indústria", "", "LLM indústria"),
    ("Efeito da irrigação sobre mudas nativas: estudo de caso em guarda-chuva", "",
     "irrigação mudas nativas guarda-chuva"),
    ("Evaluación de la calidad del agua en embalses", "", "calidad agua embalses"),
    ("Estudo", "Os hidroides e os poluentes [@silva2021] do porto; o poluente cresce.", "hidroides poluentes porto cresce"),
    ("", "", "")])
def test_suggested_query_has_whole_words(title, intro, query):
    assert discovery.suggest_query(title, intro) == query
