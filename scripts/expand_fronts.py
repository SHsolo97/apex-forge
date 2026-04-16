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
    "oracle and pricing": {
        "focus": [
            "stale oracle reads",
            "price manipulation path",
            "pricing trust mismatch",
        ],
        "end_states": ["bad debt", "mispriced liquidation", "stale pricing extraction"],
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
    "hostile token semantics": {
        "focus": [
            "fee-on-transfer or rebasing mismatch",
            "token callback abuse",
            "non-standard ERC20 return behavior",
        ],
        "end_states": ["accounting corruption", "stuck funds", "unexpected control flow"],
    },
    "mev and ordering": {
        "focus": [
            "sandwichable execution",
            "keeper race or liquidation race",
            "ordering-sensitive settlement",
        ],
        "end_states": ["user extraction", "forced slippage loss", "keeper capture"],
    },
    "griefing and liveness": {
        "focus": [
            "blocked exits or queues",
            "unfinishable settlement path",
            "permanent user griefing",
        ],
        "end_states": ["permanent griefing", "frozen protocol path", "liveness loss"],
    },
    "upgrade and initialization": {
        "focus": [
            "reinitializer misuse",
            "implementation takeover",
            "admin-path bypass",
        ],
        "end_states": ["implementation hijack", "role escalation", "permanent compromise"],
    },
    "lifecycle and settlement timing": {
        "focus": [
            "timing-window abuse",
            "delayed settlement mismatch",
            "queue sequencing break",
        ],
        "end_states": ["settlement breakage", "timing-based extraction", "frozen settlement"],
    },
    "cross-chain messaging": {
        "focus": [
            "message replay",
            "origin verification failure",
            "bridge trust collapse",
        ],
        "end_states": ["forged state transition", "cross-domain drain", "replayed message execution"],
    },
}


CONTRADICTION_TERMS = {
    "accounting and solvency": ("solvency", "accounting", "value"),
    "oracle and pricing": ("oracle", "pricing", "freshness"),
    "authority and governance": ("governance", "upgradeable", "govern", "emergency"),
    "composability and imported trust": ("oracle", "coupled", "integration", "trust", "callback"),
    "hostile token semantics": ("token", "callback", "asset-bearing", "non-standard"),
    "mev and ordering": ("mempool", "ordering", "keeper", "race"),
    "griefing and liveness": ("grief", "liveness", "frozen", "queue"),
    "upgrade and initialization": ("upgradeable", "upgrade", "initializer"),
    "lifecycle and settlement timing": ("settlement", "timing", "window", "queue", "lifecycle"),
    "cross-chain messaging": ("cross-chain", "message", "replay", "bridge"),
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
    terms = CONTRADICTION_TERMS.get(front_name, ())
    for contradiction in contradictions:
        tension = contradiction.get("tension", "").lower()
        if any(term in tension for term in terms):
            hits.append(contradiction["id"])
    return sorted(set(hits))


def terrain_context(front_name: str, terrain: dict) -> list[str]:
    if not terrain:
        return []
    context = []
    domain = terrain.get("domain_terrain", {})
    lifecycle_map = domain.get("lifecycle_map", {})
    critical_end_states = domain.get("critical_end_states", {})
    if front_name == "accounting and solvency":
        context.extend(terrain.get("value_system", {}).get("insolvency_surfaces", []))
    elif front_name == "oracle and pricing":
        context.extend(terrain.get("integration_surfaces", {}).get("oracle_dependencies", []))
        context.extend(terrain.get("time_and_ordering", {}).get("oracle_freshness", []))
    elif front_name == "authority and governance":
        context.extend(terrain.get("authority_system", {}).get("admin_authorities", []))
        context.extend(terrain.get("authority_system", {}).get("upgrade_keys", []))
    elif front_name == "composability and imported trust":
        for key in ("oracle_dependencies", "dex_dependencies", "lending_dependencies", "bridge_dependencies", "callback_surfaces"):
            context.extend(terrain.get("integration_surfaces", {}).get(key, []))
    elif front_name == "hostile token semantics":
        context.extend(terrain.get("value_system", {}).get("assets", []))
        context.extend(terrain.get("integration_surfaces", {}).get("callback_surfaces", []))
    elif front_name == "mev and ordering":
        context.extend(terrain.get("time_and_ordering", {}).get("mempool_sensitivity", []))
        context.extend(lifecycle_map.get("ordering_sensitive_edges", []))
    elif front_name == "griefing and liveness":
        context.extend(critical_end_states.get("end_states", []))
        context.extend(terrain.get("time_and_ordering", {}).get("queue_processing", []))
    elif front_name == "upgrade and initialization":
        context.extend(terrain.get("authority_system", {}).get("upgrade_keys", []))
    elif front_name == "lifecycle and settlement timing":
        context.extend(terrain.get("time_and_ordering", {}).get("delayed_settlement", []))
        context.extend(lifecycle_map.get("timing_windows", []))
    elif front_name == "cross-chain messaging":
        context.extend(terrain.get("integration_surfaces", {}).get("bridge_dependencies", []))
        context.extend(domain.get("trust_graph", {}).get("trust_boundaries", []))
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
