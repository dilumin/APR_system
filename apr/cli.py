
from __future__ import annotations

import argparse
from pathlib import Path

from .config import APRConfig
from .dataset import discover_bugs, get_bug
from .pipeline import run_apr_for_bug


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="APR pipeline for GitBug-Java-style dataset")
    p.add_argument("--dataset-root", required=True, help="Path to dataset root")
    p.add_argument("--output-root", default="apr_runs", help="Path to APR output root")
    p.add_argument("--project-id", help="Single project id to run")
    p.add_argument("--bug-id", help="Single bug id to run")
    p.add_argument("--all-bugs", action="store_true", help="Run on all discovered bugs")
    p.add_argument("--k", type=int, default=None, help="Top-k patches per iteration")
    p.add_argument("--max-iters", type=int, default=None, help="Max APR iterations per bug")
    p.add_argument("--test-timeout", type=int, default=None, help="Timeout for mvn test (seconds)")
    p.add_argument("--llm-provider", choices=["ollama", "repairllama"], help="LLM backend to use")
    p.add_argument("--debug", action="store_true", help="Enable verbose APR debug logging")
    return p.parse_args()


def main() -> None:
    args = parse_args()
    dataset_root = Path(args.dataset_root)
    if not dataset_root.is_dir():
        raise SystemExit(f"dataset-root does not exist or is not a directory: {dataset_root}")

    cfg = APRConfig(dataset_root=str(dataset_root), output_root=args.output_root)

    if args.k is not None:
        cfg.k = args.k
    if args.max_iters is not None:
        cfg.max_iters = args.max_iters
    if args.test_timeout is not None:
        cfg.test_timeout = args.test_timeout
    if args.llm_provider is not None:
        cfg.llm_provider = args.llm_provider
    if args.debug:
        cfg.debug = True

    if args.all_bugs:
        bugs = discover_bugs(dataset_root)
        for bug in bugs:
            print(f"[APR] Running APR for {bug.project_id}/{bug.bug_id}")
            run_apr_for_bug(cfg, bug)
        return

    if not (args.project_id and args.bug_id):
        raise SystemExit("Either --all-bugs or both --project-id and --bug-id must be specified")

    bug = get_bug(dataset_root, args.project_id, args.bug_id)
    if not bug:
        raise SystemExit(f"Bug not found under dataset-root: {args.project_id}/{args.bug_id}")

    run_apr_for_bug(cfg, bug)


if __name__ == "__main__":
    main()
