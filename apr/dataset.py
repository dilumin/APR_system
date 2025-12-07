from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional


@dataclass
class BugSample:
    project_id: str
    bug_id: str
    root: Path

    @property
    def buggy_repo(self) -> Path:
        return self.root / "buggy"

    @property
    def fixed_repo(self) -> Path:
        return self.root / "fixed"

    @property
    def metadata_path(self) -> Path:
        return self.root / "bug_metadata.json"

    @property
    def localization_path(self) -> Path:
        return self.root / "buggy_localization.json"

    @property
    def developer_patch_path(self) -> Path:
        return self.root / "developer_patch.diff"


def discover_bugs(dataset_root: Path) -> List[BugSample]:
    bugs: List[BugSample] = []
    for project_dir in sorted(p for p in dataset_root.iterdir() if p.is_dir()):
        project_id = project_dir.name
        for bug_dir in sorted(p for p in project_dir.iterdir() if p.is_dir()):
            bug_id = bug_dir.name
            bugs.append(BugSample(project_id=project_id, bug_id=bug_id, root=bug_dir))
    return bugs


def get_bug(
    dataset_root: Path, project_id: str, bug_id: str
) -> Optional[BugSample]:
    root = dataset_root / project_id / bug_id
    if not root.is_dir():
        return None
    return BugSample(project_id=project_id, bug_id=bug_id, root=root)
