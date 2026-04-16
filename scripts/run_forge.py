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
        progress = lineage.get("progress_assessment", {}) or {}
        progress_classification = progress.get("classification", "unclassified")
        entry = {
            "candidate_id": candidate.get("id"),
            "variant": candidate_variant(candidate),
            "maturity": candidate.get("maturity", "unknown"),
            "attempt_key": branch_attempt_key(candidate),
            "rank": ranking_map.get(candidate.get("id"), {}).get("rank"),
            "score": ranking_map.get(candidate.get("id"), {}).get("score"),
            "branch_parent": lineage.get("branch_parent"),
            "failed_node": (candidate.get("proof_plan_state", {}) or {}).get("last_failed_node"),
            "progress": progress,
            "progress_classification": progress_classification,
        }
        family = families.setdefault(root, {
            "root_candidate": root,
            "members": [],
            "active_candidates": [],
            "verified_candidates": [],
            "deepened_candidates": [],
            "lateral_candidates": [],
            "regressed_candidates": [],
        })
        family["members"].append(entry)
        if candidate.get("maturity") not in {"blocked", "verified", "falsified"}:
            family["active_candidates"].append(candidate.get("id"))
        if candidate.get("maturity") == "verified":
            family["verified_candidates"].append(candidate.get("id"))
        if progress_classification == "deepened":
            family["deepened_candidates"].append(candidate.get("id"))
        elif progress_classification == "lateral":
            family["lateral_candidates"].append(candidate.get("id"))
        elif progress_classification == "regressed":
            family["regressed_candidates"].append(candidate.get("id"))
    for family in families.values():
        family["members"].sort(key=lambda item: ((item.get("rank") is None), item.get("rank") or 999, item["candidate_id"]))
        family["branch_count"] = len(family["members"])
        family["active_count"] = len(family["active_candidates"])
        family["top_candidate"] = family["members"][0]["candidate_id"] if family["members"] else None
        family["deepened_count"] = len(family["deepened_candidates"])
        family["lateral_count"] = len(family["lateral_candidates"])
        family["regressed_count"] = len(family["regressed_candidates"])
        if family["deepened_count"] > family["lateral_count"] and family["deepened_count"] >= family["regressed_count"]:
            family["progress_posture"] = "deepening"
        elif family["regressed_count"] > 0 and family["regressed_count"] >= family["deepened_count"]:
            family["progress_posture"] = "regressing"
        elif family["lateral_count"] > 0:
            family["progress_posture"] = "stalled"
        else:
            family["progress_posture"] = "unclassified"
    return {
        "family_count": len(families),
        "families": sorted(families.values(), key=lambda item: (-item["deepened_count"], -item["active_count"], -item["branch_count"], item["root_candidate"])),
    }


def branch_family_index(board: dict) -> dict[str, list[dict]]:
    families = {}
    for candidate in board.get("chain_candidates", []):
        families.setdefault(branch_root(candidate), []).append(candidate)
    return families


def candidate_decay_metrics(candidate: dict) -> dict:
    lineage = candidate.get("candidate_lineage", {}) or {}
    history = lineage.get("lineage", []) or []
    variant = candidate_variant(candidate)
    variant_repeats = sum(1 for item in history if item.get("to_variant") == variant)
    failed_nodes = [item.get("failed_node") for item in history if item.get("failed_node")]
    repeated_failed_node = max((failed_nodes.count(node) for node in set(failed_nodes)), default=0)
    return {
        "variant_repeats": variant_repeats,
        "repeated_failed_node": repeated_failed_node,
        "branch_depth": len(history),
    }


def branch_is_exhausted(candidate: dict, siblings: list[dict]) -> bool:
    metrics = candidate_decay_metrics(candidate)
    if metrics["variant_repeats"] >= 3:
        return True
    if metrics["repeated_failed_node"] >= 3:
        return True
    if metrics["branch_depth"] >= 5:
        return True
    candidate_score = candidate.get("_rank_score", 0)
    stronger_siblings = 0
    for sibling in siblings:
        if sibling.get("id") == candidate.get("id"):
            continue
        if sibling.get("maturity") in {"blocked", "verified", "falsified"}:
            continue
        sibling_score = sibling.get("_rank_score", 0)
        if sibling_score >= candidate_score + 8:
            stronger_siblings += 1
    return stronger_siblings >= 2


