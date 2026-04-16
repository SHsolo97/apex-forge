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
        elif candidate["id"] in rejected_map:
            rejection = rejected_map[candidate["id"]]
            candidate["maturity"] = "blocked" if rejection.get("status") == "rejected" else "plausible"
            candidate["blocker_assumptions"] = rejection.get("blocking_gaps", candidate.get("blocker_assumptions", []))
            candidate["pressure_signals"] = sorted(
                set(
                    candidate.get("pressure_signals", [])
                    + [f"verification-{rejection.get('status', 'unverified')}"]
                    + [FAILURE_MODE_SIGNAL.get(rejection.get("failure_mode", "general"), FAILURE_MODE_SIGNAL["general"])]
                )
            )

    for proof_target in board.get("proof_queue", []):
        candidate_id = proof_target["candidate_id"]
        if candidate_id in verified_ids:
            proof_target["scaffold_status"] = "verified"
            proof_target["blocking_gaps"] = []
        elif candidate_id in rejected_map:
            rejection = rejected_map[candidate_id]
            proof_target["scaffold_status"] = rejection.get("status", "rejected")
            proof_target["blocking_gaps"] = rejection.get("blocking_gaps", proof_target.get("blocking_gaps", []))

    existing_ids = {item["id"] for item in board.get("contradictions", [])}
    for rejection in rejected:
        contradiction_id, tension = contradiction_for_rejection(rejection)
        if contradiction_id in existing_ids:
            continue
        board.setdefault("contradictions", []).append(
            {
                "id": contradiction_id,
                "tension": tension,
                "evidence": [rejection.get("failure_mode", "general")] + rejection.get("blocking_gaps", []) + rejection.get("notes", []),
            }
        )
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
