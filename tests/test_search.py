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


@pytest.fixture
def results(monkeypatch):
    """The page a search leads to, for a given answer of the search tool."""
    from fastapi.testclient import TestClient
    from test_app import wait_job

    from caneta import project as store
    from caneta.app import create_app

    client, proj = TestClient(create_app()), store.create("Busca")

    def page(papers, errors):
        monkeypatch.setattr(discovery, "search", lambda *a, **k: {"returned": len(papers), "errors": errors, "papers": papers})
        nxt = wait_job(client, client.post(f"/p/{proj.slug}/search", data={"query": "hidroides"}).text)
        return client.get(nxt).text

    page.client, page.slug = client, proj.slug
    return page


PAPER = {"title": "Hidroides", "authors": [], "journal": "X", "found_in": ["doaj"]}


def test_failed_search_does_not_say_nothing_was_found(results):
    page = results([], ["scielo: scielo articlemeta returned HTTP 503", "doaj: doaj request failed: ConnectError"])
    assert "Nada encontrado" not in page and "não responderam: SciELO, DOAJ" in page and "HTTP 503" in page
    assert 'value="hidroides"' in page  # ready to try again


def test_partial_search_says_the_list_may_be_incomplete(results):
    page = results([PAPER], ["scielo: doaj returned HTTP 429"])
    assert "Hidroides" in page and "pode estar incompleta" in page and "SciELO" in page


def test_search_that_found_nothing_says_so(results):
    page = results([], [])
    assert "Nada encontrado com esses termos" in page and "não responderam" not in page


def test_result_of_an_earlier_session_goes_back_to_the_search(results):
    r = results.client.get(f"/p/{results.slug}/search/0123456789ab", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"].endswith("/references")
