
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import List, Optional

import re

import requests


@dataclass
class LLMGenerationRequest:
    system_prompt: str
    user_prompt: str
    k: int = 3


class OllamaClient:
    def __init__(self, base_url: str | None = None, model: str | None = None, debug: bool = False):
        self.base_url = base_url or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
        self.model = model or os.getenv("OLLAMA_MODEL", "llama3.1")
        self.debug = debug

    def generate_patches(self, req: LLMGenerationRequest) -> List[str]:
        url = f"{self.base_url.rstrip('/')}/api/chat"
        messages = [
            {"role": "system", "content": req.system_prompt},
            {"role": "user", "content": req.user_prompt},
        ]
        body = {
            "model": self.model,
            "messages": messages,
            "stream": False,
        }
        if self.debug:
            print("[APR][DEBUG] Sending LLM request")
            print(f"[APR][DEBUG]   url: {url}")
            print(f"[APR][DEBUG]   model: {self.model}")
            print("[APR][DEBUG]   system prompt:")
            print(req.system_prompt)
            print("[APR][DEBUG]   user prompt:")
            print(req.user_prompt)
        resp = requests.post(url, json=body, timeout=600)
        resp.raise_for_status()
        data = resp.json()

        content = ""
        if isinstance(data.get("message", {}).get("content"), list):
            # Newer Ollama returns list of segments
            content = "".join(seg.get("text", "") for seg in data["message"]["content"])
        else:
            content = data.get("message", {}).get("content", "") or data.get("message", "")
        if self.debug:
            print("[APR][DEBUG] Raw LLM response content:")
            print(content)

        # Very simple splitter: assume patches separated by \n---PATCH i--- markers or ```diff blocks
        parts: List[str] = []
        current = []
        in_diff = False
        for line in content.splitlines():
            if line.strip().startswith("```"):
                if in_diff:
                    # closing
                    in_diff = False
                    if current:
                        parts.append("\n".join(current).strip())
                        current = []
                else:
                    if "diff" in line:
                        in_diff = True
                continue
            if in_diff:
                current.append(line)
        if current:
            parts.append("\n".join(current).strip())

        # Fallback: no fenced blocks, treat entire content as one patch
        if not parts and content.strip():
            parts = [content.strip()]

        return [p for p in parts if p.strip()][: req.k]

    def generate_fixed_snippet(self, req: LLMGenerationRequest) -> Optional[str]:
        # Not used in diff mode
        return None

    def generate_fixed_file(self, req: LLMGenerationRequest) -> Optional[str]:
        url = f"{self.base_url.rstrip('/')}/api/chat"
        messages = [
            {"role": "system", "content": req.system_prompt},
            {"role": "user", "content": req.user_prompt},
        ]
        body = {
            "model": self.model,
            "messages": messages,
            "stream": False,
        }
        if self.debug:
            print("[APR][DEBUG] Ollama prompt (system+user):")
            print(req.system_prompt)
            print(req.user_prompt)
        resp = requests.post(url, json=body, timeout=600)
        resp.raise_for_status()
        data = resp.json()

        content = ""
        if isinstance(data.get("message", {}).get("content"), list):
            content = "".join(seg.get("text", "") for seg in data["message"]["content"])
        else:
            content = data.get("message", {}).get("content", "") or data.get("message", "")
        if self.debug:
            print("[APR][DEBUG] Ollama raw response:")
            print(content)

        match = re.search(r"<fixed-file>\s*(.*?)\s*</fixed-file>", content, re.DOTALL)
        if match:
            return match.group(1).strip()
        return None
