
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from .java_runner import TestResult


@dataclass
class CandidateRecord:
    index: int
    patch_id: str
    patch_path: str
    variant_repo: str
    test_result: TestResult
    score: int


@dataclass
class IterationRecord:
    iteration: int
    base_repo: str
    base_test_result: TestResult
    candidates: List[CandidateRecord]
    selected_index: Optional[int]


@dataclass
class APRTrajectory:
    project_id: str
    bug_id: str
    k: int
    max_iters: int
    iterations: List[IterationRecord]

    def to_dict(self):
        def tr_to_dict(tr: TestResult):
            d = tr.__dict__.copy()
            d["failures"] = [f.__dict__ for f in tr.failures]
            return d

        return {
            "project_id": self.project_id,
            "bug_id": self.bug_id,
            "k": self.k,
            "max_iters": self.max_iters,
            "iterations": [
                {
                    "iteration": it.iteration,
                    "base_repo": it.base_repo,
                    "base_test_result": tr_to_dict(it.base_test_result),
                    "selected_index": it.selected_index,
                    "candidates": [
                        {
                            "index": c.index,
                            "patch_id": c.patch_id,
                            "patch_path": c.patch_path,
                            "variant_repo": c.variant_repo,
                            "score": c.score,
                            "test_result": tr_to_dict(c.test_result),
                        }
                        for c in it.candidates
                    ],
                }
                for it in self.iterations
            ],
        }

    def save(self, path: Path) -> None:
        path.write_text(json.dumps(self.to_dict(), indent=2, sort_keys=True))
