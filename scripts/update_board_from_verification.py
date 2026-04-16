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
            candidate["pressure_signals"] = sorted(set(candidate.get("pressure_signals", []) + [f"verification-{rejection.get('status', 'unverified')}"]))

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
        contradiction_id = f"contr-proof-{rejection['candidate_id']}"
        if contradiction_id in existing_ids:
            continue
        board.setdefault("contradictions", []).append(
            {
                "id": contradiction_id,
                "tension": f"Proof attempt for {rejection['candidate_id']} did not clear its current blockers.",
                "evidence": rejection.get("blocking_gaps", []) + rejection.get("notes", []),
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
