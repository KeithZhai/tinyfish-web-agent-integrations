# crewai-tinyfish

[TinyFish](https://tinyfish.ai) web search and page reading tools for [CrewAI](https://www.crewai.com) agents.

- `TinyFishSearchTool` searches the web, news or research papers with TinySearch and returns ranked results with title, URL and snippet.
- `TinyFishFetchTool` reads up to 10 URLs with TinyFetch and returns each page's main content as markdown. Pages are rendered in a browser, so JavaScript-heavy sites work. A URL that fails is listed with a reason instead of failing the call.

Works with CrewAI 0.130 and later.

## Install

```bash
pip install crewai-tinyfish
```

Create an API key at [agent.tinyfish.ai/api-keys](https://agent.tinyfish.ai/api-keys) and set it:

```bash
export TINYFISH_API_KEY=your-key
```

## Use

```python
from crewai import Agent, Crew, Task
from crewai_tinyfish import TinyFishFetchTool, TinyFishSearchTool

researcher = Agent(
    role="Researcher",
    goal="Answer questions from sources on the web, with citations",
    backstory="You search first, then read the pages you cite.",
    tools=[TinyFishSearchTool(max_results=5), TinyFishFetchTool()],
)
task = Task(
    description="Compare the main open-source vector databases. Cite sources.",
    expected_output="A short comparison with links",
    agent=researcher,
)
print(Crew(agents=[researcher], tasks=[task]).kickoff())
```

## `TinyFishSearchTool`

The agent passes `query` and, when useful, `domain_type` (`web`, `news`, `research_paper`) and `recency_minutes`. Recency is dropped for research papers.

| Option | Default | Notes |
|---|---|---|
| `api_key` | `TINYFISH_API_KEY` | Never serialized or shown in `repr` |
| `max_results` | `10` | 1 to 10 |
| `purpose` | `None` | Why the crew searches; helps ranking |
| `location`, `language` | `None` | Country code such as `US`, language code such as `en` |
| `include_domains`, `exclude_domains` | `None` | Lists of domains |
| `timeout` | `60` | Seconds |

## `TinyFishFetchTool`

The agent passes `urls` (1 to 10).

| Option | Default | Notes |
|---|---|---|
| `api_key` | `TINYFISH_API_KEY` | |
| `format` | `markdown` | Or `html` |
| `max_characters` | `20000` | Characters kept per page; longer pages are marked `(truncated)`. `None` keeps all |
| `per_url_timeout_ms` | `None` | A slow page fails alone with `timeout` |
| `timeout` | `150` | Seconds |

Failed URLs come back as `Could not read <url>: <code>`, with codes such as `page_not_found`, `timeout`, `bot_blocked`, `login_required` and `empty_content`. Retrying `bot_blocked` or `login_required` unchanged won't help.

Both tools have async versions and send `X-TF-Client-Name: crewai`.

## Development

```bash
pip install -e . -r requirements-dev.txt
make lint
make test
TINYFISH_LIVE_KEY=... make live_test
```

## Links

- [TinySearch reference](https://docs.tinyfish.ai/tinysearch)
- [TinyFetch reference](https://docs.tinyfish.ai/tinyfetch/api/fetch)
- [Docs index for agents](https://docs.tinyfish.ai/llms.txt)
