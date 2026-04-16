#!/usr/bin/env python3
"""Generate Foundry proof scaffolds and a proof manifest from ranked candidates."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from models import write_json


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", help="Path to board.json emitted by build_board.py.")
    parser.add_argument("rankings", help="Path to candidate-rankings.json emitted by rank_candidates.py.")
    parser.add_argument(
        "--output-dir",
        help="Directory to write Foundry proof scaffolds. Defaults to <board-dir>/proof_scaffolds/foundry.",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=3,
        help="Maximum number of ranked candidates to scaffold. Defaults to 3.",
    )
    return parser.parse_args()


def load_json(path: Path) -> dict:
    return json.loads(path.read_text())


def sanitize_identifier(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", value)
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    return cleaned or "Candidate"


def pascal_case(value: str) -> str:
    parts = [part for part in sanitize_identifier(value).split("_") if part]
    return "".join(part[:1].upper() + part[1:] for part in parts) or "Candidate"


def select_candidates(board: dict, rankings: dict, limit: int) -> list[dict]:
    candidate_map = {candidate["id"]: candidate for candidate in board.get("chain_candidates", [])}
    selected = []
    for ranked in rankings.get("ranked_candidates", []):
        candidate = candidate_map.get(ranked["candidate_id"])
        if not candidate:
            continue
        if candidate.get("execution_medium") != "foundry":
            continue
        selected.append({"candidate": candidate, "ranking": ranked})
        if len(selected) >= limit:
            break
    return selected


def build_manifest_entry(item: dict, test_file: Path) -> dict:
    candidate = item["candidate"]
    ranking = item["ranking"]
    return {
        "candidate_id": candidate["id"],
        "title": candidate["title"],
        "rank": ranking["rank"],
        "score": ranking["score"],
        "fronts": ranking.get("fronts", []),
        "maturity": candidate.get("maturity", "unknown"),
        "execution_medium": candidate.get("execution_medium", "unknown"),
        "target_end_state": candidate.get("target_end_state", ""),
        "affected_invariants": candidate.get("affected_invariants", []),
        "target_contracts": candidate.get("target_contracts", []),
        "exploit_hypothesis": candidate.get("exploit_hypothesis", ""),
        "blocker_assumptions": candidate.get("blocker_assumptions", []),
        "prerequisites": candidate.get("prerequisites", []),
        "scaffold_status": "generated",
        "test_file": str(test_file),
        "test_contract": test_file.name.removesuffix(".t.sol"),
        "attacker_capabilities": [
            "arbitrary caller",
            "custom state setup",
            "transaction ordering control as needed",
        ],
        "success_assertions": [candidate.get("target_end_state", "")],
        "transaction_sequence": [
            "set up protocol state",
            "construct attacker path",
            "execute exploit sequence",
            "assert protocol-failure end-state",
        ],
    }


def render_test_contract(item: dict) -> str:
    candidate = item["candidate"]
    ranking = item["ranking"]
    contract_name = pascal_case(candidate["id"]) + "Test"
    comments = "\n".join(f"        // - {entry}" for entry in candidate.get("prerequisites", [])) or "        // - none recorded"
    blockers = "\n".join(f"        // - {entry}" for entry in candidate.get("blocker_assumptions", [])) or "        // - none recorded"
    fronts = ", ".join(ranking.get("fronts", [])) or "unclassified"
    return f'''// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.20;

import "forge-std/Test.sol";

contract {contract_name} is Test {{
    function setUp() public {{
        // Target candidate: {candidate['id']}
        // Title: {candidate['title']}
        // Ranked fronts: {fronts}
        // Expected end-state: {candidate['target_end_state']}
    }}

    function test_ExploitPath() public {{
        // Prerequisites:
{comments}

        // Blockers to resolve while hardening this proof:
{blockers}

        // TODO: deploy or fork the target protocol state.
        // TODO: construct attacker-controlled preconditions.
        // TODO: execute the exploit sequence.
        // TODO: replace this placeholder with measurable success assertions.
        revert("proof scaffold: implement exploit sequence");
    }}
}}
'''


def main() -> None:
    args = parse_args()
    board_path = Path(args.board).resolve()
    rankings_path = Path(args.rankings).resolve()
    output_dir = Path(args.output_dir).resolve() if args.output_dir else board_path.parent / "proof_scaffolds" / "foundry"

    board = load_json(board_path)
    rankings = load_json(rankings_path)
    selected = select_candidates(board, rankings, args.top)

    tests_dir = output_dir / "test"
    tests_dir.mkdir(parents=True, exist_ok=True)

    manifest_entries = []
    for item in selected:
        contract_name = pascal_case(item["candidate"]["id"]) + "Test"
        test_file = tests_dir / f"{contract_name}.t.sol"
        test_file.write_text(render_test_contract(item))
        manifest_entries.append(build_manifest_entry(item, test_file.relative_to(output_dir)))

    manifest = {
        "scaffold_count": len(manifest_entries),
        "generated_from": {
            "board": str(board_path),
            "rankings": str(rankings_path),
        },
        "proofs": manifest_entries,
    }
    write_json(output_dir / "proof-manifest.json", manifest)
    print(output_dir)


if __name__ == "__main__":
    main()
