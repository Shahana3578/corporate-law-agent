import logging
import os
from dataclasses import dataclass
from pathlib import Path

log = logging.getLogger(__name__)
DATA_DIR = Path(__file__).resolve().parent.parent / "data"


class ConfigError(RuntimeError):
    pass


@dataclass(frozen=True)
class Settings:
    llm_provider: str
    llm_model: str
    llm_api_key: str
    search_provider: str
    search_api_key: str
    price_in: float
    price_out: float
    chroma_dir: str
    top_k: int
    budget_s: float = 150
    rpm: int = 14

    @property
    def offline(self) -> bool:
        return self.llm_provider == "offline"


def load_settings() -> Settings:
    env = os.environ.get
    llm = env("LLM_PROVIDER", "").strip().lower()
    search = env("SEARCH_PROVIDER", "").strip().lower()
    if not llm and not search:
        # Default: Gemini with Tavily when both keys are set, otherwise the demo.
        both = env("GEMINI_API_KEY", "") and env("TAVILY_API_KEY", "")
        llm, search = ("gemini", "tavily") if both else ("offline", "recorded")
        if not both and (env("GEMINI_API_KEY", "") or env("TAVILY_API_KEY", "")):
            log.warning("Only one of GEMINI_API_KEY and TAVILY_API_KEY is set. Running in demo mode.")
    llm, search = llm or "offline", search or "recorded"
    keys = {"gemini": env("GEMINI_API_KEY", ""), "openai": env("OPENAI_API_KEY", ""), "offline": ""}
    search_keys = {"tavily": env("TAVILY_API_KEY", ""), "serpapi": env("SERPAPI_API_KEY", ""), "recorded": ""}
    if llm not in keys:
        raise ConfigError(f"LLM_PROVIDER must be one of {sorted(keys)}, not {llm!r}")
    if search not in search_keys:
        raise ConfigError(f"SEARCH_PROVIDER must be one of {sorted(search_keys)}, not {search!r}")
    if llm != "offline" and not keys[llm]:
        raise ConfigError(f"LLM_PROVIDER={llm} needs {llm.upper()}_API_KEY")
    if search != "recorded" and not search_keys[search]:
        raise ConfigError(f"SEARCH_PROVIDER={search} needs {search.upper()}_API_KEY")
    if llm == "offline" and search != "recorded":
        raise ConfigError("Live search needs an LLM to read the pages. Set LLM_PROVIDER to gemini or openai.")
    model = env("LLM_MODEL", "") or {"gemini": "gemini-3.5-flash-lite", "openai": "", "offline": "offline-recorded"}[llm]
    if not model:
        raise ConfigError("LLM_PROVIDER=openai needs LLM_MODEL")
    return Settings(llm, model, keys[llm], search, search_keys[search],
                    float(env("LLM_PRICE_IN_PER_M", "") or 0), float(env("LLM_PRICE_OUT_PER_M", "") or 0),
                    env("CHROMA_DIR", ""), int(env("TOP_K", "") or 6),
                    float(env("RESEARCH_BUDGET_SECONDS", "") or 150), int(env("LLM_REQUESTS_PER_MINUTE", "") or 14))
