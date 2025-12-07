from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import List, Optional

from junitparser import JUnitXml


@dataclass
class TestFailure:
    class_name: str
    test_name: str
    message: Optional[str] = None


@dataclass
class TestResult:
    status: str  # "ok", "failed", "build_error"
    total: int
    passed: int
    failed: int
    skipped: int
    failures: List[TestFailure]
    log_path: Optional[str] = None

    def to_json(self) -> str:
        d = asdict(self)
        d["failures"] = [asdict(f) for f in self.failures]
        return json.dumps(d, indent=2, sort_keys=True)


def _run_maven(repo_path: Path, timeout: int) -> tuple[int, str]:
    log_path = repo_path / "maven_test.log"
    cmd = ["mvn", "-q", "test", "-DskipTests=false"]
    with open(log_path, "w", encoding="utf-8") as log_file:
        proc = subprocess.run(
            cmd,
            cwd=repo_path,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            timeout=timeout,
        )
    return proc.returncode, str(log_path)


def _collect_surefire_reports(repo_path: Path) -> List[Path]:
    return list(repo_path.glob("**/sure7fire-reports/*.xml".replace("7","")))


def _parse_junit_reports(report_files: List[Path]) -> TestResult:
    total = passed = failed = skipped = 0
    failures: List[TestFailure] = []

    for report in report_files:
        xml = JUnitXml.fromfile(report)
        total += xml.tests
        failed += xml.failures + xml.errors
        skipped += xml.skipped
        passed = total - failed - skipped

        for suite in xml:
            for case in suite:
                if case.result:
                    msg = None
                    if case.result[0].message:
                        msg = str(case.result[0].message)
                    failures.append(
                        TestFailure(
                            class_name=case.classname or suite.name or "",
                            test_name=case.name or "",
                            message=msg,
                        )
                    )

    status = "ok" if failed == 0 else "failed"
    return TestResult(
        status=status,
        total=total,
        passed=passed,
        failed=failed,
        skipped=skipped,
        failures=failures,
    )


def run_java_tests(repo_path: Path, timeout: int) -> TestResult:
    """Run Maven tests in repo_path and return a TestResult."""
    try:
        code, log_path = _run_maven(repo_path, timeout=timeout)
    except subprocess.TimeoutExpired:
        return TestResult(
            status="build_error",
            total=0,
            passed=0,
            failed=0,
            skipped=0,
            failures=[],
            log_path=str(repo_path / "maven_test.log"),
        )

    report_files = _collect_surefire_reports(repo_path)
    if not report_files:
        return TestResult(
            status="build_error",
            total=0,
            passed=0,
            failed=0,
            skipped=0,
            failures=[],
            log_path=log_path,
        )

    result = _parse_junit_reports(report_files)
    result.log_path = log_path
    return result
