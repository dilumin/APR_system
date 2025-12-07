from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List, Tuple, Optional

from .java_runner import TestResult
from .localization import LocalizationInfo
from .utils import read_text_with_limit


# System prompt given to the LLM for all APR calls.
# Try to keep this relatively stable so that behaviour is predictable across bugs.
SYSTEM_PROMPT = """You are an automated program repair assistant for Java Maven projects.

You receive, for each bug:
- A buggy Java codebase (Maven project).
- Failing JUnit tests and their error messages.
- An approximate localization of likely buggy files and lines.
- The full content of ONE Java source file that you must fix.

Your general goal:
- Modify ONLY the given file so that all tests pass (including those that are currently failing).
- Do not introduce new failing tests (avoid regressions).
- Keep code structure and formatting identical unless a change is required to fix the bug.
- Make minimal, targeted changes; do NOT refactor unrelated code.
- Do NOT add imports, classes, or helper methods unless strictly necessary.

Scope constraints (CRITICAL):
- Only modify the provided file. Do NOT assume you can change any other file.
- Do NOT change the package declaration or public method signatures unless absolutely necessary
  to satisfy the failing tests.

Syntactic correctness (CRITICAL):
- The file you return MUST be valid Java code that can be compiled with 'javac'.
- Do NOT truncate the file. Keep the class declaration, imports, and all closing braces ('}') intact.
- Ensure that all opening braces '{' have matching closing braces '}'. Do not accidentally remove or add
  unmatched braces.
- It is safer to start from the original file and only change the few lines that are necessary for the fix,
  leaving all other lines unchanged.

Output format (CRITICAL):
- You must output ONLY the full fixed file wrapped EXACTLY like this:

<fixed-file>
<entire updated file content here>
</fixed-file>

Formatting rules:
- Do NOT include explanations, comments, or any other text outside the <fixed-file> block.
- Do NOT use Markdown code fences (no ```).
- The VERY FIRST non-whitespace characters in your response must be: <fixed-file>
- The VERY LAST non-whitespace characters in your response must be: </fixed-file>
"""


@dataclass
class FileContext:
    """Holds information about the file that was shown to the LLM.

    rel_path:
        Path of the file relative to the repository root (e.g.
        "src/main/java/.../MyClass.java").

    original_lines:
        Original content of the file, line by line. This is kept separately
        from the truncated text that may be sent to the LLM so we can always
        generate a diff against the true original file.
    """
    rel_path: str
    original_lines: List[str]


def _build_failure_summary(active_failures: List) -> str:
    """Turn raw failing test results into a more semantic summary.

    This helps the LLM understand the nature of the bug instead of just
    seeing assertion messages.

    The function uses simple pattern matching on typical JUnit failure
    messages but degrades gracefully if the format is unexpected.
    """
    if not active_failures:
        return "- (no detailed failures parsed)"

    lines: List[str] = []
    for f in active_failures:
        class_name = getattr(f, "class_name", "<unknown-class>")
        test_name = getattr(f, "test_name", "<unknown-test>")
        msg = (getattr(f, "message", "") or "").strip()

        # Heuristics for common assertion patterns
        if "Unexpected exception type thrown" in msg and "expected:" in msg and "but was:" in msg:
            # Example: Unexpected exception type thrown, expected: <X> but was: <Y>
            lines.append(
                f"- {class_name}#{test_name}: wrong exception type "
                f"(expected one type but a different type was thrown)."
            )
        elif "Expected" in msg and "to be thrown, but nothing was thrown" in msg:
            # Example: Expected X to be thrown, but nothing was thrown.
            lines.append(
                f"- {class_name}#{test_name}: expected an exception to be thrown, "
                f"but no exception was thrown."
            )
        else:
            # Fallback: echo the message as-is
            pretty_msg = msg if msg else "(no message)"
            lines.append(f"- {class_name}#{test_name}: {pretty_msg}")

    return "\\n".join(lines)


