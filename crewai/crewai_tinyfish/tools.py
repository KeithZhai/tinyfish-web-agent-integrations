"""TinyFish web search and page fetch tools for CrewAI agents."""

import os
from importlib.metadata import PackageNotFoundError, version
from typing import Any, Dict, List, Literal, Optional, Sequence, Type

from crewai.tools import BaseTool, EnvVar
from pydantic import BaseModel, Field, PrivateAttr
from tinyfish import AsyncTinyFish, TinyFish

_INTEGRATION_NAME = "crewai"
_PACKAGE_NAME = "crewai-tinyfish"
MAX_FETCH_URLS = 10

try:
    _PACKAGE_VERSION: Optional[str] = version(_PACKAGE_NAME)
except PackageNotFoundError:
    _PACKAGE_VERSION = None


def _tag_headers(headers: Dict[str, str]) -> Dict[str, str]:
    headers["X-TF-Client-Name"] = _INTEGRATION_NAME
    if _PACKAGE_VERSION:
        headers["X-TF-Client-Version"] = _PACKAGE_VERSION
    return headers


# The SDK otherwise reads TF_CLIENT_NAME from os.environ, which would tag
# every TinyFish client in the process, so tags are set on these clients only.
class _TaggedTinyFish(TinyFish):
    def _build_default_headers(self) -> Dict[str, str]:
        return _tag_headers(super()._build_default_headers())


class _TaggedAsyncTinyFish(AsyncTinyFish):
    def _build_default_headers(self) -> Dict[str, str]:
        return _tag_headers(super()._build_default_headers())


def _join(domains: Optional[Sequence[str]]) -> Optional[str]:
    """The Search API takes domain filters as one comma-separated string."""
    if not domains:
        return None
    return ",".join(d.strip() for d in domains if d and d.strip()) or None


def _env_vars() -> List[EnvVar]:
    return [
        EnvVar(
            name="TINYFISH_API_KEY",
            description="TinyFish API key from https://agent.tinyfish.ai/api-keys",
            required=True,
        )
    ]


class _TinyFishTool(BaseTool):
    api_key: Optional[str] = Field(
        default_factory=lambda: os.getenv("TINYFISH_API_KEY"),
        description="TinyFish API key. Defaults to TINYFISH_API_KEY.",
        exclude=True,
        repr=False,
    )
    timeout: float = Field(default=60.0, description="Seconds per request.")
    package_dependencies: List[str] = Field(default_factory=lambda: ["tinyfish"])
    env_vars: List[EnvVar] = Field(default_factory=_env_vars)

    _client: Optional[TinyFish] = PrivateAttr(default=None)
    _async_client: Optional[AsyncTinyFish] = PrivateAttr(default=None)

    def _key(self) -> str:
        if not self.api_key:
            raise ValueError(
                "TinyFish API key is missing. Set TINYFISH_API_KEY or pass api_key."
            )
        return self.api_key

    def _sync(self) -> TinyFish:
        if self._client is None:
            self._client = _TaggedTinyFish(api_key=self._key(), timeout=self.timeout)
        return self._client

    def _async(self) -> AsyncTinyFish:
        if self._async_client is None:
            self._async_client = _TaggedAsyncTinyFish(
                api_key=self._key(), timeout=self.timeout
            )
        return self._async_client


class TinyFishSearchInput(BaseModel):
    query: str = Field(..., description="What to search for. Plain language works.")
    domain_type: Optional[Literal["web", "news", "research_paper"]] = Field(
        default=None,
        description="web (default), news for dated articles, research_paper"
        " for papers.",
    )
    recency_minutes: Optional[int] = Field(
        default=None,
        ge=1,
        le=5256000,
        description="Only results from the last N minutes: 1440 is a day, 10080 a week."
        " Not for research_paper.",
    )


