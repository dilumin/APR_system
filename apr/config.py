from __future__ import annotations

import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()


def _env_bool(name: str, default: str = "false") -> bool:
    return os.getenv(name, default).strip().lower() in {"1", "true", "yes", "on"}


@dataclass
class APRConfig:
    dataset_root: str
    output_root: str = "apr_runs"
    k: int = int(os.getenv("APR_K", "3"))
    max_iters: int = int(os.getenv("APR_MAX_ITERS", "5"))
    test_timeout: int = int(os.getenv("APR_TEST_TIMEOUT", "900"))
    max_patch_tokens: int = int(os.getenv("APR_MAX_PATCH_TOKENS", "8000"))

    llm_provider: str = os.getenv("APR_LLM_PROVIDER", "ollama")
    ollama_base_url: str = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    ollama_model: str = os.getenv("OLLAMA_MODEL", "llama3.1")
    debug: bool = _env_bool("APR_DEBUG")

    repairllama_base_model: str = os.getenv("REPAIRLLAMA_BASE_MODEL", "codellama/CodeLlama-7b-hf")
    repairllama_adapter: str = os.getenv("REPAIRLLAMA_ADAPTER", "ASSERT-KTH/RepairLLaMA-IR1-OR4")
    repairllama_max_new_tokens: int = int(os.getenv("REPAIRLLAMA_MAX_NEW_TOKENS", "512"))
    repairllama_temperature: float = float(os.getenv("REPAIRLLAMA_TEMPERATURE", "0.7"))
    repairllama_top_p: float = float(os.getenv("REPAIRLLAMA_TOP_P", "0.95"))
