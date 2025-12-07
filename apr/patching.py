from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path
from typing import Tuple


def clone_repo(src: Path, dest: Path) -> None:
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(src, dest)


def _strip_markdown_fences(patch_text: str) -> str:
    lines = patch_text.splitlines()
    cleaned: list[str] = []
    inside_fence = False

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("```"):
            inside_fence = not inside_fence
            continue
        cleaned.append(line)

    return "\n".join(cleaned).strip() + "\n"


def _normalize_unified_diff(patch_text: str) -> str:
    lines = patch_text.splitlines()
    normalized: list[str] = []

    in_hunk = False

    for line in lines:
        if line.startswith("diff --git"):
            in_hunk = False
            normalized.append(line)
            continue
        if line.startswith("--- ") or line.startswith("+++ "):
            in_hunk = False
            normalized.append(line)
            continue
        if line.startswith("@@"):
            in_hunk = True
            normalized.append(line)
            continue

        if in_hunk:
            if not line.startswith((" ", "+", "-")):
                normalized.append(" " + line)
            else:
                normalized.append(line)
        else:
            normalized.append(line)

    return "\n".join(normalized).strip() + "\n"


def _prepare_patch_text(raw_patch_text: str) -> str:
    without_fences = _strip_markdown_fences(raw_patch_text)
    normalized = _normalize_unified_diff(without_fences)
    return normalized


def _run_patch(
    repo_root: Path,
    patch_text: str,
    extra_args: list[str] | None = None,
) -> subprocess.CompletedProcess[bytes]:
    cmd = ["patch", "-p0", "--batch", "--forward", "--fuzz=1"]
    if extra_args:
        cmd.extend(extra_args)

    return subprocess.run(
        cmd,
        cwd=repo_root,
        input=patch_text.encode("utf-8", errors="ignore"),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def apply_unified_diff(repo_root: Path, patch_text: str, debug: bool = False) -> bool:
    prepared = _prepare_patch_text(patch_text)

    if debug:
        dry_run = _run_patch(repo_root, prepared, extra_args=["--dry-run"])
        print("[APR][DEBUG] patch dry-run exit code:", dry_run.returncode)
        if dry_run.stdout:
            print("[APR][DEBUG] patch dry-run stdout:")
            print(dry_run.stdout.decode("utf-8", errors="ignore"))
        if dry_run.stderr:
            print("[APR][DEBUG] patch dry-run stderr:")
            print(dry_run.stderr.decode("utf-8", errors="ignore"))

        if dry_run.returncode != 0:
            return False

    patch_proc = _run_patch(repo_root, prepared)

    if debug:
        if patch_proc.returncode != 0:
            print("[APR][DEBUG] patch command failed")
        else:
            print("[APR][DEBUG] patch command succeeded")
        if patch_proc.stdout:
            print("[APR][DEBUG] patch stdout:")
            print(patch_proc.stdout.decode("utf-8", errors="ignore"))
        if patch_proc.stderr:
            print("[APR][DEBUG] patch stderr:")
            print(patch_proc.stderr.decode("utf-8", errors="ignore"))

    return patch_proc.returncode == 0