def available_branch_attempts(board: dict, rankings: dict | None = None) -> set[str]:
    ranking_map = {item["candidate_id"]: item for item in (rankings or {}).get("ranked_candidates", [])}
    families = branch_family_index(board)
    attempts = set()
    for family_candidates in families.values():
        for candidate in family_candidates:
            candidate["_rank_score"] = ranking_map.get(candidate.get("id"), {}).get("score", 0)
        for candidate in family_candidates:
            if candidate.get("maturity") in {"verified", "falsified", "blocked"}:
                continue
            if candidate.get("execution_medium") != "foundry":
                continue
            if branch_is_exhausted(candidate, family_candidates):
                continue
            attempts.add(branch_attempt_key(candidate))
    for family_candidates in families.values():
        for candidate in family_candidates:
            candidate.pop("_rank_score", None)
    return attempts


def contradiction_class_for_candidate(candidate: dict) -> str:
    supporting = candidate.get("supporting_contradictions", []) or []
    evidence_native = [item for item in supporting if item.startswith("contr-proof-")]
    if evidence_native:
        contradiction_id = evidence_native[-1]
        parts = contradiction_id.split("-")
        if len(parts) >= 4:
            return "-".join(parts[2:-1])
        return contradiction_id.removeprefix("contr-proof-")
    return "baseline"


def contradiction_class_summary(board: dict, rankings: dict | None = None) -> dict:
    ranking_map = {item["candidate_id"]: item for item in (rankings or {}).get("ranked_candidates", [])}
    classes = {}
    for candidate in board.get("chain_candidates", []):
        contradiction_class = contradiction_class_for_candidate(candidate)
        entry = classes.setdefault(contradiction_class, {
            "class": contradiction_class,
            "candidate_ids": [],
            "active_candidates": [],
            "deepened_candidates": [],
            "verified_candidates": [],
            "top_score": None,
        })
        candidate_id = candidate.get("id")
        entry["candidate_ids"].append(candidate_id)
        if candidate.get("maturity") not in {"blocked", "verified", "falsified"}:
            entry["active_candidates"].append(candidate_id)
        if candidate.get("maturity") == "verified":
            entry["verified_candidates"].append(candidate_id)
        progress = ((candidate.get("candidate_lineage", {}) or {}).get("progress_assessment", {}) or {}).get("classification")
        if progress == "deepened":
            entry["deepened_candidates"].append(candidate_id)
        score = ranking_map.get(candidate_id, {}).get("score")
        if score is not None:
            entry["top_score"] = score if entry["top_score"] is None else max(entry["top_score"], score)
    ordered = []
    for item in classes.values():
        item["candidate_ids"] = sorted(set(item["candidate_ids"]))
        item["active_candidates"] = sorted(set(item["active_candidates"]))
        item["deepened_candidates"] = sorted(set(item["deepened_candidates"]))
        item["verified_candidates"] = sorted(set(item["verified_candidates"]))
        item["active_count"] = len(item["active_candidates"])
        item["deepened_count"] = len(item["deepened_candidates"])
        item["verified_count"] = len(item["verified_candidates"])
        ordered.append(item)
    ordered.sort(key=lambda item: (-item["deepened_count"], -item["active_count"], -(item["top_score"] or 0), item["class"]))
    return {"class_count": len(ordered), "classes": ordered}


def preferred_contradiction_classes(contradiction_classes: dict, requested_top: int) -> list[str]:
    classes = contradiction_classes.get("classes", [])
    if not classes:
        return []
    deepened = [item for item in classes if item.get("deepened_count", 0) > 0]
    if deepened:
        limit = max(1, min(requested_top, len(deepened)))
        return [item["class"] for item in deepened[:limit]]
    active = [item for item in classes if item.get("active_count", 0) > 0]
    limit = max(1, min(requested_top, len(active)))
    return [item["class"] for item in active[:limit]]


def filtered_rankings_for_classes(board: dict, rankings: dict, allowed_classes: list[str]) -> dict:
    if not allowed_classes:
        return rankings
    candidate_map = {candidate.get("id"): candidate for candidate in board.get("chain_candidates", [])}
    allowed = set(allowed_classes)
    filtered = [
        item for item in rankings.get("ranked_candidates", [])
        if contradiction_class_for_candidate(candidate_map.get(item.get("candidate_id"), {})) in allowed
    ]
    if not filtered:
        return rankings
    for index, item in enumerate(filtered, start=1):
        item["rank"] = index
    return {
        **rankings,
        "ranked_candidates": filtered,
        "contradiction_class_filter": allowed_classes,
    }


