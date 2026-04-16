#!/usr/bin/env python3
"""Expand Web3 attack fronts from board state and optional terrain context."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from models import write_json


DEFAULT_FRONT_DESCRIPTORS = {
    "accounting and solvency": {
        "focus": [
            "share or asset conversion drift",
            "withdraw or settlement asymmetry",
            "capital accounting desync",
        ],
        "end_states": ["insolvency", "unfair extraction", "frozen redemptions"],
    },
    "authority and governance": {
        "focus": [
            "privileged transition abuse",
            "governance capture path",
            "emergency power misuse",
        ],
        "end_states": ["treasury loss", "parameter capture", "unauthorized control"],
    },
    "composability and imported trust": {
        "focus": [
            "oracle trust mismatch",
            "callback or integration reentry",
            "external assumption collapse",
        ],
        "end_states": ["bad debt", "stale pricing extraction", "trust boundary violation"],
    },
    "upgrade and initialization": {
        "focus": [
            "reinitializer misuse",
            "implementation takeover",
            "admin-path bypass",
        ],
        "end_states": ["implementation hijack", "role escalation", "permanent compromise"],
    },
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", help="Path to board.json emitted by build_board.py.")
    parser.add_argument(
        "--terrain",
        help="Optional terrain.json path for additional front context.",
    )
    parser.add_argument(
        "--output",
        help="Path to write expanded fronts JSON. Defaults to <board-dir>/fronts.json.",
    )
    return parser.parse_args()


def load_json(path: Path | None) -> dict:
    if path is None:
        return {}
    return json.loads(path.read_text())


def contradiction_hits(front_name: str, contradictions: list[dict]) -> list[str]:
    hits = []
    for contradiction in contradictions:
        tension = contradiction.get("tension", "").lower()
        if front_name == "accounting and solvency" and any(term in tension for term in ("solvency", "oracle")):
            hits.append(contradiction["id"])
        if front_name == "authority and governance" and any(term in tension for term in ("governance", "upgradeable", "govern")):
            hits.append(contradiction["id"])
        if front_name == "composability and imported trust" and any(term in tension for term in ("oracle", "coupled", "integration")):
            hits.append(contradiction["id"])
        if front_name == "upgrade and initialization" and any(term in tension for term in ("upgradeable", "upgrade", "initializer")):
            hits.append(contradiction["id"])
    return sorted(set(hits))


def terrain_context(front_name: str, terrain: dict) -> list[str]:
    if not terrain:
        return []
    context = []
    if front_name == "accounting and solvency":
        context.extend(terrain.get("value_system", {}).get("insolvency_surfaces", []))
    elif front_name == "authority and governance":
        context.extend(terrain.get("authority_system", {}).get("admin_authorities", []))
        context.extend(terrain.get("authority_system", {}).get("upgrade_keys", []))
    elif front_name == "composability and imported trust":
        for key in ("oracle_dependencies", "dex_dependencies", "lending_dependencies", "bridge_dependencies", "callback_surfaces"):
            context.extend(terrain.get("integration_surfaces", {}).get(key, []))
    elif front_name == "upgrade and initialization":
        context.extend(terrain.get("authority_system", {}).get("upgrade_keys", []))
    return sorted(set(context))


def expand_fronts(board: dict, terrain: dict) -> dict:
    contradictions = board.get("contradictions", [])
    expanded = []
    for front in board.get("attack_fronts", []):
        name = front["name"]
        descriptor = DEFAULT_FRONT_DESCRIPTORS.get(name, {"focus": [], "end_states": []})
        expanded.append(
            {
                "id": front["id"],
                "name": name,
                "priority": front["priority"],
                "primitive_ids": front.get("candidate_ids", []),
                "focus_areas": descriptor["focus"],
                "target_end_states": descriptor["end_states"],
                "supporting_contradictions": contradiction_hits(name, contradictions),
                "terrain_context": terrain_context(name, terrain),
                "rationale": front["rationale"],
            }
        )
    return {
        "front_count": len(expanded),
        "fronts": expanded,
    }


def main() -> None:
    args = parse_args()
    board_path = Path(args.board).resolve()
    terrain_path = Path(args.terrain).resolve() if args.terrain else None
    output = Path(args.output).resolve() if args.output else board_path.with_name("fronts.json")

    board = load_json(board_path)
    terrain = load_json(terrain_path)
    write_json(output, expand_fronts(board, terrain))
    print(output)


if __name__ == "__main__":
    main()
