from __future__ import annotations

from pathlib import Path
from typing import Iterable, List


def read_text_with_limit(path: Path, max_chars: int = 8000) -> str:
    if not path.is_file():
        return ""
    text = path.read_text(errors="ignore")
    if len(text) <= max_chars:
        return text
    return text[-max_chars:]


def concat_files_with_limit(
    repo_root: Path, rel_paths: Iterable[str], max_chars: int = 8000
) -> str:
    chunks: List[str] = []
    remaining = max_chars
    for rel in rel_paths:
        p = repo_root / rel
        if not p.is_file():
            continue
        text = p.read_text(errors="ignore")
        if len(text) > remaining:
            text = text[:remaining]
        chunks.append(f"// FILE: {rel}\n{text}\n")
        remaining -= len(text)
        if remaining <= 0:
            break
    return "\n".join(chunks)