def wave_budget(branch_families: dict, requested_top: int) -> dict:
    families = branch_families.get("families", [])
    deepening = sum(1 for family in families if family.get("progress_posture") == "deepening")
    regressing = sum(1 for family in families if family.get("progress_posture") == "regressing")
    stalled = sum(1 for family in families if family.get("progress_posture") == "stalled")
    effective_top = requested_top
    if regressing and not deepening:
        effective_top = max(1, min(requested_top, 1))
    elif deepening:
        effective_top = min(requested_top, max(1, deepening + min(stalled, 1)))
    elif stalled:
        effective_top = max(1, min(requested_top, 2))
    return {
        "requested_top": requested_top,
        "effective_top": effective_top,
        "deepening_families": deepening,
        "stalled_families": stalled,
        "regressing_families": regressing,
    }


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
        contradiction_classes_before = contradiction_class_summary(current_board_payload, current_rankings_payload)
        preferred_classes = preferred_contradiction_classes(contradiction_classes_before, args.top)
        filtered_rankings_payload = filtered_rankings_for_classes(current_board_payload, current_rankings_payload, preferred_classes)
        filtered_rankings_path = wave_dir / "candidate-rankings.filtered.json"
        write_json(filtered_rankings_path, filtered_rankings_payload)
        current_wave_budget = wave_budget(branch_families_before, args.top)
        current_wave_budget["preferred_contradiction_classes"] = preferred_classes

        scaffold_args = [
            str(emitted_board),
            str(filtered_rankings_path),
            "--top",
            str(current_wave_budget["effective_top"]),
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
                "filtered_rankings": str(filtered_rankings_path),
                "proof_manifest": str(manifest_path),
                "verification_report": None,
                "submission_bundle_dir": None,
                "candidate_ids": [],
                "attempt_keys": [],
                "verified_count": 0,
                "rejected_count": 0,
                "branch_families_before": branch_families_before,
                "branch_families_after": branch_families_before,
                "contradiction_classes_before": contradiction_classes_before,
                "contradiction_classes_after": contradiction_classes_before,
                "new_branch_candidates": [],
                "remaining_branch_attempts": [],
                "branch_progress": {
                    "deepened": 0,
                    "lateral": 0,
                    "regressed": 0,
                },
                "wave_budget": current_wave_budget,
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
        contradiction_classes_after = contradiction_class_summary(current_board_payload, current_rankings_payload)
        branch_family_before_map = {item["root_candidate"]: item for item in branch_families_before.get("families", [])}
        new_branch_candidates = []
        for family in branch_families_after.get("families", []):
            prior_ids = {item["candidate_id"] for item in branch_family_before_map.get(family["root_candidate"], {}).get("members", [])}
            for member in family.get("members", []):
                if member["candidate_id"] not in prior_ids:
                    new_branch_candidates.append(member["candidate_id"])
        remaining_branch_attempts = sorted(available_branch_attempts(current_board_payload, current_rankings_payload) - attempted_attempts)
        branch_progress = {
            "deepened": sum(1 for item in verification.get("rejected_proofs", []) if (item.get("progress", {}) or {}).get("classification") == "deepened"),
            "lateral": sum(1 for item in verification.get("rejected_proofs", []) if (item.get("progress", {}) or {}).get("classification") == "lateral"),
            "regressed": sum(1 for item in verification.get("rejected_proofs", []) if (item.get("progress", {}) or {}).get("classification") == "regressed"),
        }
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
            "filtered_rankings": str(filtered_rankings_path),
            "proof_manifest": str(manifest_path),
            "verification_report": str(emitted_verification),
            "submission_bundle_dir": str(emitted_submission_dir),
            "candidate_ids": current_candidates,
            "attempt_keys": current_attempts,
            "verified_count": verification.get("verified_count", 0),
            "rejected_count": verification.get("rejected_count", 0),
            "branch_families_before": branch_families_before,
            "branch_families_after": branch_families_after,
            "contradiction_classes_before": contradiction_classes_before,
            "contradiction_classes_after": contradiction_classes_after,
            "new_branch_candidates": sorted(new_branch_candidates),
            "remaining_branch_attempts": remaining_branch_attempts,
            "branch_progress": branch_progress,
            "wave_budget": current_wave_budget,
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
