#!/usr/bin/env python3
"""Merge verification outcomes back into the board to preserve proof pressure."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from models import write_json


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", help="Path to board.json emitted by build_board.py.")
    parser.add_argument("verification", help="Path to verification-report.json emitted by verify_poc.py.")
    parser.add_argument(
        "--output",
        help="Path to write updated board JSON. Defaults to the input board path.",
    )
    return parser.parse_args()


def load_json(path: Path) -> dict:
    return json.loads(path.read_text())


FAILURE_MODE_SIGNAL = {
    "authority": "pressure-authority-boundary",
    "setup": "pressure-state-setup",
    "sequencing": "pressure-sequencing-gap",
    "economics": "pressure-economic-gap",
    "execution": "pressure-execution-gap",
    "general": "pressure-generic-proof-gap",
}


VARIANT_BY_STAGE = {
    "setup": "setup-deepening",
    "sequence": "sequence-deepening",
    "trigger": "trigger-deepening",
    "transition": "transition-deepening",
    "assertion": "assertion-deepening",
    "unknown": "general-deepening",
}


def contradiction_for_rejection(rejection: dict) -> tuple[str, str]:
    failure_mode = rejection.get("failure_mode", "general")
    candidate_id = rejection["candidate_id"]
    if failure_mode == "authority":
        return (
            f"contr-proof-authority-{candidate_id}",
            f"Proof attempt for {candidate_id} failed at an authority boundary rather than at the intended end-state.",
        )
    if failure_mode == "setup":
        return (
            f"contr-proof-setup-{candidate_id}",
            f"Proof attempt for {candidate_id} is blocked by missing state or environment setup rather than disproving the chain.",
        )
    if failure_mode == "sequencing":
        return (
            f"contr-proof-sequencing-{candidate_id}",
            f"Proof attempt for {candidate_id} failed because the current transaction ordering or lifecycle sequence is incomplete.",
        )
    if failure_mode == "economics":
        return (
            f"contr-proof-economics-{candidate_id}",
            f"Proof attempt for {candidate_id} appears blocked by capital, liquidity, pricing, or accounting requirements.",
        )
    if failure_mode == "execution":
        return (
            f"contr-proof-execution-{candidate_id}",
            f"Proof attempt for {candidate_id} failed in runtime execution before the exploit theory was properly resolved.",
        )
    return (
        f"contr-proof-general-{candidate_id}",
        f"Proof attempt for {candidate_id} did not clear its current blockers.",
    )


def failure_history_entry(rejection: dict) -> dict:
    return {
        "status": rejection.get("status"),
        "failure_mode": rejection.get("failure_mode"),
        "failure_stage": rejection.get("failure_stage"),
        "failed_step_index": rejection.get("failed_step_index"),
        "failed_node": rejection.get("failed_node"),
        "blocking_gaps": rejection.get("blocking_gaps", []),
        "recommended_refinement": rejection.get("recommended_refinement"),
        "candidate_variant": rejection.get("candidate_variant", "primary"),
    }


def mutate_candidate(candidate: dict, rejection: dict) -> None:
    failure_entry = failure_history_entry(rejection)
    candidate.setdefault("attempt_history", []).append(failure_entry)
    blockers = rejection.get("blocking_gaps", candidate.get("open_blockers", []))
    candidate["open_blockers"] = sorted(set(blockers))
    candidate["resolved_blockers"] = sorted(set(candidate.get("resolved_blockers", [])) - set(candidate["open_blockers"]))
    candidate["blocker_assumptions"] = list(candidate["open_blockers"])

    stage = rejection.get("failure_stage") or "unknown"
    variant = VARIANT_BY_STAGE.get(stage, "general-deepening")
    lineage = dict(candidate.get("candidate_lineage", {}))
    lineage.setdefault("root_candidate", candidate.get("id"))
    lineage.setdefault("lineage", []).append({
        "from_variant": rejection.get("candidate_variant", lineage.get("variant", "primary")),
        "to_variant": variant,
        "failure_stage": stage,
        "failed_node": rejection.get("failed_node"),
    })
    lineage["variant"] = variant
    lineage.setdefault("parent_candidate", candidate.get("id"))
    candidate["candidate_lineage"] = lineage

    proof_plan = dict(candidate.get("proof_plan_state", {}))
    proof_plan["variant"] = variant
    proof_plan["last_failure_stage"] = stage
    proof_plan["last_failed_node"] = rejection.get("failed_node")
    proof_plan.setdefault("failure_history", []).append(failure_entry)
    if rejection.get("failed_node"):
        proof_plan["blocked_nodes"] = sorted(set(proof_plan.get("blocked_nodes", []) + [rejection["failed_node"]]))
    if rejection.get("failed_step_index") is not None:
        proof_plan["last_failed_step_index"] = rejection["failed_step_index"]
    candidate["proof_plan_state"] = proof_plan

    refinement = rejection.get("recommended_refinement")
    if refinement:
        candidate.setdefault("setup_requirements", []).append(refinement)
        candidate.setdefault("falsification_conditions", []).append(f"Falsify if refinement fails again: {refinement}")

    if stage == "setup":
        candidate.setdefault("setup_requirements", []).append("Deepen environment and fixture reconstruction before retrying.")
    elif stage == "sequence":
        candidate.setdefault("state_transition_targets", []).append("sequence-reconstruction")
    elif stage == "trigger":
        candidate.setdefault("state_transition_targets", []).append("trigger-boundary-bypass")
    elif stage == "transition":
        candidate.setdefault("state_transition_targets", []).append("transition-feasibility-check")
    elif stage == "assertion":
        candidate.setdefault("assertion_targets", []).append("tighten end-state assertion around the reached state")

    candidate["setup_requirements"] = sorted(set(candidate.get("setup_requirements", [])))
    candidate["state_transition_targets"] = sorted(set(candidate.get("state_transition_targets", [])))
    candidate["assertion_targets"] = sorted(set(candidate.get("assertion_targets", [])))
    candidate["falsification_conditions"] = sorted(set(candidate.get("falsification_conditions", [])))


def merge_board(board: dict, verification: dict) -> dict:
    verified = verification.get("verified_proofs", [])
    rejected = verification.get("rejected_proofs", [])
    submission_queue = verification.get("submission_queue", [])

    board["verified_proofs"] = verified
    board["submission_queue"] = submission_queue

    rejected_map = {item["candidate_id"]: item for item in rejected}
    verified_ids = {item["candidate_id"] for item in verified}

    for candidate in board.get("chain_candidates", []):
        if candidate["id"] in verified_ids:
            candidate["maturity"] = "verified"
            candidate["pressure_signals"] = sorted(set(candidate.get("pressure_signals", []) + ["proof-verified"]))
            candidate["blocker_assumptions"] = []
            candidate["open_blockers"] = []
            candidate["resolved_blockers"] = sorted(set(candidate.get("resolved_blockers", []) + ["proof-verified"]))
        elif candidate["id"] in rejected_map:
            rejection = rejected_map[candidate["id"]]
            candidate["maturity"] = "blocked" if rejection.get("status") == "rejected" else "plausible"
            candidate["pressure_signals"] = sorted(
                set(
                    candidate.get("pressure_signals", [])
                    + [f"verification-{rejection.get('status', 'unverified')}"]
                    + [FAILURE_MODE_SIGNAL.get(rejection.get("failure_mode", "general"), FAILURE_MODE_SIGNAL["general"])]
                )
            )
            mutate_candidate(candidate, rejection)

    for proof_target in board.get("proof_queue", []):
        candidate_id = proof_target["candidate_id"]
        if candidate_id in verified_ids:
            proof_target["scaffold_status"] = "verified"
            proof_target["blocking_gaps"] = []
            proof_target["failure_history"] = []
            proof_target["current_variant"] = "verified"
        elif candidate_id in rejected_map:
            rejection = rejected_map[candidate_id]
            failure_entry = failure_history_entry(rejection)
            proof_target["scaffold_status"] = rejection.get("status", "rejected")
            proof_target["blocking_gaps"] = sorted(set(rejection.get("blocking_gaps", proof_target.get("blocking_gaps", []))))
            proof_target.setdefault("failure_history", []).append(failure_entry)
            proof_target["current_variant"] = VARIANT_BY_STAGE.get(rejection.get("failure_stage") or "unknown", "general-deepening")
            if rejection.get("failed_node"):
                stage = rejection.get("failure_stage") or "unknown"
                if stage == "assertion":
                    proof_target["assertion_nodes"] = sorted(set(proof_target.get("assertion_nodes", []) + [rejection["failed_node"]]))
                else:
                    proof_target["sequence_nodes"] = sorted(set(proof_target.get("sequence_nodes", []) + [rejection["failed_node"]]))

    existing_ids = {item["id"] for item in board.get("contradictions", [])}
    for rejection in rejected:
        contradiction_id, tension = contradiction_for_rejection(rejection)
        if contradiction_id not in existing_ids:
            board.setdefault("contradictions", []).append(
                {
                    "id": contradiction_id,
                    "tension": tension,
                    "evidence": [rejection.get("failure_mode", "general")] + rejection.get("blocking_gaps", []) + rejection.get("notes", []),
                }
            )
            existing_ids.add(contradiction_id)
    return board


def main() -> None:
    args = parse_args()
    board_path = Path(args.board).resolve()
    verification_path = Path(args.verification).resolve()
    output = Path(args.output).resolve() if args.output else board_path

    board = load_json(board_path)
    verification = load_json(verification_path)
    write_json(output, merge_board(board, verification))
    print(output)


if __name__ == "__main__":
    main()
