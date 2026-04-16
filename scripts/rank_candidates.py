#!/usr/bin/env python3
"""Rank board candidates by end-state quality, contradiction pressure, proof distance, and economic feasibility."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from models import write_json


END_STATE_WEIGHTS = {
    "insolvency": 18,
    "unfair extraction": 16,
    "treasury loss": 18,
    "governance capture": 17,
    "unauthorized control": 16,
    "implementation takeover": 18,
    "permanent compromise": 18,
    "liveness": 10,
}

BAND_SCORES = {
    "low": 1,
    "medium": 2,
    "high": 3,
}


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
                "target_end_states": front.get("target_end_states", []),
                "terrain_context_count": len(front.get("terrain_context", [])),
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


def end_state_score(candidate: dict, primitive_front_map: dict[str, dict]) -> int:
    text = candidate.get("target_end_state", "").lower()
    score = 0
    for marker, weight in END_STATE_WEIGHTS.items():
        if marker in text:
            score = max(score, weight)
    if score:
        return score
    inferred = []
    for primitive_id in candidate.get("involved_primitives", []):
        inferred.extend(primitive_front_map.get(primitive_id, {}).get("target_end_states", []))
    inferred_text = " ".join(inferred).lower()
    for marker, weight in END_STATE_WEIGHTS.items():
        if marker in inferred_text:
            score = max(score, weight)
    return score or 8


def economic_pressure(candidate: dict) -> tuple[int, dict]:
    profile = candidate.get("economic_profile", {}) or {}
    capital_score = BAND_SCORES.get(profile.get("capital_intensity", "low"), 1)
    liquidity_score = BAND_SCORES.get(profile.get("liquidity_dependency", "low"), 1)
    manipulation_score = BAND_SCORES.get(profile.get("manipulation_surface", "low"), 1)
    timing_score = BAND_SCORES.get(profile.get("timing_dependency", "low"), 1)
    feasibility = int(profile.get("feasibility", 3) or 3)

    realism_bonus = 0
    realism_bonus += (4 - capital_score) * 2
    realism_bonus += (4 - liquidity_score)
    realism_bonus += manipulation_score * 2
    realism_bonus += max(feasibility - 3, 0) * 2
    realism_bonus -= max(capital_score - 2, 0) * 2
    realism_bonus -= max(liquidity_score - 2, 0)
    realism_bonus -= max(timing_score - 2, 0)

    return realism_bonus, {
        "capital_intensity": profile.get("capital_intensity", "low"),
        "liquidity_dependency": profile.get("liquidity_dependency", "low"),
        "manipulation_surface": profile.get("manipulation_surface", "low"),
        "timing_dependency": profile.get("timing_dependency", "low"),
        "feasibility": feasibility,
        "economic_realism_bonus": realism_bonus,
    }


def branch_root(candidate: dict) -> str:
    lineage = candidate.get("candidate_lineage", {}) or {}
    return lineage.get("root_candidate") or candidate.get("id", "unknown")


def lineage_entries(candidate: dict) -> list[dict]:
    lineage = candidate.get("candidate_lineage", {}) or {}
    return lineage.get("lineage", []) or []


def branch_metrics(board: dict) -> tuple[dict[str, int], dict[str, int], dict[str, dict]]:
    family_sizes = {}
    family_active = {}
    family_progress = {}
    for candidate in board.get("chain_candidates", []):
        root = branch_root(candidate)
        family_sizes[root] = family_sizes.get(root, 0) + 1
        if candidate.get("maturity") not in {"blocked", "verified", "falsified"}:
            family_active[root] = family_active.get(root, 0) + 1
        progress = ((candidate.get("candidate_lineage", {}) or {}).get("progress_assessment", {}) or {}).get("classification")
        entry = family_progress.setdefault(root, {"deepened": 0, "lateral": 0, "regressed": 0})
        if progress in entry:
            entry[progress] += 1
    return family_sizes, family_active, family_progress


def branch_decay(candidate: dict, family_sizes: dict[str, int], family_active: dict[str, int], family_progress: dict[str, dict]) -> tuple[int, dict]:
    lineage = candidate.get("candidate_lineage", {}) or {}
    variant = lineage.get("variant", "primary")
    root = branch_root(candidate)
    history = lineage_entries(candidate)
    variant_repeats = sum(1 for item in history if item.get("to_variant") == variant)
    failed_nodes = [item.get("failed_node") for item in history if item.get("failed_node")]
    repeated_failed_node = 0
    if failed_nodes:
        repeated_failed_node = max(failed_nodes.count(node) for node in set(failed_nodes))
    depth = len(history)
    family_size = family_sizes.get(root, 1)
    family_active_count = family_active.get(root, 0)
    progress_counts = family_progress.get(root, {"deepened": 0, "lateral": 0, "regressed": 0})
    posture_bonus = 0
    if progress_counts.get("deepened", 0) > progress_counts.get("regressed", 0) and progress_counts.get("deepened", 0) > 0:
        posture_bonus = 4
        posture = "deepening"
    elif progress_counts.get("regressed", 0) > progress_counts.get("deepened", 0):
        posture_bonus = -8
        posture = "regressing"
    elif progress_counts.get("lateral", 0) > 0:
        posture_bonus = -3
        posture = "stalled"
    else:
        posture = "unclassified"

    penalty = 0
    penalty += max(variant_repeats - 1, 0) * 6
    penalty += max(repeated_failed_node - 1, 0) * 5
    penalty += max(depth - 2, 0) * 2
    penalty += max(family_active_count - 1, 0) * 2
    penalty += max(family_size - 3, 0)
    penalty -= posture_bonus

    return penalty, {
        "root_candidate": root,
        "family_size": family_size,
        "family_active_count": family_active_count,
        "variant_repeats": variant_repeats,
        "repeated_failed_node": repeated_failed_node,
        "posture": posture,
        "posture_bonus": posture_bonus,
        "progress_counts": progress_counts,
        "branch_decay_penalty": penalty,
    }


def contradiction_strength(candidate: dict, contradictions: dict[str, dict]) -> tuple[int, dict]:
    supporting = candidate.get("supporting_contradictions", []) or []
    observed_evidence = candidate.get("observed_evidence", []) or []
    strength = 0
    evidence_native = []
    generic = []
    for contradiction_id in supporting:
        contradiction = contradictions.get(contradiction_id, {})
        contradiction_evidence = contradiction.get("evidence", []) or []
        if contradiction_id.startswith("contr-proof-"):
            strength += 6
            generic.append(contradiction_id)
            if any(token.startswith("state_reached:") for token in contradiction_evidence):
                strength += 6
                evidence_native.append(contradiction_id)
            if any(token.startswith("proof_maturity:assertion-grounded") or token.startswith("proof_maturity:verified") for token in contradiction_evidence):
                strength += 4
            if any(token.startswith("evidence_confidence:high") for token in contradiction_evidence):
                strength += 3
        elif contradiction_id in contradictions:
            strength += 2
    if observed_evidence:
        strength += min(len(observed_evidence), 3) * 2
    return strength, {
        "supporting_contradictions": supporting,
        "evidence_native_contradictions": evidence_native,
        "generic_proof_contradictions": generic,
        "observed_evidence_count": len(observed_evidence),
        "contradiction_strength_bonus": strength,
    }


def score_candidate(candidate: dict, primitive_front_map: dict[str, dict], contradiction_lookup: dict[str, dict], family_sizes: dict[str, int], family_active: dict[str, int], family_progress: dict[str, dict]) -> tuple[int, dict]:
    priorities = []
    contradiction_pressure = 0
    front_names = []
    terrain_context_pressure = 0
    for primitive_id in candidate.get("involved_primitives", []):
        info = primitive_front_map.get(primitive_id)
        if not info:
            continue
        priorities.append(info["priority"])
        contradiction_pressure = max(contradiction_pressure, info["contradiction_count"])
        terrain_context_pressure = max(terrain_context_pressure, info.get("terrain_context_count", 0))
        front_names.append(info["front_name"])

    signal_pressure = len(candidate.get("pressure_signals", []))
    contradiction_pressure = max(contradiction_pressure, len(set(contradiction_lookup) & set(candidate.get("pressure_signals", []))))
    contradiction_bonus, contradiction_reasoning = contradiction_strength(candidate, contradiction_lookup)
    front_priority = min(priorities) if priorities else 99
    blocker_penalty = len(candidate.get("blocker_assumptions", []))
    prereq_penalty = len(candidate.get("prerequisites", []))
    invariant_pressure = len(candidate.get("affected_invariants", []))
    contract_pressure = len(candidate.get("target_contracts", []))
    end_state_pressure = end_state_score(candidate, primitive_front_map)
    economic_bonus, economic_reasoning = economic_pressure(candidate)
    lineage = candidate.get("candidate_lineage", {}) or {}
    variant = lineage.get("variant", "primary")
    variant_bonus = 4 if variant != "primary" else 0
    branch_depth = len(lineage.get("lineage", []))
    branch_penalty, branch_reasoning = branch_decay(candidate, family_sizes, family_active, family_progress)

    score = 100
    score -= front_priority * 10
    score += contradiction_pressure * 10
    score += end_state_pressure
    score += contradiction_bonus
    score += maturity_score(candidate.get("maturity", "")) * 5
    score += invariant_pressure * 4
    score += min(contract_pressure, 3) * 2
    score += min(signal_pressure, 4) * 2
    score += min(terrain_context_pressure, 3)
    score += economic_bonus
    score += variant_bonus
    score += min(branch_depth, 3)
    score -= branch_penalty
    score -= blocker_penalty * 4
    score -= prereq_penalty * 2

    return score, {
        "front_priority": front_priority,
        "contradiction_pressure": contradiction_pressure,
        "end_state_pressure": end_state_pressure,
        "blocker_penalty": blocker_penalty,
        "prerequisite_penalty": prereq_penalty,
        "invariant_pressure": invariant_pressure,
        "contract_pressure": contract_pressure,
        "signal_pressure": signal_pressure,
        "variant": variant,
        "variant_bonus": variant_bonus,
        "branch_depth": branch_depth,
        "branch": branch_reasoning,
        "fronts": sorted(set(front_names)),
        "economic": economic_reasoning,
        "proof_contradictions": contradiction_reasoning,
    }


def rank_candidates(board: dict, fronts_payload: dict) -> dict:
    primitive_front_map = front_priority_map(fronts_payload, board)
    contradiction_lookup = {item["id"]: item for item in board.get("contradictions", [])}
    family_sizes, family_active, family_progress = branch_metrics(board)
    ranked = []
    candidate_map = {candidate["id"]: candidate for candidate in board.get("chain_candidates", [])}
    for candidate in board.get("chain_candidates", []):
        score, reasoning = score_candidate(candidate, primitive_front_map, contradiction_lookup, family_sizes, family_active, family_progress)
        ranked.append(
            {
                "candidate_id": candidate["id"],
                "title": candidate["title"],
                "score": score,
                "maturity": candidate.get("maturity", "unknown"),
                "execution_medium": candidate.get("execution_medium", "unknown"),
                "fronts": reasoning["fronts"],
                "target_end_state": candidate.get("target_end_state", ""),
                "exploit_hypothesis": candidate.get("exploit_hypothesis", ""),
                "economic_profile": candidate.get("economic_profile", {}),
                "reasoning": reasoning,
            }
        )

    ranked.sort(key=lambda item: (-item["score"], item["candidate_id"]))
    for index, item in enumerate(ranked, start=1):
        item["rank"] = index
        candidate = candidate_map[item["candidate_id"]]
        item["why_now"] = f"Rank {index}: {candidate.get('exploit_hypothesis', 'Pressure this candidate next.')}"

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
