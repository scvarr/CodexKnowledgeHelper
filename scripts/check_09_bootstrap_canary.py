from __future__ import annotations

import argparse
import json
from pathlib import Path


def evaluate(payload: dict) -> tuple[bool, list[str]]:
    failures: list[str] = []
    warnings = payload.get("warnings") or []
    warning_text = "\n".join(str(item) for item in warnings)
    if "Unsupported section family routed to import_artifacts: 09_bootstrap_projection/" in warning_text:
        failures.append("Found unsupported 09_bootstrap_projection family warning.")

    written_files_count = int(payload.get("written_files_count") or 0)
    if written_files_count <= 0:
        failures.append("written_files_count <= 0 for 09_bootstrap_projection canary.")

    mutation = payload.get("mutation_result") or {}
    affected_sections = mutation.get("affected_sections") or []
    if "09_bootstrap_projection" not in affected_sections:
        failures.append("mutation_result.affected_sections does not include 09_bootstrap_projection.")

    return (len(failures) == 0, failures)


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate kb_apply_update_bundle result for 09_bootstrap_projection canary.")
    parser.add_argument("--result-json", type=Path, required=True, help="Path to JSON result from kb_apply_update_bundle.")
    args = parser.parse_args()

    payload = json.loads(args.result_json.read_text(encoding="utf-8-sig"))
    ok, failures = evaluate(payload)
    if ok:
        print("PASS: 09_bootstrap_projection canary gate")
        return 0
    print("FAIL: 09_bootstrap_projection canary gate")
    for item in failures:
        print(f"- {item}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
