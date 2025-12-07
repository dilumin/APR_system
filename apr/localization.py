from __future__ import annotations

import json
import re
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import List, Optional

from .java_runner import TestResult


@dataclass
class Location:
    file_path: str
    line: Optional[int] = None
    test_class: Optional[str] = None
    test_name: Optional[str] = None


@dataclass
class LocalizationInfo:
    locations: List[Location]

    def to_json(self) -> str:
        return json.dumps(
            {"locations": [asdict(loc) for loc in self.locations]},
            indent=2,
            sort_keys=True,
        )


STACK_LINE_RE = re.compile(r"\((?P<file>[^()]+\.java):(?P<line>\d+)\)")


def localize_from_logs(repo_root: Path, test_result: TestResult) -> LocalizationInfo:
    """Heuristic localization: scan the Maven log for 'File.java:LINE' patterns."""
    locations: List[Location] = []
    if not test_result.log_path:
        return LocalizationInfo(locations=[])

    log_path = Path(test_result.log_path)
    if not log_path.is_file():
        return LocalizationInfo(locations=[])

    text = log_path.read_text(errors="ignore")

    seen = set()
    for match in STACK_LINE_RE.finditer(text):
        file_name = match.group("file")
        line = int(match.group("line"))
        candidates = list(repo_root.glob(f"**/{file_name}"))
        rel = file_name
        if candidates:
            rel = str(candidates[0].relative_to(repo_root))
        key = (rel, line)
        if key in seen:
            continue
        seen.add(key)
        locations.append(Location(file_path=rel, line=line))

    return LocalizationInfo(locations=locations)
