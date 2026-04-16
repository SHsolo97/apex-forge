#!/usr/bin/env python3
"""Run the apex-forge Web3 pipeline end to end on a target workspace."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from models import write_json


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", help="Path to the target Web3 workspace.")
    parser.add_argument(
        "--results",
        help="Optional runtime results JSON for verify_poc.py.",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=3,
        help="Maximum number of proof scaffolds to generate per wave. Defaults to 3.",
    )
    parser.add_argument(
        "--waves",
        type=int,
        default=3,
        help="Maximum number of assault waves to run. Defaults to 3.",
    )
    parser.add_argument(
        "--output-root",
        help="Directory for emitted forge artifacts. Defaults to <workspace>/.apex.",
    )
    parser.add_argument(
        "--render-skill-name",
        help="Optional name for a compiled target-specific skill to create in the global skills directory.",
    )
    parser.add_argument(
        "--render-skill-path",
        help="Optional directory for the compiled skill. Defaults to ${CODEX_HOME:-$HOME/.codex}/skills.",
    )
    return parser.parse_args()


def run_script(script: Path, *args: str) -> Path:
    command = [sys.executable, str(script), *args]
    completed = subprocess.run(command, capture_output=True, text=True, check=True)
    output = completed.stdout.strip().splitlines()
    if not output:
        raise RuntimeError(f"{script.name} did not emit an output path")
    return Path(output[-1]).resolve()


def load_json(path: Path) -> dict:
    return json.loads(path.read_text())


def candidate_variant(candidate: dict) -> str:
    lineage = candidate.get("candidate_lineage", {}) or {}
    proof_plan = candidate.get("proof_plan_state", {}) or {}
    return proof_plan.get("variant") or lineage.get("variant") or "primary"


def branch_root(candidate: dict) -> str:
    lineage = candidate.get("candidate_lineage", {}) or {}
    return lineage.get("root_candidate") or candidate.get("id", "unknown")


def branch_attempt_key(candidate: dict) -> str:
    return f"{candidate.get('id')}@{candidate_variant(candidate)}"


def branch_family_summary(board: dict, rankings: dict | None = None) -> dict:
    ranking_map = {item["candidate_id"]: item for item in (rankings or {}).get("ranked_candidates", [])}
    families = {}
    for candidate in board.get("chain_candidates", []):
        root = branch_root(candidate)
        lineage = candidate.get("candidate_lineage", {}) or {}
        entry = {
            "candidate_id": candidate.get("id"),
            "variant": candidate_variant(candidate),
            "maturity": candidate.get("maturity", "unknown"),
            "attempt_key": branch_attempt_key(candidate),
            "rank": ranking_map.get(candidate.get("id"), {}).get("rank"),
            "score": ranking_map.get(candidate.get("id"), {}).get("score"),
            "branch_parent": lineage.get("branch_parent"),
            "failed_node": (candidate.get("proof_plan_state", {}) or {}).get("last_failed_node"),
        }
        family = families.setdefault(root, {"root_candidate": root, "members": [], "active_candidates": [], "verified_candidates": []})
        family["members"].append(entry)
        if candidate.get("maturity") not in {"blocked", "verified", "falsified"}:
            family["active_candidates"].append(candidate.get("id"))
        if candidate.get("maturity") == "verified":
            family["verified_candidates"].append(candidate.get("id"))
    for family in families.values():
        family["members"].sort(key=lambda item: ((item.get("rank") is None), item.get("rank") or 999, item["candidate_id"]))
        family["branch_count"] = len(family["members"])
        family["active_count"] = len(family["active_candidates"])
        family["top_candidate"] = family["members"][0]["candidate_id"] if family["members"] else None
    return {
        "family_count": len(families),
        "families": sorted(families.values(), key=lambda item: (-item["active_count"], -item["branch_count"], item["root_candidate"])),
    }


def available_branch_attempts(board: dict) -> set[str]:
    attempts = set()
    for candidate in board.get("chain_candidates", []):
        if candidate.get("maturity") in {"verified", "falsified", "blocked"}:
            continue
        if candidate.get("execution_medium") != "foundry":
            continue
        attempts.add(branch_attempt_key(candidate))
    return attempts


def stop_reason_for_wave(manifest: dict, verification: dict, remaining_branch_attempts: set[str]) -> str | None:
    if not manifest.get("proofs"):
        return "no-proof-targets"
    if verification.get("verified_count", 0) > 0:
        return "verified-proof-found"
    if not remaining_branch_attempts:
        return "branch-yield-exhausted"
    return None


def main() -> None:
    args = parse_args()
    workspace = Path(args.workspace).resolve()
    output_root = Path(args.output_root).resolve() if args.output_root else workspace / ".apex"
    scripts_dir = Path(__file__).resolve().parent
    results_path = Path(args.results).resolve() if args.results else None

    terrain_path = output_root / "terrain.json"
    board_path = output_root / "board.json"
    fronts_path = output_root / "fronts.json"
    rankings_path = output_root / "candidate-rankings.json"
    waves_root = output_root / "waves"

    emitted_terrain = run_script(scripts_dir / "map_terrain.py", str(workspace), "--output", str(terrain_path))
    emitted_board = run_script(scripts_dir / "build_board.py", str(emitted_terrain), "--output", str(board_path))
    current_board_payload = load_json(emitted_board)

    attempted_candidates: set[str] = set()
    attempted_attempts: set[str] = set()
    wave_summaries = []
    emitted_fronts = fronts_path
    emitted_rankings = rankings_path
    emitted_verification = None
    emitted_submission_dir = None
    final_manifest_path = None
    stop_reason = "wave-limit-reached"

    for wave_index in range(1, args.waves + 1):
        wave_dir = waves_root / f"wave-{wave_index:02d}"
        proof_dir = wave_dir / "proof_scaffolds" / "foundry"
        wave_fronts_path = wave_dir / "fronts.json"
        wave_rankings_path = wave_dir / "candidate-rankings.json"
        wave_verification_path = proof_dir / "verification-report.json"

        emitted_fronts = run_script(
            scripts_dir / "expand_fronts.py",
            str(emitted_board),
            "--terrain",
            str(emitted_terrain),
            "--output",
            str(wave_fronts_path),
        )
        emitted_rankings = run_script(
            scripts_dir / "rank_candidates.py",
            str(emitted_board),
            "--fronts",
            str(emitted_fronts),
            "--output",
            str(wave_rankings_path),
        )
        current_rankings_payload = load_json(emitted_rankings)
        branch_families_before = branch_family_summary(current_board_payload, current_rankings_payload)

        scaffold_args = [
            str(emitted_board),
            str(emitted_rankings),
            "--top",
            str(args.top),
            "--output-dir",
            str(proof_dir),
        ]
        for attempt_key in sorted(attempted_attempts):
            scaffold_args.extend(["--exclude-attempt", attempt_key])
        emitted_proof_dir = run_script(scripts_dir / "generate_foundry_scaffolds.py", *scaffold_args)

        manifest_path = emitted_proof_dir / "proof-manifest.json"
        manifest = load_json(manifest_path)
        current_candidates = [proof["candidate_id"] for proof in manifest.get("proofs", [])]
        current_attempts = [proof.get("attempt_key") or f"{proof['candidate_id']}@{proof.get('candidate_variant', 'primary')}" for proof in manifest.get("proofs", [])]
        attempted_candidates.update(current_candidates)
        attempted_attempts.update(current_attempts)
        final_manifest_path = manifest_path

        if not current_candidates:
            wave_summary = {
                "wave": wave_index,
                "fronts": str(emitted_fronts),
                "rankings": str(emitted_rankings),
                "proof_manifest": str(manifest_path),
                "verification_report": None,
                "submission_bundle_dir": None,
                "candidate_ids": [],
                "attempt_keys": [],
                "verified_count": 0,
                "rejected_count": 0,
                "branch_families_before": branch_families_before,
                "branch_families_after": branch_families_before,
                "new_branch_candidates": [],
                "remaining_branch_attempts": [],
            }
            wave_summaries.append(wave_summary)
            stop_reason = "no-proof-targets"
            break

        verification_args = [str(manifest_path), "--output", str(wave_verification_path)]
        if results_path:
            verification_args.extend(["--results", str(results_path)])
        else:
            verification_args.append("--execute-foundry")
        emitted_verification = run_script(scripts_dir / "verify_poc.py", *verification_args)
        verification = load_json(emitted_verification)

        emitted_board = run_script(
            scripts_dir / "update_board_from_verification.py",
            str(emitted_board),
            str(emitted_verification),
            "--output",
            str(board_path),
        )
        current_board_payload = load_json(emitted_board)
        branch_families_after = branch_family_summary(current_board_payload, current_rankings_payload)
        branch_family_before_map = {item["root_candidate"]: item for item in branch_families_before.get("families", [])}
        new_branch_candidates = []
        for family in branch_families_after.get("families", []):
            prior_ids = {item["candidate_id"] for item in branch_family_before_map.get(family["root_candidate"], {}).get("members", [])}
            for member in family.get("members", []):
                if member["candidate_id"] not in prior_ids:
                    new_branch_candidates.append(member["candidate_id"])
        remaining_branch_attempts = sorted(available_branch_attempts(current_board_payload) - attempted_attempts)
        emitted_submission_dir = run_script(
            scripts_dir / "generate_submission_bundle.py",
            str(emitted_verification),
            "--manifest",
            str(manifest_path),
            "--output-dir",
            str(emitted_proof_dir / "submission_bundle"),
        )

        wave_summary = {
            "wave": wave_index,
            "fronts": str(emitted_fronts),
            "rankings": str(emitted_rankings),
            "proof_manifest": str(manifest_path),
            "verification_report": str(emitted_verification),
            "submission_bundle_dir": str(emitted_submission_dir),
            "candidate_ids": current_candidates,
            "attempt_keys": current_attempts,
            "verified_count": verification.get("verified_count", 0),
            "rejected_count": verification.get("rejected_count", 0),
            "branch_families_before": branch_families_before,
            "branch_families_after": branch_families_after,
            "new_branch_candidates": sorted(new_branch_candidates),
            "remaining_branch_attempts": remaining_branch_attempts,
        }
        wave_summaries.append(wave_summary)

        wave_stop_reason = stop_reason_for_wave(manifest, verification, set(remaining_branch_attempts))
        if wave_stop_reason:
            stop_reason = wave_stop_reason
            break
    else:
        stop_reason = "wave-limit-reached"

    final_branch_families = branch_family_summary(current_board_payload, load_json(emitted_rankings) if emitted_rankings and Path(emitted_rankings).exists() else {})
    summary = {
        "workspace": str(workspace),
        "results_input": str(results_path) if results_path else None,
        "waves_requested": args.waves,
        "waves_completed": len(wave_summaries),
        "stop_reason": stop_reason,
        "attempted_candidates": sorted(attempted_candidates),
        "attempted_attempts": sorted(attempted_attempts),
        "branch_families": final_branch_families,
        "artifacts": {
            "terrain": str(emitted_terrain),
            "board": str(emitted_board),
            "fronts": str(emitted_fronts),
            "rankings": str(emitted_rankings),
            "proof_manifest": str(final_manifest_path) if final_manifest_path else None,
            "verification_report": str(emitted_verification) if emitted_verification else None,
            "submission_bundle_dir": str(emitted_submission_dir) if emitted_submission_dir else None,
        },
        "waves": wave_summaries,
        "compiled_skill": None,
    }
    summary_path = output_root / "forge-run.json"
    write_json(summary_path, summary)

    if args.render_skill_name:
        compiled_skill_path = run_script(
            scripts_dir / "render_compiled_skill.py",
            str(summary_path),
            args.render_skill_name,
            *(["--skill-path", args.render_skill_path] if args.render_skill_path else []),
        )
        summary["compiled_skill"] = str(compiled_skill_path)
        write_json(summary_path, summary)

    print(summary_path)


if __name__ == "__main__":
    main()