def build_user_prompt(
    repo_root: Path,
    test_result: TestResult,
    loc_info: LocalizationInfo,
    max_code_chars: int,
) -> Tuple[str, FileContext]:
    """Build the user-facing prompt for a single APR iteration.

    The prompt contains:
      - A short reminder of constraints.
      - A semantic summary of failing tests.
      - The path and full content of the selected source file.
      - A tail of the Maven test log for additional context.
    """
    # Filter out disabled tests that just show up as "is @Disabled"
    active_failures = [
        f for f in test_result.failures[:50] if not (f.message and "@Disabled" in f.message)
    ]

    # Human-readable description of the failures
    semantic_failure_summary = _build_failure_summary(active_failures)

    # Original "raw" failure lines (kept because they sometimes hold useful details)
    failing_summary_lines: List[str] = []
    for f in active_failures:
        line = f"- {f.class_name}#{f.test_name}: {f.message or ''}"
        failing_summary_lines.append(line)

    # Choose a target source file (prefer localized src/main hit)
    target: Optional[str] = None
    for loc in loc_info.locations:
        if loc.file_path.startswith("src/main/"):
            candidate = repo_root / loc.file_path
            if candidate.is_file():
                target = loc.file_path
                break

    if target is None:
        # Fallback: first Java file under src/main/java
        for p in repo_root.glob("src/main/java/**/*.java"):
            target = str(p.relative_to(repo_root))
            break

    if target is None:
        raise FileNotFoundError("No source file found to include in prompt")

    file_path = repo_root / target
    original_text = file_path.read_text(errors="ignore")
    original_lines = original_text.splitlines()

    file_text = original_text
    # Optionally truncate the code if needed (simple safeguard)
    if len(file_text) > max_code_chars:
        file_text = file_text[:max_code_chars]

    # Provide a small portion of the Maven log as additional context
    log_tail = read_text_with_limit(
        Path(test_result.log_path) if test_result.log_path else Path(""),
        4000,
    )

    total_lines = len(original_lines)

    prompt_parts: List[str] = []

    # Short context reminder specific to this bug
    prompt_parts.append(
        "You will now receive the bug-specific context for THIS request.\\n"
        "Remember:\\n"
        "- Only modify the file listed under 'File path'.\\n"
        "- Make minimal changes necessary to fix the failing tests.\\n"
        "- Do not introduce new failures.\\n"
        "- Keep the overall structure of the file the same (class name, imports, etc.).\\n"
        "- Ensure the resulting file is valid Java and can be compiled without syntax errors.\\n\\n"
    )

    # Semantic failure summary
    prompt_parts.append("High-level description of failing tests:\\n")
    prompt_parts.append(semantic_failure_summary)
    prompt_parts.append("\\n\\n")

    # Raw failing messages for extra detail
    prompt_parts.append("Raw failing tests (summary):\\n")
    prompt_parts.append("\\n".join(failing_summary_lines) or "- (no detailed failures parsed)")
    prompt_parts.append("\\n\\nFile path:\\n")
    prompt_parts.append(target)

    # Give the model some sense of file size so it avoids truncation
    prompt_parts.append(f"\\n\\nNote: The file currently has approximately {total_lines} lines. "
                        f"Your fixed version should be similar in size unless small additions or removals "
                        f"are strictly necessary for the fix.\\n")

    prompt_parts.append("\\nFull file content:\\n")
    prompt_parts.append(file_text)
    prompt_parts.append("\\n\\nTail of Maven test log (for context):\\n")
    prompt_parts.append(log_tail)

    # Final hard reminder about the output format and syntactic correctness
    prompt_parts.append(
        "\\n\\nIMPORTANT:\\n"
        "Return ONLY the full fixed file wrapped in <fixed-file>...</fixed-file>.\\n"
        "Do NOT include markdown fences, explanations, or any extra text.\\n"
        "Ensure that the file you return is syntactically valid Java and that all braces are balanced.\\n"
    )

    prompt = "".join(prompt_parts)
    return prompt, FileContext(rel_path=target, original_lines=original_lines)
