#!/usr/bin/env python3
"""Verify proof manifests against runtime results or direct Foundry execution and emit verification JSON."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path

from models import write_json


PASS_STATES = {"passed", "pass", "verified", "ok", "success"}
FAIL_STATES = {"failed", "fail", "rejected", "error", "timeout"}
PLACEHOLDER_MARKERS = (
    "proof scaffold placeholder",
    "implement exploit sequence",
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", help="Path to proof-manifest.json emitted by generate_foundry_scaffolds.py.")
    parser.add_argument(
        "--results",
        help="Optional runtime results JSON. Expected shape: {\"results\": [{...}]} or {\"candidate-id\": {...}}.",
    )
    parser.add_argument(
        "--execute-foundry",
        action="store_true",
        help="Execute generated proof contracts with forge test when no external result is present.",
    )
    parser.add_argument(
        "--output",
        help="Path to write verification JSON. Defaults to <manifest-dir>/verification-report.json.",
    )
    return parser.parse_args()


def load_json(path: Path | None) -> dict:
    if path is None:
        return {}
    return json.loads(path.read_text())


def normalize_results(payload: dict) -> dict[str, dict]:
    if not payload:
        return {}
    if "results" in payload and isinstance(payload["results"], list):
        normalized = {}
        for item in payload["results"]:
            candidate_id = item.get("candidate_id")
            if candidate_id:
                normalized[candidate_id] = item
        return normalized
    return {key: value for key, value in payload.items() if isinstance(value, dict)}


def classify_result(entry: dict) -> tuple[str, list[str]]:
    status = str(entry.get("status", "")).strip().lower()
    blockers = entry.get("blocking_gaps", []) or []
    if status in PASS_STATES:
        return "verified", []
    if status in FAIL_STATES:
        return "rejected", blockers or ["runtime execution did not pass"]
    return "unverified", blockers or ["no runtime pass result supplied"]


def classify_failure_mode(proof: dict, runtime: dict, blockers: list[str]) -> str:
    text = " ".join(
        [
            proof.get("target_end_state", ""),
            proof.get("exploit_hypothesis", ""),
            " ".join(proof.get("fronts", [])),
            " ".join(blockers),
            " ".join(runtime.get("notes", [])),
            str(runtime.get("status", "")),
        ]
    ).lower()
    if any(term in text for term in ("auth", "authority", "onlyowner", "govern", "admin", "role", "privilege")):
        return "authority"
    if any(term in text for term in ("setup", "state", "fork", "fixture", "precondition", "environment")):
        return "setup"
    if any(term in text for term in ("sequence", "ordering", "timing", "window", "queue", "settlement")):
        return "sequencing"
    if any(term in text for term in ("capital", "liquidity", "solvency", "accounting", "price", "oracle", "economic")):
        return "economics"
    if any(term in text for term in ("assert", "revert", "timeout", "execution", "runtime", "call")):
        return "execution"
    return "general"


def is_placeholder_failure(notes: list[str]) -> bool:
    lowered = " ".join(notes).lower()
    return any(marker in lowered for marker in PLACEHOLDER_MARKERS)


def execute_foundry_for_proof(proof: dict, manifest: dict) -> dict:
    forge = shutil.which("forge")
    if not forge:
        return {
            "candidate_id": proof["candidate_id"],
            "status": "unverified",
            "blocking_gaps": ["forge executable not found"],
            "notes": ["direct Foundry execution was requested but forge is unavailable"],
        }

    project_root = Path(manifest.get("project_root", Path(proof.get("project_root", ".")))).resolve()
    command = [forge, "test", "--root", str(project_root), "--match-contract", proof["test_contract"], "-vv"]
    completed = subprocess.run(command, capture_output=True, text=True)
    combined = ((completed.stdout or "") + "\n" + (completed.stderr or "")).strip()
    notes = [line.strip() for line in combined.splitlines() if line.strip()][-12:]

    if completed.returncode == 0:
        return {
            "candidate_id": proof["candidate_id"],
            "status": "passed",
            "verifier": "forge-test",
            "artifact_path": proof.get("test_file", ""),
            "notes": ["direct Foundry execution passed"],
        }

    if is_placeholder_failure(notes):
        return {
            "candidate_id": proof["candidate_id"],
            "status": "unverified",
            "verifier": "forge-test",
            "artifact_path": proof.get("test_file", ""),
            "blocking_gaps": ["proof scaffold remains a placeholder"],
            "notes": notes or ["generated proof scaffold still contains the placeholder assertion"],
        }

    blocker = "forge test execution failed"
    if any("assert" in line.lower() for line in notes):
        blocker = "proof assertions did not hold during execution"
    elif any("revert" in line.lower() for line in notes):
        blocker = "exploit path reverted during execution"
    return {
        "candidate_id": proof["candidate_id"],
        "status": "failed",
        "verifier": "forge-test",
        "artifact_path": proof.get("test_file", ""),
        "blocking_gaps": [blocker],
        "notes": notes or ["forge test returned non-zero exit status"],
    }


def summarize_verification(proof: dict, runtime: dict | None) -> tuple[dict | None, dict | None, dict | None]:
    runtime = runtime or {}
    status, blockers = classify_result(runtime)
    test_file = proof.get("test_file", "")
    artifact_path = runtime.get("artifact_path") or test_file

    verified = None
    submission = None
    rejected = None

    if status == "verified":
        verified = {
            "candidate_id": proof["candidate_id"],
            "verifier": runtime.get("verifier", "local-runtime"),
            "status": "verified",
            "artifact_path": artifact_path,
            "evidence": {
                "test_file": test_file,
                "proof_summary": proof.get("target_end_state", ""),
                "success_assertions": proof.get("success_assertions", []),
            },
        }
        submission = {
            "verified_proof_id": proof["candidate_id"],
            "impact_statement": proof.get("target_end_state", ""),
            "affected_invariants": proof.get("affected_invariants", []),
            "reproduction_summary": f"Run {test_file} and confirm the recorded success assertions.",
        }
    elif status == "rejected":
        rejected = {
            "candidate_id": proof["candidate_id"],
            "status": "rejected",
            "failure_mode": classify_failure_mode(proof, runtime, blockers),
            "artifact_path": artifact_path,
            "blocking_gaps": blockers,
            "notes": runtime.get("notes", []),
        }
    else:
        rejected = {
            "candidate_id": proof["candidate_id"],
            "status": "unverified",
            "failure_mode": classify_failure_mode(proof, runtime, blockers),
            "artifact_path": artifact_path,
            "blocking_gaps": blockers,
            "notes": runtime.get("notes", []) or ["proof scaffold exists but no passing runtime result was supplied"],
        }

    return verified, rejected, submission


def verify_manifest(manifest: dict, runtime_results: dict[str, dict], execute_foundry: bool) -> dict:
    verified_proofs = []
    rejected_proofs = []
    submission_queue = []

    for proof in manifest.get("proofs", []):
        runtime = runtime_results.get(proof["candidate_id"])
        if runtime is None and execute_foundry:
            runtime = execute_foundry_for_proof(proof, manifest)
        verified, rejected, submission = summarize_verification(proof, runtime)
        if verified:
            verified_proofs.append(verified)
        if rejected:
            rejected_proofs.append(rejected)
        if submission:
            submission_queue.append(submission)

    return {
        "generated_from": manifest.get("generated_from", {}),
        "verified_count": len(verified_proofs),
        "rejected_count": len(rejected_proofs),
        "verified_proofs": verified_proofs,
        "rejected_proofs": rejected_proofs,
        "submission_queue": submission_queue,
    }


def main() -> None:
    args = parse_args()
    manifest_path = Path(args.manifest).resolve()
    results_path = Path(args.results).resolve() if args.results else None
    output = Path(args.output).resolve() if args.output else manifest_path.with_name("verification-report.json")

    manifest = load_json(manifest_path)
    runtime_results = normalize_results(load_json(results_path))
    write_json(output, verify_manifest(manifest, runtime_results, args.execute_foundry))
    print(output)


if __name__ == "__main__":
    main()
