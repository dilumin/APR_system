
from __future__ import annotations

import json
import difflib
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from .config import APRConfig
from .dataset import BugSample
from .java_runner import run_java_tests
from .localization import localize_from_logs, LocalizationInfo
from .llm_client import OllamaClient, LLMGenerationRequest
from .repairllama_client import RepairLLaMAClient, RepairLLaMAConfig
from .patching import clone_repo, apply_unified_diff
from .prompt_builder import SYSTEM_PROMPT, build_user_prompt
from .trajectory import APRTrajectory, IterationRecord, CandidateRecord


@dataclass
class APRRunContext:
    cfg: APRConfig
    bug: BugSample
    run_root: Path
    client: OllamaClient


def _score_result(total: int, passed: int) -> int:
    # Simple score: number of passed tests
    return passed


def run_apr_for_bug(cfg: APRConfig, bug: BugSample) -> APRTrajectory:
    run_root = Path(cfg.output_root) / bug.project_id / bug.bug_id
    run_root.mkdir(parents=True, exist_ok=True)

    if cfg.llm_provider.lower() == "repairllama":
        rl_cfg = RepairLLaMAConfig(
            base_model=cfg.repairllama_base_model,
            adapter=cfg.repairllama_adapter,
            max_new_tokens=cfg.repairllama_max_new_tokens,
            temperature=cfg.repairllama_temperature,
            top_p=cfg.repairllama_top_p,
            debug=cfg.debug,
        )
        client = RepairLLaMAClient(rl_cfg)
    else:
        client = OllamaClient(base_url=cfg.ollama_base_url, model=cfg.ollama_model, debug=cfg.debug)
    ctx = APRRunContext(cfg=cfg, bug=bug, run_root=run_root, client=client)

    iterations: List[IterationRecord] = []

    # Initial base: buggy repo
    base_repo = bug.buggy_repo
    if cfg.debug:
        print(f"[APR][DEBUG] Running base tests for {bug.project_id}/{bug.bug_id} at {base_repo}")
    base_result = run_java_tests(base_repo, timeout=cfg.test_timeout)
    (run_root / "iter_000").mkdir(parents=True, exist_ok=True)
    (run_root / "iter_000" / "base_test_result.json").write_text(
        base_result.to_json(), encoding="utf-8"
    )

    if base_result.failed == 0 and base_result.status == "ok":
        traj = APRTrajectory(
            project_id=bug.project_id,
            bug_id=bug.bug_id,
            k=cfg.k,
            max_iters=cfg.max_iters,
            iterations=[],
        )
        traj.save(run_root / "apr_trajectory.json")
        return traj

    current_repo = base_repo
    current_result = base_result

    for it in range(cfg.max_iters):
        iter_dir = run_root / f"iter_{it:03d}"
        iter_dir.mkdir(parents=True, exist_ok=True)
        (iter_dir / "base_test_result.json").write_text(
            current_result.to_json(), encoding="utf-8"
        )

        loc_info: LocalizationInfo = localize_from_logs(current_repo, current_result)
        user_prompt, file_ctx = build_user_prompt(
            current_repo, current_result, loc_info, max_code_chars=cfg.max_patch_tokens
        )
        if cfg.debug:
            print(f"[APR][DEBUG] Iteration {it}: built user prompt ({len(user_prompt)} chars)")

        fixed_file: Optional[str] = None
        if cfg.llm_provider.lower() == "repairllama":
            fixed_file = ctx.client.generate_fixed_file(user_prompt)
        else:
            llm_req = LLMGenerationRequest(
                system_prompt=SYSTEM_PROMPT, user_prompt=user_prompt, k=1
            )
            fixed_file = ctx.client.generate_fixed_file(llm_req)

        candidates: List[CandidateRecord] = []
        cand_dir = iter_dir / "candidate_000"
        patched_repo = cand_dir / "patched_repo"
        cand_dir.mkdir(parents=True, exist_ok=True)
        clone_repo(current_repo, patched_repo)

        if fixed_file:
            target_path = patched_repo / file_ctx.rel_path
            target_path.parent.mkdir(parents=True, exist_ok=True)
            target_path.write_text(fixed_file + ("\n" if not fixed_file.endswith("\n") else ""), encoding="utf-8")

            # Store a diff for inspection (not used for applying)
            original_with_nl = [line + "\n" for line in file_ctx.original_lines]
            fixed_with_nl = [line + "\n" for line in fixed_file.splitlines()]
            diff_lines = difflib.unified_diff(
                original_with_nl,
                fixed_with_nl,
                fromfile=f"a/{file_ctx.rel_path}",
                tofile=f"b/{file_ctx.rel_path}",
                lineterm="",
            )
            diff_text = "\n".join(diff_lines)
            if diff_text and not diff_text.endswith("\n"):
                diff_text += "\n"
            patch_file = cand_dir / "patch.diff"
            patch_file.write_text(diff_text, encoding="utf-8")

            if cfg.debug:
                print(f"[APR][DEBUG] Iteration {it} cand 0: running tests on replaced file")
            tr = run_java_tests(patched_repo, timeout=cfg.test_timeout)
            (cand_dir / "test_result.json").write_text(tr.to_json(), encoding="utf-8")
            score = _score_result(tr.total, tr.passed)
            candidates.append(
                CandidateRecord(
                    index=0,
                    patch_id=f"iter{it}_cand0",
                    patch_path=str(patch_file),
                    variant_repo=str(patched_repo),
                    test_result=tr,
                    score=score,
                )
            )
        else:
            if cfg.debug:
                print(f"[APR][DEBUG] Iteration {it}: no fixed file returned")
            iterations.append(
                IterationRecord(
                    iteration=it,
                    base_repo=str(current_repo),
                    base_test_result=current_result,
                    candidates=[],
                    selected_index=None,
                )
            )
            break

        best_idx = 0 if candidates else None
        best_score = candidates[0].score if candidates else -1

        if cfg.debug:
            print(f"[APR][DEBUG] Iteration {it}: best candidate idx={best_idx} score={best_score}")
        iterations.append(
            IterationRecord(
                iteration=it,
                base_repo=str(current_repo),
                base_test_result=current_result,
                candidates=candidates,
                selected_index=best_idx,
            )
        )

        if best_idx is None:
            break

        best_cand = candidates[0]
        current_repo = Path(best_cand.variant_repo)
        current_result = best_cand.test_result

        if current_result.failed == 0 and current_result.status == "ok":
            if cfg.debug:
                print(f"[APR][DEBUG] Iteration {it}: tests passed, stopping")
            break

    traj = APRTrajectory(
        project_id=bug.project_id,
        bug_id=bug.bug_id,
        k=cfg.k,
        max_iters=cfg.max_iters,
        iterations=iterations,
    )
    traj.save(run_root / "apr_trajectory.json")

    # Write a simple summary log of iteration progress
    summary_lines = []
    for it_rec in iterations:
        base_fail = it_rec.base_test_result.failed
        best_fail = None
        if it_rec.selected_index is not None and it_rec.candidates:
            cand = next((c for c in it_rec.candidates if c.index == it_rec.selected_index), None)
            if cand:
                best_fail = cand.test_result.failed
        summary_lines.append(
            f"iter {it_rec.iteration:03d}: base_failed={base_fail}, "
            f"best_failed={best_fail if best_fail is not None else 'n/a'}"
        )
    (run_root / "apr_summary.log").write_text("\n".join(summary_lines) + "\n", encoding="utf-8")
    return traj