class TinyFishSearchTool(_TinyFishTool):
    """Search the web with TinySearch: ranked web, news or research-paper results."""

    name: str = "TinyFish Web Search"
    description: str = (
        "Search the web with TinyFish. Returns ranked results, each with title, exact "
        "URL and snippet. Read promising pages with TinyFish Fetch before quoting "
        "them, and cite the exact URLs."
    )
    args_schema: Type[BaseModel] = TinyFishSearchInput
    max_results: int = Field(default=10, ge=1, le=10)
    purpose: Optional[str] = Field(
        default=None, description="Why the crew searches; helps ranking."
    )
    location: Optional[str] = Field(default=None, description="Country code, e.g. US.")
    language: Optional[str] = Field(default=None, description="Language code, e.g. en.")
    include_domains: Optional[List[str]] = None
    exclude_domains: Optional[List[str]] = None

    def _params(
        self, domain_type: Optional[str], recency_minutes: Optional[int]
    ) -> Dict[str, Any]:
        params: Dict[str, Any] = {
            "purpose": self.purpose,
            "location": self.location,
            "language": self.language,
            "include_domains": _join(self.include_domains),
            "exclude_domains": _join(self.exclude_domains),
            "domain_type": domain_type,
        }
        if domain_type != "research_paper":
            params["recency_minutes"] = recency_minutes
        return {k: v for k, v in params.items() if v is not None}

    def _format(self, response: Any) -> str:
        results = list(response.results or [])[: self.max_results]
        if not results:
            return "No results."
        blocks = []
        for r in results:
            line = f"{r.position}. {r.title}\n   URL: {r.url}"
            if getattr(r, "date", None):
                line += f"\n   Date: {r.date}"
            if getattr(r, "publisher", None):
                line += f"\n   Publisher: {r.publisher}"
            blocks.append(f"{line}\n   {r.snippet or ''}".rstrip())
        return "\n".join(blocks)

    def _run(
        self,
        query: str,
        domain_type: Optional[str] = None,
        recency_minutes: Optional[int] = None,
        **kwargs: Any,
    ) -> str:
        response = self._sync().search.query(
            query, **self._params(domain_type, recency_minutes)
        )
        return self._format(response)

    async def _arun(
        self,
        query: str,
        domain_type: Optional[str] = None,
        recency_minutes: Optional[int] = None,
        **kwargs: Any,
    ) -> str:
        response = await self._async().search.query(
            query, **self._params(domain_type, recency_minutes)
        )
        return self._format(response)


class TinyFishFetchInput(BaseModel):
    urls: List[str] = Field(
        ...,
        min_length=1,
        max_length=MAX_FETCH_URLS,
        description="1 to 10 http or https URLs to read.",
    )


class TinyFishFetchTool(_TinyFishTool):
    """Read up to 10 pages with TinyFetch as clean markdown, with per-URL errors."""

    name: str = "TinyFish Fetch"
    description: str = (
        "Read up to 10 web pages with TinyFish and get each page's main content as "
        "markdown. Failed URLs are listed with a reason; do not retry bot_blocked or "
        "login_required unchanged."
    )
    args_schema: Type[BaseModel] = TinyFishFetchInput
    timeout: float = Field(default=150.0, description="Seconds per request.")
    format: Literal["markdown", "html"] = "markdown"
    max_characters: Optional[int] = Field(
        default=20000, description="Characters kept per page. None keeps all."
    )
    per_url_timeout_ms: Optional[int] = Field(default=None, ge=1, le=110000)

    def _kwargs(self) -> Dict[str, Any]:
        kwargs: Dict[str, Any] = {"format": self.format}
        if self.per_url_timeout_ms is not None:
            kwargs["per_url_timeout_ms"] = self.per_url_timeout_ms
        return kwargs

    @staticmethod
    def _unique(urls: List[str]) -> List[str]:
        unique = list(dict.fromkeys(u.strip() for u in urls if u and u.strip()))
        if len(unique) > MAX_FETCH_URLS:
            raise ValueError(f"TinyFetch reads at most {MAX_FETCH_URLS} URLs per call.")
        return unique

    def _format(self, response: Any) -> str:
        parts = []
        failed = [(e.url, e.error) for e in response.errors or []]
        for r in response.results or []:
            text = r.text if isinstance(r.text, str) else None
            if not text:
                failed.insert(0, (r.url, "empty_content"))
                continue
            header = f"URL: {r.url}"
            if r.title:
                header += f"\nTitle: {r.title}"
            limit = self.max_characters
            if limit is not None and len(text) > limit:
                text = text[:limit]
                header += "\n(truncated)"
            parts.append(f"{header}\n\n{text}")
        parts.extend(f"Could not read {url}: {error}" for url, error in failed)
        return "\n\n---\n\n".join(parts) or "No pages."

    def _run(self, urls: List[str], **kwargs: Any) -> str:
        unique = self._unique(urls)
        if not unique:
            return "No pages."
        return self._format(self._sync().fetch.get_contents(unique, **self._kwargs()))

    async def _arun(self, urls: List[str], **kwargs: Any) -> str:
        unique = self._unique(urls)
        if not unique:
            return "No pages."
        response = await self._async().fetch.get_contents(unique, **self._kwargs())
        return self._format(response)
