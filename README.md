# APR GitBug Java Runner

Minimal research-oriented Automated Program Repair (APR) pipeline for a GitBug-Java-style dataset.

## Dataset layout

Expected dataset structure:

```text
DATASET_ROOT/
  <PROJECT_ID>/
    <BUG_ID>/
      buggy/                  # Java project (Maven)
      fixed/                  # optional
      bug_metadata.json       # optional
      buggy_localization.json # optional (from GitBug-Java)
      developer_patch.diff    # optional
```

Example:

```text
/Users/you/gitbug_dataset_test/
  AuthMe-ConfigMe/
    AuthMe-ConfigMe-7bf10c513479/
      buggy/
      fixed/
      bug_metadata.json
      buggy_localization.json
      developer_patch.diff
```

## Setup

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# then edit .env to set OLLAMA_BASE_URL, OLLAMA_MODEL, etc.
```

## Run APR on a single bug

```bash
python -m apr.cli   --dataset-root /path/to/gitbug_dataset_test   --project-id AuthMe-ConfigMe   --bug-id AuthMe-ConfigMe-7bf10c513479   --k 3   --max-iters 5
```

Outputs under:

```text
apr_runs/
  AuthMe-ConfigMe/
    AuthMe-ConfigMe-7bf10c513479/
      iter_000/
        base_test_result.json
        candidate_000/
          patched_repo/...
          test_result.json
          maven_test.log
        ...
      iter_001/
        ...
      apr_trajectory.json
```

## Run APR on all bugs

```bash
python -m apr.cli   --dataset-root /path/to/gitbug_dataset_test   --all-bugs   --k 3   --max-iters 5
```

## Notes

- Uses Maven for tests (`mvn test`).
- Uses Ollama HTTP API (`/api/chat`) to generate git diffs.
- Trajectory JSON tracks every iteration, candidate, and test result.
- This is a research skeleton—tweak prompts, ranking, etc. as needed.

python -m apr \
 --dataset-root "$(pwd)" \
 --project-id AuthMe-ConfigMe \
 --bug-id AuthMe-ConfigMe-7bf10c513479 \
 --k 3 \
 --max-iters 1 --debug --llm-provider repairllama
