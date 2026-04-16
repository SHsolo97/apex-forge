#!/usr/bin/env python3
"""Rank board candidates by front priority, contradiction pressure, and blocker load."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from models import write_json


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", help="Path to board.json emitted by build_board.py.")
    parser.add_argument(
        "--fronts",
        help="Optional fronts.json emitted by expand_fronts.py.",
    )
    parser.add_argument(
        "--output",
        help="Path to write candidate rankings JSON. Defaults to <board-dir>/candidate-rankings.json.",
    )
    return parser.parse_args()


def load_json(path: Path | None) -> dict:
    if path is None:
        return {}
    return json.loads(path.read_text())


def front_priority_map(fronts_payload: dict, board: dict) -> dict[str, dict]:
    fronts = fronts_payload.get("fronts") or board.get("attack_fronts", [])
    result = {}
    for front in fronts:
        primitive_ids = front.get("primitive_ids") or front.get("candidate_ids", [])
        for primitive_id in primitive_ids:
            result[primitive_id] = {
                "front_name": front["name"],
                "priority": front["priority"],
                "contradiction_count": len(front.get("supporting_contradictions", [])),
            }
    return result


def maturity_score(maturity: str) -> int:
    return {
        "verified": 6,
        "runnable": 5,
        "scaffolded": 4,
        "plausible": 3,
        "speculative": 2,
        "blocked": 1,
        "falsified": 0,
    }.get(maturity, 1)


def score_candidate(candidate: dict, primitive_front_map: dict[str, dict]) -> tuple[int, dict]:
    priorities = []
    contradiction_pressure = 0
    front_names = []
    for primitive_id in candidate.get("involved_primitives", []):
        info = primitive_front_map.get(primitive_id)
        if not info:
            continue
        priorities.append(info["priority"])
        contradiction_pressure = max(contradiction_pressure, info["contradiction_count"])
        front_names.append(info["front_name"])

    front_priority = min(priorities) if priorities else 99
    blocker_penalty = len(candidate.get("blocker_assumptions", []))
    prereq_penalty = len(candidate.get("prerequisites", []))
    score = 100
    score -= front_priority * 10
    score += contradiction_pressure * 8
    score += maturity_score(candidate.get("maturity", "")) * 5
    score -= blocker_penalty * 4
    score -= prereq_penalty * 2

    return score, {
        "front_priority": front_priority,
        "contradiction_pressure": contradiction_pressure,
        "blocker_penalty": blocker_penalty,
        "prerequisite_penalty": prereq_penalty,
        "fronts": sorted(set(front_names)),
    }


def rank_candidates(board: dict, fronts_payload: dict) -> dict:
    primitive_front_map = front_priority_map(fronts_payload, board)
    ranked = []
    for candidate in board.get("chain_candidates", []):
        score, reasoning = score_candidate(candidate, primitive_front_map)
        ranked.append(
            {
                "candidate_id": candidate["id"],
                "title": candidate["title"],
                "score": score,
                "maturity": candidate.get("maturity", "unknown"),
                "execution_medium": candidate.get("execution_medium", "unknown"),
                "fronts": reasoning["fronts"],
                "reasoning": reasoning,
            }
        )

    ranked.sort(key=lambda item: (-item["score"], item["candidate_id"]))
    for index, item in enumerate(ranked, start=1):
        item["rank"] = index

    return {
        "candidate_count": len(ranked),
        "ranked_candidates": ranked,
    }

def main() -> None:
    args = parse_args()
    board_path = Path(args.board).resolve()
    fronts_path = Path(args.fronts).resolve() if args.fronts else None
    output = Path(args.output).resolve() if args.output else board_path.with_name("candidate-rankings.json")

    board = load_json(board_path)
    fronts_payload = load_json(fronts_path)
    write_json(output, rank_candidates(board, fronts_payload))
    print(output)

if __name__ == "__main__":
    main()
