import json
import os

import httpx
import pytest

from crewai_tinyfish import TinyFishFetchTool, TinyFishSearchTool

SEARCH_BODY = {
    "query": "q",
    "page": 0,
    "total_results": 2,
    "results": [
        {
            "position": 1,
            "site_name": "a.com",
            "title": "A",
            "snippet": "first",
            "url": "https://a.com/x",
        },
        {
            "position": 2,
            "site_name": "b.com",
            "title": "B",
            "snippet": "second",
            "url": "https://b.com/y",
            "date": "2026-01-02",
            "publisher": "B News",
        },
    ],
}
FETCH_BODY = {
    "results": [
        {
            "url": "https://a.com/x",
            "title": "A",
            "text": "# A page",
            "format": "markdown",
        },
        {"url": "https://c.com", "text": None, "format": "markdown"},
    ],
    "errors": [{"url": "https://b.com/y", "error": "page_not_found"}],
}


@pytest.fixture(autouse=True)
def _key(monkeypatch):
    monkeypatch.setenv("TINYFISH_API_KEY", "test-key")


@pytest.fixture
def transport(monkeypatch):
    def install(body, status=200):
        requests = []

        def handler(request):
            requests.append(request)
            return httpx.Response(status, json=body)

        real, real_async = httpx.Client, httpx.AsyncClient
        monkeypatch.setattr(
            httpx,
            "Client",
            lambda *a, **k: real(
                *a, **{**k, "transport": httpx.MockTransport(handler)}
            ),
        )
        monkeypatch.setattr(
            httpx,
            "AsyncClient",
            lambda *a, **k: real_async(
                *a, **{**k, "transport": httpx.MockTransport(handler)}
            ),
        )
        return requests

    return install


def test_search_params_headers_and_text(transport):
    reqs = transport(SEARCH_BODY)
    tool = TinyFishSearchTool(
        location="US", include_domains=["a.com", " b.com "], purpose="brief"
    )
    out = tool.run(query="eu ai act", domain_type="news", recency_minutes=1440)
    p = reqs[0].url.params
    assert reqs[0].url.host == "api.search.tinyfish.ai"
    assert p["query"] == "eu ai act" and p["domain_type"] == "news"
    assert p["include_domains"] == "a.com,b.com" and p["location"] == "US"
    assert p["recency_minutes"] == "1440" and p["purpose"] == "brief"
    assert reqs[0].headers["X-TF-Client-Name"] == "crewai"
    assert reqs[0].headers["X-API-Key"] == "test-key"
    assert "URL: https://a.com/x" in out
    assert "Date: 2026-01-02" in out and "Publisher: B News" in out


def test_search_max_results_and_research_papers(transport):
    reqs = transport(SEARCH_BODY)
    out = TinyFishSearchTool(max_results=1).run(
        query="q", domain_type="research_paper", recency_minutes=60
    )
    assert "recency_minutes" not in reqs[0].url.params
    assert "https://b.com/y" not in out


def test_search_empty(transport):
    transport({"query": "q", "page": 0, "total_results": 0, "results": []})
    assert TinyFishSearchTool().run(query="q") == "No results."


async def test_search_async(transport):
    reqs = transport(SEARCH_BODY)
    out = await TinyFishSearchTool()._arun(query="q")
    assert "URL: https://a.com/x" in out
    assert reqs[0].headers["X-TF-Client-Name"] == "crewai"


def test_fetch_text_and_failures(transport):
    reqs = transport(FETCH_BODY)
    out = TinyFishFetchTool(per_url_timeout_ms=30000).run(
        urls=["https://a.com/x", "https://b.com/y", "https://c.com", "https://a.com/x"]
    )
    body = json.loads(reqs[0].content)
    assert body["urls"] == ["https://a.com/x", "https://b.com/y", "https://c.com"]
    assert body["format"] == "markdown" and body["per_url_timeout_ms"] == 30000
    assert reqs[0].headers["X-TF-Client-Name"] == "crewai"
    assert "# A page" in out
    assert "Could not read https://c.com: empty_content" in out
    assert "Could not read https://b.com/y: page_not_found" in out


def test_fetch_truncates(transport):
    transport(
        {
            "results": [
                {"url": "https://a.com", "text": "x" * 50, "format": "markdown"}
            ],
            "errors": [],
        }
    )
    out = TinyFishFetchTool(max_characters=10).run(urls=["https://a.com"])
    assert "(truncated)" in out and "x" * 11 not in out


def test_fetch_limit():
    with pytest.raises(ValueError, match="at most 10"):
        TinyFishFetchTool()._run(urls=[f"https://a.com/{i}" for i in range(11)])


def test_missing_key(monkeypatch):
    monkeypatch.delenv("TINYFISH_API_KEY")
    with pytest.raises(ValueError, match="API key is missing"):
        TinyFishSearchTool()._run(query="q")


def test_key_not_serialized():
    dumped = str(TinyFishSearchTool(api_key="secret-123").model_dump())
    assert "secret-123" not in dumped
    assert "secret-123" not in repr(TinyFishSearchTool(api_key="secret-123"))


def test_schemas_for_the_model():
    search = TinyFishSearchTool().to_structured_tool()
    assert set(search.args_schema.model_json_schema()["properties"]) == {
        "query",
        "domain_type",
        "recency_minutes",
    }
    fetch = TinyFishFetchTool().to_structured_tool()
    assert "urls" in fetch.args_schema.model_json_schema()["properties"]


@pytest.mark.live
@pytest.mark.skipif(
    not os.getenv("TINYFISH_LIVE_KEY"), reason="needs TINYFISH_LIVE_KEY"
)
def test_live():
    key = os.environ["TINYFISH_LIVE_KEY"]
    found = TinyFishSearchTool(api_key=key, max_results=3).run(query="CrewAI tools")
    assert "URL: http" in found
