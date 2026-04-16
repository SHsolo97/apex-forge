#!/usr/bin/env python3
"""Generate target-aware Foundry proof scaffolds and a proof manifest."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from models import write_json


CONTRACT_RE = re.compile(r"\b(abstract\s+)?contract\s+([A-Za-z_][A-Za-z0-9_]*)")
CONSTRUCTOR_RE = re.compile(r"\bconstructor\s*\(([^)]*)\)")
FUNCTION_RE = re.compile(
    r"\bfunction\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(([^)]*)\)\s*([^\{;]*)",
    re.MULTILINE,
)
SKIP_PARTS = {".git", "node_modules", "lib", "cache", "out", ".apex"}


FALLBACK_FUNCTION_MARKERS = {
    "setup": ("init", "configure", "seed", "set", "create"),
    "trigger": ("deposit", "mint", "borrow", "queue", "request", "update", "swap", "relay"),
    "transition": ("withdraw", "redeem", "settle", "execute", "liquidate", "claim", "finalize", "unlock"),
    "assertion": (),
}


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
    parser.add_argument(
        "--exclude-candidate",
        action="append",
        default=[],
        help="Candidate id to exclude from scaffold generation. Can be supplied multiple times.",
    )
    parser.add_argument(
        "--exclude-attempt",
        action="append",
        default=[],
        help="Attempt key (<candidate-id>@<variant>) to exclude from scaffold generation. Can be supplied multiple times.",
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


def camel_case(value: str) -> str:
    pascal = pascal_case(value)
    return pascal[:1].lower() + pascal[1:] if pascal else "candidate"


def unique(items: list[str]) -> list[str]:
    seen = set()
    result = []
    for item in items:
        if not item or item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result


def candidate_variant(candidate: dict) -> str:
    return candidate.get("proof_plan_state", {}).get("variant") or candidate.get("candidate_lineage", {}).get("variant") or "primary"


def candidate_attempt_key(candidate: dict) -> str:
    return f"{candidate['id']}@{candidate_variant(candidate)}"


def branch_root(candidate: dict) -> str:
    lineage = candidate.get("candidate_lineage", {}) or {}
    return lineage.get("root_candidate") or candidate.get("id", "unknown")


def branch_family_context(board: dict, rankings: dict) -> dict[str, dict]:
    ranking_map = {item["candidate_id"]: item for item in rankings.get("ranked_candidates", [])}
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
            "score": ranking_map.get(candidate.get("id"), {}).get("score"),
            "rank": ranking_map.get(candidate.get("id"), {}).get("rank"),
            "last_failed_node": (candidate.get("proof_plan_state", {}) or {}).get("last_failed_node"),
            "attempt_history": candidate.get("attempt_history", []),
            "branch_parent": (candidate.get("candidate_lineage", {}) or {}).get("branch_parent"),
            "progress": progress,
            "progress_classification": progress_classification,
        }
        family = families.setdefault(root, {
            "root_candidate": root,
            "members": [],
            "deepened_candidates": [],
            "lateral_candidates": [],
            "regressed_candidates": [],
        })
        family["members"].append(entry)
        if progress_classification == "deepened":
            family["deepened_candidates"].append(candidate.get("id"))
        elif progress_classification == "lateral":
            family["lateral_candidates"].append(candidate.get("id"))
        elif progress_classification == "regressed":
            family["regressed_candidates"].append(candidate.get("id"))
    for family in families.values():
        family["members"].sort(key=lambda item: ((item.get("score") is None), -(item.get("score") or 0), item["candidate_id"]))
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
    return families


def candidate_family_view(candidate: dict, family_context: dict[str, dict]) -> dict:
    family = family_context.get(branch_root(candidate), {"root_candidate": branch_root(candidate), "members": [], "top_candidate": candidate.get("id")})
    siblings = [item for item in family.get("members", []) if item.get("candidate_id") != candidate.get("id")]
    sibling_failed_nodes = unique([item.get("last_failed_node") for item in siblings if item.get("last_failed_node")])
    sibling_variants = unique([item.get("variant") for item in siblings if item.get("variant")])
    sibling_refinements = unique([
        entry.get("recommended_refinement")
        for sibling in siblings
        for entry in sibling.get("attempt_history", [])[-2:]
        if entry.get("recommended_refinement")
    ])
    return {
        "root_candidate": family.get("root_candidate"),
        "top_candidate": family.get("top_candidate"),
        "progress_posture": family.get("progress_posture", "unclassified"),
        "deepened_count": family.get("deepened_count", 0),
        "lateral_count": family.get("lateral_count", 0),
        "regressed_count": family.get("regressed_count", 0),
        "sibling_count": len(siblings),
        "sibling_failed_nodes": sibling_failed_nodes[:4],
        "sibling_variants": sibling_variants[:4],
        "sibling_refinements": sibling_refinements[:4],
    }


def family_allows_candidate(candidate: dict, ranked: dict, family_context: dict[str, dict]) -> bool:
    family = family_context.get(branch_root(candidate), {})
    posture = family.get("progress_posture", "unclassified")
    top_candidate = family.get("top_candidate")
    score = ranked.get("score", 0)
    top_score = None
    if family.get("members"):
        top_score = family["members"][0].get("score")
    progress = ((candidate.get("candidate_lineage", {}) or {}).get("progress_assessment", {}) or {}).get("classification", "unclassified")
    if posture == "regressing":
        if candidate.get("id") == top_candidate:
            return True
        if progress == "deepened":
            return True
        if top_score is not None and score >= top_score - 3:
            return True
        return False
    if posture == "stalled":
        if candidate.get("id") == top_candidate:
            return True
        if progress == "deepened":
            return True
        if top_score is not None and score >= top_score - 2:
            return True
        return False
    return True


def select_candidates(board: dict, rankings: dict, limit: int, excluded_ids: set[str], excluded_attempts: set[str]) -> list[dict]:
    candidate_map = {candidate["id"]: candidate for candidate in board.get("chain_candidates", [])}
    family_context = branch_family_context(board, rankings)
    selected = []
    for ranked in rankings.get("ranked_candidates", []):
        candidate = candidate_map.get(ranked["candidate_id"])
        if not candidate:
            continue
        if ranked["candidate_id"] in excluded_ids:
            continue
        if candidate_attempt_key(candidate) in excluded_attempts:
            continue
        if candidate.get("execution_medium") != "foundry":
            continue
        if candidate.get("maturity") == "verified":
            continue
        if not family_allows_candidate(candidate, ranked, family_context):
            continue
        selected.append({"candidate": candidate, "ranking": ranked})
        if len(selected) >= limit:
            break
    return selected


def should_skip(path: Path) -> bool:
    return any(part in SKIP_PARTS for part in path.parts)


def contract_block(source: str, match: re.Match[str]) -> str:
    start = match.start()
    next_match = CONTRACT_RE.search(source, match.end())
    end = next_match.start() if next_match else len(source)
    return source[start:end]


def parse_callable_functions(block: str) -> list[dict]:
    functions = []
    for match in FUNCTION_RE.finditer(block):
        name, params, tail = match.groups()
        lowered = tail.lower()
        if "public" not in lowered and "external" not in lowered:
            continue
        if "view" in lowered or "pure" in lowered:
            continue
        signature = f"{name}({', '.join(part.strip() for part in params.split(',') if part.strip())})"
        functions.append({"name": name, "signature": signature or f"{name}()"})
    deduped = []
    seen = set()
    for item in functions:
        if item["signature"] in seen:
            continue
        seen.add(item["signature"])
        deduped.append(item)
    return deduped[:8]


def discover_contracts(workspace: Path) -> dict[str, dict]:
    discovered = {}
    for path in sorted(workspace.rglob("*.sol")):
        if should_skip(path):
            continue
        source = path.read_text(errors="ignore")
        for match in CONTRACT_RE.finditer(source):
            abstract_marker, name = match.groups()
            block = contract_block(source, match)
            constructor = CONSTRUCTOR_RE.search(block)
            constructor_args = constructor.group(1).strip() if constructor else ""
            callable_functions = parse_callable_functions(block)
            discovered[name] = {
                "name": name,
                "abstract": bool(abstract_marker),
                "source_path": str(path),
                "workspace_relative_path": str(path.relative_to(workspace)),
                "constructor_signature": constructor_args,
                "deployable": not abstract_marker and not constructor_args,
                "callable_functions": callable_functions,
            }
    return discovered


def resolve_target_contracts(candidate: dict, workspace: Path, output_dir: Path, discovered: dict[str, dict]) -> list[dict]:
    resolved = []
    for contract_name in candidate.get("target_contracts", []):
        info = discovered.get(contract_name)
        if not info:
            resolved.append(
                {
                    "name": contract_name,
                    "resolved": False,
                    "deployable": False,
                    "workspace_relative_path": None,
                    "test_import_path": None,
                    "constructor_signature": None,
                    "callable_functions": [],
                }
            )
            continue
        resolved.append(
            {
                **info,
                "resolved": True,
                "test_import_path": f'../workspace/{info["workspace_relative_path"]}',
            }
        )
    return resolved


def variant_refinements(candidate: dict) -> list[str]:
    history = candidate.get("attempt_history", []) or []
    refinements = [entry.get("recommended_refinement") for entry in history[-3:]]
    return unique([item for item in refinements if item])


def sibling_focus(candidate: dict) -> str | None:
    return ((candidate.get("candidate_lineage", {}) or {}).get("sibling_focus"))


def build_setup_steps(candidate: dict, resolved_contracts: list[dict], family_view: dict) -> list[str]:
    steps = []
    variant = candidate_variant(candidate)
    focus = sibling_focus(candidate)
    if variant == "setup-deepening":
        steps.append("Rebuild fixture and environment setup before retrying the exploit path.")
    if focus:
        steps.append(f"Shape setup around sibling focus `{focus}` instead of reusing the parent branch unchanged.")
    if not resolved_contracts:
        steps.append("Resolve target contracts from the workspace before writing a concrete harness.")
    for contract in resolved_contracts:
        if not contract.get("resolved"):
            steps.append(f"Locate the source file for {contract['name']} inside the target workspace.")
            continue
        if contract.get("deployable"):
            steps.append(f"Deploy {contract['name']} directly in setUp using its zero-arg constructor.")
        elif contract.get("constructor_signature"):
            steps.append(
                f"Resolve constructor args for {contract['name']}({contract['constructor_signature']}) from deployment scripts or fixtures."
            )
        else:
            steps.append(f"Bind {contract['name']} to a deployed instance or fixture before the exploit sequence.")
    if family_view.get("sibling_count"):
        steps.append(f"Respect sibling branch history from root {family_view['root_candidate']} with {family_view['sibling_count']} sibling branches.")
    if family_view.get("progress_posture") in {"stalled", "regressing"}:
        steps.append(f"Compensate for family posture `{family_view['progress_posture']}` before reusing this branch shape.")
    for refinement in family_view.get("sibling_refinements", [])[:2]:
        steps.append(f"Avoid prior sibling dead-end by incorporating: {refinement}")
    steps.extend(candidate.get("setup_requirements", []))
    steps.extend(variant_refinements(candidate))
    steps.extend(candidate.get("prerequisites", []))
    return unique(steps)[:14]


def pick_function(functions: list[dict], preferred_markers: tuple[str, ...], fallback_index: int = 0) -> dict | None:
    lowered_markers = tuple(marker.lower() for marker in preferred_markers)
    for fn in functions:
        name = fn["name"].lower()
        if any(marker in name for marker in lowered_markers):
            return fn
    if functions:
        return functions[min(fallback_index, len(functions) - 1)]
    return None


def stage_from_text(text: str) -> str:
    lowered = text.lower()
    if any(term in lowered for term in ("setup", "bind", "deploy", "fixture", "precondition", "baseline")):
        return "setup"
    if any(term in lowered for term in ("assert", "prove", "final state", "break ", "resolve tension")):
        return "assertion"
    if any(term in lowered for term in ("transition", "settle", "withdraw", "redeem", "execute", "liquidate", "claim", "unlock")):
        return "transition"
    return "trigger"


def sequence_step_from_state_target(target: str, resolved_contracts: list[dict]) -> str:
    lowered_target = target.lower()
    for contract in resolved_contracts:
        contract_name = contract.get("name", "")
        functions = contract.get("callable_functions", [])
        if contract_name and contract_name.lower() in lowered_target:
            fn = pick_function(functions, FALLBACK_FUNCTION_MARKERS["trigger"], 0)
            if fn:
                return f"Use {contract_name}.{fn['signature']} to begin driving the state target `{target}`."
            return f"Drive the `{target}` state target through {contract_name}."
        for fn in functions:
            if fn["name"].lower() in lowered_target:
                return f"Invoke {contract_name}.{fn['signature']} to satisfy state target `{target}`."
    return f"Construct a transition that satisfies state target `{target}`."


def sequence_step_from_contradiction(contradiction_id: str, evidence: list[str], resolved_contracts: list[dict]) -> str:
    evidence_text = " ".join(evidence).lower()
    for contract in resolved_contracts:
        for fn in contract.get("callable_functions", []):
            if fn["name"].lower() in evidence_text:
                return f"Pressure contradiction `{contradiction_id}` through {contract['name']}.{fn['signature']} using evidence-backed state shaping."
    if evidence:
        return f"Pressure contradiction `{contradiction_id}` using evidence surfaces: {', '.join(evidence[:3])}."
    return f"Pressure contradiction `{contradiction_id}` directly in the exploit sequence."


def build_transaction_sequence(candidate: dict, resolved_contracts: list[dict], family_view: dict) -> list[str]:
    steps = []
    variant = candidate_variant(candidate)
    focus = sibling_focus(candidate)
    proof_plan = candidate.get("proof_plan_state", {}) or {}
    last_failed_node = proof_plan.get("last_failed_node")
    steps.append("Establish attacker-controlled baseline state and actor addresses.")
    if focus:
        steps.append(f"Drive a branch-specific sequence for sibling focus `{focus}` rather than only replaying the parent order.")
    if variant == "sequence-deepening" and last_failed_node:
        steps.append(f"Re-enter the previously failed sequence node with tighter setup: {last_failed_node}")
    if family_view.get("top_candidate") and family_view.get("top_candidate") != candidate.get("id"):
        steps.append(f"Differentiate this branch from sibling leader {family_view['top_candidate']} while preserving the same end-state objective.")
    if family_view.get("progress_posture") == "regressing":
        steps.append("Force a meaningfully different path from regressing sibling branches before claiming progress.")
    elif variant == "trigger-deepening" and last_failed_node:
        steps.append(f"Cross the previously failed trigger boundary deliberately: {last_failed_node}")
    elif variant == "transition-deepening" and last_failed_node:
        steps.append(f"Drive the state transition past the prior blocker: {last_failed_node}")
    for requirement in candidate.get("setup_requirements", [])[:4]:
        steps.append(f"Satisfy setup requirement: {requirement}")
    for contradiction_id in candidate.get("supporting_contradictions", [])[:3]:
        evidence = candidate.get("supporting_contradiction_evidence", {}).get(contradiction_id, [])
        steps.append(sequence_step_from_contradiction(contradiction_id, evidence, resolved_contracts))
    for target in candidate.get("state_transition_targets", [])[:4]:
        steps.append(sequence_step_from_state_target(target, resolved_contracts))
    if last_failed_node:
        steps.append(f"Refine and rerun failed node: {last_failed_node}")
    for sibling_node in family_view.get("sibling_failed_nodes", [])[:2]:
        if sibling_node != last_failed_node:
            steps.append(f"Avoid sibling branch failure mode around node: {sibling_node}")
    if not candidate.get("supporting_contradictions") and not candidate.get("state_transition_targets"):
        for contract in resolved_contracts[:2]:
            fn = pick_function(contract.get("callable_functions", []), FALLBACK_FUNCTION_MARKERS["trigger"], 0)
            if fn:
                steps.append(f"Invoke {contract['name']}.{fn['signature']} to open the exploit state transition.")
    if candidate.get("exploit_hypothesis"):
        steps.append(f"Pressure the rewritten hypothesis directly: {candidate.get('exploit_hypothesis')}")
    steps.append(f"Assert the protocol lands in the target end-state: {candidate.get('target_end_state', 'protocol failure')}")
    return unique(steps)[:12]


def build_attack_steps(candidate: dict, resolved_contracts: list[dict], transaction_sequence: list[str], family_view: dict) -> list[str]:
    steps = []
    variant = candidate_variant(candidate)
    focus = sibling_focus(candidate)
    steps.append(candidate.get("attacker_objective") or candidate.get("exploit_hypothesis", "Drive the candidate toward its target end-state."))
    if focus:
        steps.append(f"Use sibling focus `{focus}` as the primary attack posture for this branch.")
    steps.append(f"Operate in variant `{variant}` for this wave.")
    for primitive_id in candidate.get("supporting_primitives", [])[:4]:
        steps.append(f"Use primitive `{primitive_id}` as part of the exploit chain.")
    for contradiction_id in candidate.get("supporting_contradictions", [])[:3]:
        steps.append(f"Collapse contradiction `{contradiction_id}` before attempting end-state extraction.")
    steps.extend(variant_refinements(candidate)[:2])
    if family_view.get("sibling_variants"):
        steps.append("Sibling variants already explored: " + ", ".join(family_view["sibling_variants"][:3]))
    if family_view.get("progress_posture") == "regressing":
        steps.append("Do not repeat regressing sibling tactics without a distinct hypothesis change.")
    steps.extend(transaction_sequence[:4])
    return unique(steps)[:12]


def build_assertions(candidate: dict, transaction_sequence: list[str], family_view: dict) -> list[str]:
    assertions = []
    variant = candidate_variant(candidate)
    focus = sibling_focus(candidate)
    proof_plan = candidate.get("proof_plan_state", {}) or {}
    if variant == "assertion-deepening" and proof_plan.get("last_failed_node"):
        assertions.append(f"Re-check previously failed assertion target: {proof_plan['last_failed_node']}")
    if family_view.get("sibling_failed_nodes"):
        assertions.append("Assert this branch avoids previously failed sibling nodes before claiming end-state success.")
    if family_view.get("progress_posture") == "regressing":
        assertions.append("Assert this branch reaches a deeper plan node than the regressing family baseline.")
    if focus:
        assertions.append(f"Assert this sibling focus `{focus}` reaches a stronger end-state than the parent branch.")
    assertions.extend(candidate.get("assertion_targets", []))
    assertions.extend(candidate.get("falsification_conditions", [])[:2])
    if transaction_sequence:
        assertions.append("Assert the exploit path succeeds only after the planned sequence, not from baseline setup alone.")
    if not assertions:
        assertions.append("Replace the placeholder assertion with a measurable protocol failure condition.")
    return unique(assertions)[:9]


def proof_plan_state(candidate: dict, transaction_sequence: list[str], success_assertions: list[str]) -> dict:
    existing = dict(candidate.get("proof_plan_state", {}))
    prior_sequence_nodes = existing.get("sequence_nodes", [])
    prior_assertion_nodes = existing.get("assertion_nodes", [])
    existing["plan_nodes"] = existing.get("plan_nodes", ["setup", "trigger", "transition", "assertion"])
    existing["prior_sequence_nodes"] = unique(prior_sequence_nodes)
    existing["prior_assertion_nodes"] = unique(prior_assertion_nodes)
    existing["sequence_nodes"] = list(transaction_sequence)
    existing["assertion_nodes"] = list(success_assertions)
    return existing


def build_manifest_entry(item: dict, test_file: Path, workspace: Path, project_root: Path, resolved_contracts: list[dict], family_view: dict) -> dict:
    candidate = item["candidate"]
    ranking = item["ranking"]
    transaction_sequence = build_transaction_sequence(candidate, resolved_contracts, family_view)
    success_assertions = build_assertions(candidate, transaction_sequence, family_view)
    variant = candidate_variant(candidate)
    attempt_key = candidate_attempt_key(candidate)
    observed_evidence = (candidate.get("observed_evidence") or [])[-1] if candidate.get("observed_evidence") else {}
    conversion_mode = bool(((candidate.get("candidate_lineage") or {}).get("sibling_focus")) and observed_evidence)
    return {
        "candidate_id": candidate["id"],
        "candidate_variant": variant,
        "attempt_key": attempt_key,
        "title": candidate["title"],
        "rank": ranking["rank"],
        "score": ranking["score"],
        "fronts": ranking.get("fronts", []),
        "maturity": candidate.get("maturity", "unknown"),
        "execution_medium": candidate.get("execution_medium", "unknown"),
        "target_end_state": candidate.get("target_end_state", ""),
        "affected_invariants": candidate.get("affected_invariants", []),
        "target_contracts": candidate.get("target_contracts", []),
        "resolved_target_contracts": resolved_contracts,
        "exploit_hypothesis": candidate.get("exploit_hypothesis", ""),
        "attacker_objective": candidate.get("attacker_objective", ""),
        "supporting_contradictions": candidate.get("supporting_contradictions", []),
        "supporting_contradiction_evidence": candidate.get("supporting_contradiction_evidence", {}),
        "supporting_primitives": candidate.get("supporting_primitives", []),
        "blocker_assumptions": candidate.get("blocker_assumptions", []),
        "open_blockers": candidate.get("open_blockers", []),
        "resolved_blockers": candidate.get("resolved_blockers", []),
        "prerequisites": candidate.get("prerequisites", []),
        "family_view": family_view,
        "observed_evidence": observed_evidence,
        "setup_steps": build_setup_steps(candidate, resolved_contracts, family_view),
        "state_transition_targets": candidate.get("state_transition_targets", []),
        "attack_steps": build_attack_steps(candidate, resolved_contracts, transaction_sequence, family_view),
        "success_assertions": success_assertions,
        "falsification_conditions": candidate.get("falsification_conditions", []),
        "scaffold_status": "generated",
        "workspace": str(workspace),
        "project_root": str(project_root),
        "test_file": str(test_file),
        "test_contract": test_file.name.removesuffix(".t.sol"),
        "attacker_capabilities": [
            "arbitrary caller",
            "custom state setup",
            "transaction ordering control as needed",
        ],
        "transaction_sequence": transaction_sequence,
        "proof_state": "conversion-planned" if conversion_mode else "contradiction-planned",
        "real_execution_mode": "mev-conversion-observation" if conversion_mode and is_mev_candidate({"fronts": ranking.get("fronts", []), "affected_invariants": candidate.get("affected_invariants", []), "target_end_state": candidate.get("target_end_state", ""), "exploit_hypothesis": candidate.get("exploit_hypothesis", ""), "attacker_objective": candidate.get("attacker_objective", ""), "target_contracts": candidate.get("target_contracts", [])}) else "oracle-conversion-observation" if conversion_mode and is_oracle_candidate({"fronts": ranking.get("fronts", []), "affected_invariants": candidate.get("affected_invariants", []), "target_end_state": candidate.get("target_end_state", ""), "exploit_hypothesis": candidate.get("exploit_hypothesis", ""), "attacker_objective": candidate.get("attacker_objective", ""), "target_contracts": candidate.get("target_contracts", [])}) else "cross-chain-conversion-observation" if conversion_mode and is_cross_chain_candidate({"fronts": ranking.get("fronts", []), "affected_invariants": candidate.get("affected_invariants", []), "target_end_state": candidate.get("target_end_state", ""), "exploit_hypothesis": candidate.get("exploit_hypothesis", ""), "attacker_objective": candidate.get("attacker_objective", ""), "target_contracts": candidate.get("target_contracts", [])}) else "token-conversion-observation" if conversion_mode and is_token_candidate({"fronts": ranking.get("fronts", []), "affected_invariants": candidate.get("affected_invariants", []), "target_end_state": candidate.get("target_end_state", ""), "exploit_hypothesis": candidate.get("exploit_hypothesis", ""), "attacker_objective": candidate.get("attacker_objective", ""), "target_contracts": candidate.get("target_contracts", [])}) else "accounting-conversion-observation" if conversion_mode and is_accounting_candidate({"fronts": ranking.get("fronts", []), "affected_invariants": candidate.get("affected_invariants", []), "target_end_state": candidate.get("target_end_state", ""), "exploit_hypothesis": candidate.get("exploit_hypothesis", ""), "attacker_objective": candidate.get("attacker_objective", "")}) else "liveness-conversion-observation" if conversion_mode and is_liveness_candidate({"fronts": ranking.get("fronts", []), "affected_invariants": candidate.get("affected_invariants", []), "target_end_state": candidate.get("target_end_state", ""), "exploit_hypothesis": candidate.get("exploit_hypothesis", ""), "attacker_objective": candidate.get("attacker_objective", ""), "target_contracts": candidate.get("target_contracts", [])}) else "oracle-observation" if is_oracle_candidate({"fronts": ranking.get("fronts", []), "affected_invariants": candidate.get("affected_invariants", []), "target_end_state": candidate.get("target_end_state", ""), "exploit_hypothesis": candidate.get("exploit_hypothesis", ""), "attacker_objective": candidate.get("attacker_objective", ""), "target_contracts": candidate.get("target_contracts", [])}) else "mev-observation" if is_mev_candidate({"fronts": ranking.get("fronts", []), "affected_invariants": candidate.get("affected_invariants", []), "target_end_state": candidate.get("target_end_state", ""), "exploit_hypothesis": candidate.get("exploit_hypothesis", ""), "attacker_objective": candidate.get("attacker_objective", ""), "target_contracts": candidate.get("target_contracts", [])}) else "cross-chain-observation" if is_cross_chain_candidate({"fronts": ranking.get("fronts", []), "affected_invariants": candidate.get("affected_invariants", []), "target_end_state": candidate.get("target_end_state", ""), "exploit_hypothesis": candidate.get("exploit_hypothesis", ""), "attacker_objective": candidate.get("attacker_objective", ""), "target_contracts": candidate.get("target_contracts", [])}) else "token-observation" if is_token_candidate({"fronts": ranking.get("fronts", []), "affected_invariants": candidate.get("affected_invariants", []), "target_end_state": candidate.get("target_end_state", ""), "exploit_hypothesis": candidate.get("exploit_hypothesis", ""), "attacker_objective": candidate.get("attacker_objective", ""), "target_contracts": candidate.get("target_contracts", [])}) else "liveness-observation" if is_liveness_candidate({"fronts": ranking.get("fronts", []), "affected_invariants": candidate.get("affected_invariants", []), "target_end_state": candidate.get("target_end_state", ""), "exploit_hypothesis": candidate.get("exploit_hypothesis", ""), "attacker_objective": candidate.get("attacker_objective", ""), "target_contracts": candidate.get("target_contracts", [])}) else "accounting-observation" if is_accounting_candidate({"fronts": ranking.get("fronts", []), "affected_invariants": candidate.get("affected_invariants", []), "target_end_state": candidate.get("target_end_state", ""), "exploit_hypothesis": candidate.get("exploit_hypothesis", ""), "attacker_objective": candidate.get("attacker_objective", "")}) else "planned-placeholder",
        "proof_plan_state": proof_plan_state(candidate, transaction_sequence, success_assertions),
        "project_files": {
            "test_file": str(test_file),
            "metadata_file": "proof-context.json",
            "foundry_config": "foundry.toml",
        },
    }


def escape_solidity_string(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"')


def render_imports(resolved_contracts: list[dict]) -> str:
    imports = []
    seen = set()
    for contract in resolved_contracts:
        if not contract.get("resolved") or not contract.get("test_import_path"):
            continue
        line = f'import "{contract["test_import_path"]}";'
        if line in seen:
            continue
        seen.add(line)
        imports.append(line)
    return "\n".join(imports)


def render_declarations(resolved_contracts: list[dict]) -> str:
    declarations = []
    for contract in resolved_contracts:
        if contract.get("resolved"):
            declarations.append(f"    {contract['name']} internal {camel_case(contract['name'])};")
        else:
            declarations.append(f"    address internal {camel_case(contract['name'])}Target;")
    declarations.extend([
        "    address internal primaryTarget;",
        "    address internal attacker;",
        "    address internal victim;",
    ])
    return "\n".join(declarations)


def render_setup_body(manifest_entry: dict) -> str:
    lines = [
        "        attacker = address(0xA11CE);",
        "        victim = address(0xB0B);",
    ]
    primary_target_set = False
    for contract in manifest_entry.get("resolved_target_contracts", []):
        if not contract.get("resolved"):
            lines.append(f"        // TODO: locate and bind {contract['name']} from the target workspace.")
            continue
        if contract.get("deployable"):
            lines.append(f"        {camel_case(contract['name'])} = new {contract['name']}();")
            if not primary_target_set:
                lines.append(f"        primaryTarget = address({camel_case(contract['name'])});")
                primary_target_set = True
            lines.append(f"        // Deployed from {contract['workspace_relative_path']}.")
        elif contract.get("constructor_signature"):
            lines.append(
                f"        // TODO: instantiate {contract['name']} with constructor args: {contract['constructor_signature']}."
            )
            lines.append(f"        // Source: {contract['workspace_relative_path']}")
        else:
            lines.append(f"        // TODO: bind {contract['name']} using a deployed fixture or forked address.")
            lines.append(f"        // Source: {contract['workspace_relative_path']}")
    for step in manifest_entry.get("setup_steps", []):
        lines.append(f"        // Setup step: {step}")
    return "\n".join(lines)


def render_comment_block(items: list[str], prefix: str = "        // - ") -> str:
    return "\n".join(f"{prefix}{item}" for item in items) or f"{prefix}none recorded"


def is_accounting_candidate(manifest_entry: dict) -> bool:
    fronts = set(manifest_entry.get("fronts", []))
    invariants = set(manifest_entry.get("affected_invariants", []))
    text = " ".join(
        manifest_entry.get("fronts", [])
        + manifest_entry.get("affected_invariants", [])
        + [
            manifest_entry.get("target_end_state", ""),
            manifest_entry.get("exploit_hypothesis", ""),
            manifest_entry.get("attacker_objective", ""),
        ]
    ).lower()
    if "oracle and pricing" in fronts and "accounting and solvency" not in fronts:
        return False
    if "hostile token semantics" in fronts and "accounting and solvency" not in fronts:
        return False
    if ("griefing and liveness" in fronts or "lifecycle and settlement timing" in fronts) and "accounting and solvency" not in fronts:
        return False
    return (
        "accounting and solvency" in fronts
        or "inv-accounting" in invariants
        or any(term in text for term in ("accounting", "solvency", "share", "asset", "vault", "redeem", "withdraw"))
    )


def is_oracle_candidate(manifest_entry: dict) -> bool:
    fronts = set(manifest_entry.get("fronts", []))
    invariants = set(manifest_entry.get("affected_invariants", []))
    text = " ".join(
        manifest_entry.get("fronts", [])
        + manifest_entry.get("affected_invariants", [])
        + [
            manifest_entry.get("target_end_state", ""),
            manifest_entry.get("exploit_hypothesis", ""),
            manifest_entry.get("attacker_objective", ""),
            " ".join(manifest_entry.get("target_contracts", [])),
        ]
    ).lower()
    return (
        "oracle and pricing" in fronts
        or ("inv-integrations" in invariants and "oracle" in text)
        or any(term in text for term in ("oracle", "pricing", "price", "latestanswer", "twap", "chainlink"))
    )


def is_token_candidate(manifest_entry: dict) -> bool:
    fronts = set(manifest_entry.get("fronts", []))
    invariants = set(manifest_entry.get("affected_invariants", []))
    text = " ".join(
        manifest_entry.get("fronts", [])
        + manifest_entry.get("affected_invariants", [])
        + [
            manifest_entry.get("target_end_state", ""),
            manifest_entry.get("exploit_hypothesis", ""),
            manifest_entry.get("attacker_objective", ""),
            " ".join(manifest_entry.get("target_contracts", [])),
        ]
    ).lower()
    return (
        "hostile token semantics" in fronts
        or ("inv-integrations" in invariants and "token" in text)
        or any(term in text for term in ("token", "erc20", "fee-on-transfer", "callback", "transferfrom", "approve"))
    )


def is_liveness_candidate(manifest_entry: dict) -> bool:
    fronts = set(manifest_entry.get("fronts", []))
    invariants = set(manifest_entry.get("affected_invariants", []))
    text = " ".join(
        manifest_entry.get("fronts", [])
        + manifest_entry.get("affected_invariants", [])
        + [
            manifest_entry.get("target_end_state", ""),
            manifest_entry.get("exploit_hypothesis", ""),
            manifest_entry.get("attacker_objective", ""),
            " ".join(manifest_entry.get("target_contracts", [])),
        ]
    ).lower()
    return (
        "griefing and liveness" in fronts
        or "lifecycle and settlement timing" in fronts
        or ("inv-lifecycle" in invariants and any(term in text for term in ("queue", "claim", "settle", "finalize", "unlock", "liveness", "grief")))
        or any(term in text for term in ("queue", "claim", "settle", "finalize", "unlock", "pending", "stuck", "liveness", "grief"))
    )


def is_mev_candidate(manifest_entry: dict) -> bool:
    fronts = set(manifest_entry.get("fronts", []))
    invariants = set(manifest_entry.get("affected_invariants", []))
    text = " ".join(
        manifest_entry.get("fronts", [])
        + manifest_entry.get("affected_invariants", [])
        + [
            manifest_entry.get("target_end_state", ""),
            manifest_entry.get("exploit_hypothesis", ""),
            manifest_entry.get("attacker_objective", ""),
            " ".join(manifest_entry.get("target_contracts", [])),
        ]
    ).lower()
    return (
        "mev and ordering" in fronts
        or ("inv-lifecycle" in invariants and any(term in text for term in ("ordering", "mempool", "keeper", "race", "sandwich", "slippage")))
        or ("inv-accounting" in invariants and any(term in text for term in ("ordering", "mempool", "quote", "price impact", "sandwich")))
        or any(term in text for term in ("mev", "ordering", "mempool", "keeper", "sandwich", "front-run", "back-run", "reorder"))
    )


def is_cross_chain_candidate(manifest_entry: dict) -> bool:
    fronts = set(manifest_entry.get("fronts", []))
    invariants = set(manifest_entry.get("affected_invariants", []))
    text = " ".join(
        manifest_entry.get("fronts", [])
        + manifest_entry.get("affected_invariants", [])
        + [
            manifest_entry.get("target_end_state", ""),
            manifest_entry.get("exploit_hypothesis", ""),
            manifest_entry.get("attacker_objective", ""),
            " ".join(manifest_entry.get("target_contracts", [])),
        ]
    ).lower()
    return (
        "cross-chain messaging" in fronts
        or ("inv-integrations" in invariants and any(term in text for term in ("bridge", "message", "origin", "replay", "layerzero", "wormhole", "ccip")))
        or ("inv-authority" in invariants and any(term in text for term in ("origin", "message", "replay", "bridge")))
        or any(term in text for term in ("cross-chain", "bridge", "message", "origin", "replay", "layerzero", "wormhole", "ccip", "lzreceive"))
    )


def render_accounting_helpers(manifest_entry: dict) -> str:
    if not is_accounting_candidate(manifest_entry):
        return ""
    return '''
error ApexAccountingObservation(
    uint256 assetsBefore,
    uint256 assetsAfter,
    uint256 supplyBefore,
    uint256 supplyAfter,
    uint256 attackerBefore,
    uint256 attackerAfter,
    uint256 actionAttempted,
    uint256 actionSucceeded,
    uint256 deltaObserved
);

struct AccountingSnapshot {
    uint256 totalAssets;
    uint256 totalSupply;
    uint256 attackerBalance;
}

    function _readUint(address target, bytes4 selector) internal view returns (bool, uint256) {
        (bool ok, bytes memory data) = target.staticcall(abi.encodeWithSelector(selector));
        if (!ok || data.length < 32) {
            return (false, 0);
        }
        return (true, abi.decode(data, (uint256)));
    }

    function _readBalanceOf(address target, address owner) internal view returns (bool, uint256) {
        (bool ok, bytes memory data) = target.staticcall(abi.encodeWithSignature("balanceOf(address)", owner));
        if (!ok || data.length < 32) {
            return (false, 0);
        }
        return (true, abi.decode(data, (uint256)));
    }

    function _snapshotAccounting(address target) internal view returns (AccountingSnapshot memory snapshot) {
        (, snapshot.totalAssets) = _readUint(target, bytes4(keccak256("totalAssets()")));
        (, snapshot.totalSupply) = _readUint(target, bytes4(keccak256("totalSupply()")));
        (, snapshot.attackerBalance) = _readBalanceOf(target, attacker);
    }

    function _callUintAddress(address target, string memory signature, uint256 amount, address receiver) internal returns (bool) {
        (bool ok,) = target.call(abi.encodeWithSignature(signature, amount, receiver));
        return ok;
    }

    function _callUint(address target, string memory signature, uint256 amount) internal returns (bool) {
        (bool ok,) = target.call(abi.encodeWithSignature(signature, amount));
        return ok;
    }

    function _callUintAddressAddress(address target, string memory signature, uint256 amount, address receiver, address owner) internal returns (bool) {
        (bool ok,) = target.call(abi.encodeWithSignature(signature, amount, receiver, owner));
        return ok;
    }

    function _exerciseAccountingPath(address target) internal returns (bool attempted, bool succeeded) {
        attempted = true;
        if (_callUintAddress(target, "deposit(uint256,address)", 1, attacker)) return (true, true);
        if (_callUint(target, "deposit(uint256)", 1)) return (true, true);
        if (_callUintAddress(target, "mint(uint256,address)", 1, attacker)) return (true, true);
        if (_callUint(target, "mint(uint256)", 1)) return (true, true);
        if (_callUintAddressAddress(target, "withdraw(uint256,address,address)", 1, attacker, attacker)) return (true, true);
        if (_callUintAddress(target, "withdraw(uint256,address)", 1, attacker)) return (true, true);
        if (_callUint(target, "withdraw(uint256)", 1)) return (true, true);
        if (_callUintAddressAddress(target, "redeem(uint256,address,address)", 1, attacker, attacker)) return (true, true);
        if (_callUintAddress(target, "redeem(uint256,address)", 1, attacker)) return (true, true);
        if (_callUint(target, "redeem(uint256)", 1)) return (true, true);
        return (true, false);
    }

    function _observedAccountingDelta(AccountingSnapshot memory beforeState, AccountingSnapshot memory afterState) internal pure returns (bool) {
        return beforeState.totalAssets != afterState.totalAssets
            || beforeState.totalSupply != afterState.totalSupply
            || beforeState.attackerBalance != afterState.attackerBalance;
    }
'''


def render_oracle_helpers(manifest_entry: dict) -> str:
    if not is_oracle_candidate(manifest_entry):
        return ""
    return '''
error ApexOracleObservation(
    int256 priceBefore,
    int256 priceAfter,
    uint256 readSucceeded,
    uint256 updateAttempted,
    uint256 updateSucceeded,
    uint256 deltaObserved
);

error ApexOracleConversionObservation(
    int256 priceBefore,
    int256 priceAfter,
    uint256 deltaObserved,
    uint256 conversionReady
);

struct OracleSnapshot {
    bool readSucceeded;
    int256 price;
}

    function _snapshotOracle(address target) internal view returns (OracleSnapshot memory snapshot) {
        (bool ok, bytes memory data) = target.staticcall(abi.encodeWithSignature("latestRoundData()"));
        if (ok && data.length >= 160) {
            (, int256 answer,,,) = abi.decode(data, (uint80, int256, uint256, uint256, uint80));
            snapshot.readSucceeded = true;
            snapshot.price = answer;
            return snapshot;
        }
        (ok, data) = target.staticcall(abi.encodeWithSignature("latestAnswer()"));
        if (ok && data.length >= 32) {
            snapshot.readSucceeded = true;
            snapshot.price = abi.decode(data, (int256));
            return snapshot;
        }
        (ok, data) = target.staticcall(abi.encodeWithSignature("price()"));
        if (ok && data.length >= 32) {
            snapshot.readSucceeded = true;
            snapshot.price = int256(abi.decode(data, (uint256)));
            return snapshot;
        }
        (ok, data) = target.staticcall(abi.encodeWithSignature("getPrice()"));
        if (ok && data.length >= 32) {
            snapshot.readSucceeded = true;
            snapshot.price = int256(abi.decode(data, (uint256)));
            return snapshot;
        }
    }

    function _exerciseOraclePath(address target, int256 beforePrice) internal returns (bool attempted, bool succeeded) {
        attempted = true;
        (bool ok,) = target.call(abi.encodeWithSignature("setPrice(int256)", beforePrice + 1));
        if (ok) return (true, true);
        (ok,) = target.call(abi.encodeWithSignature("setPrice(uint256)", uint256(beforePrice >= 0 ? beforePrice + int256(1) : int256(1))));
        if (ok) return (true, true);
        (ok,) = target.call(abi.encodeWithSignature("updateAnswer(int256)", beforePrice + 1));
        if (ok) return (true, true);
        (ok,) = target.call(abi.encodeWithSignature("update(int256)", beforePrice + 1));
        if (ok) return (true, true);
        (ok,) = target.call(abi.encodeWithSignature("poke()"));
        if (ok) return (true, true);
        return (true, false);
    }
'''


def render_token_helpers(manifest_entry: dict) -> str:
    if not is_token_candidate(manifest_entry):
        return ""
    return '''
error ApexTokenObservation(
    uint256 senderBefore,
    uint256 senderAfter,
    uint256 receiverBefore,
    uint256 receiverAfter,
    uint256 transferAttempted,
    uint256 transferSucceeded,
    uint256 deltaObserved,
    uint256 mismatchObserved
);

error ApexTokenConversionObservation(
    uint256 senderBefore,
    uint256 senderAfter,
    uint256 receiverBefore,
    uint256 receiverAfter,
    uint256 mismatchObserved,
    uint256 conversionReady
);

struct TokenSnapshot {
    bool readSucceeded;
    uint256 senderBalance;
    uint256 receiverBalance;
}

    function _snapshotToken(address target) internal view returns (TokenSnapshot memory snapshot) {
        (bool senderOk, bytes memory senderData) = target.staticcall(abi.encodeWithSignature("balanceOf(address)", address(this)));
        (bool receiverOk, bytes memory receiverData) = target.staticcall(abi.encodeWithSignature("balanceOf(address)", victim));
        if (senderOk && senderData.length >= 32 && receiverOk && receiverData.length >= 32) {
            snapshot.readSucceeded = true;
            snapshot.senderBalance = abi.decode(senderData, (uint256));
            snapshot.receiverBalance = abi.decode(receiverData, (uint256));
        }
    }

    function _seedTokenPath(address target) internal returns (bool seeded) {
        (bool ok,) = target.call(abi.encodeWithSignature("mint(address,uint256)", address(this), 10));
        if (ok) return true;
        (ok,) = target.call(abi.encodeWithSignature("mint(uint256)", 10));
        if (ok) return true;
        (ok,) = target.call(abi.encodeWithSignature("faucet(uint256)", 10));
        if (ok) return true;
        return false;
    }

    function _exerciseTokenPath(address target) internal returns (bool attempted, bool succeeded) {
        attempted = true;
        (bool ok,) = target.call(abi.encodeWithSignature("transfer(address,uint256)", victim, 1));
        if (ok) return (true, true);
        _seedTokenPath(target);
        (ok,) = target.call(abi.encodeWithSignature("approve(address,uint256)", address(this), 1));
        (ok,) = target.call(abi.encodeWithSignature("transfer(address,uint256)", victim, 1));
        if (ok) return (true, true);
        (ok,) = target.call(abi.encodeWithSignature("transferFrom(address,address,uint256)", address(this), victim, 1));
        if (ok) return (true, true);
        return (true, false);
    }
'''


def render_liveness_helpers(manifest_entry: dict) -> str:
    if not is_liveness_candidate(manifest_entry):
        return ""
    return '''
error ApexLivenessObservation(
    uint256 progressBefore,
    uint256 progressAfter,
    uint256 actionAttempted,
    uint256 actionSucceeded,
    uint256 progressObserved,
    uint256 stuckObserved
);

error ApexLivenessConversionObservation(
    uint256 progressBefore,
    uint256 progressAfter,
    uint256 stuckObserved,
    uint256 conversionReady
);

struct LivenessSnapshot {
    bool readSucceeded;
    uint256 progress;
}

    function _snapshotLiveness(address target) internal view returns (LivenessSnapshot memory snapshot) {
        (bool ok, bytes memory data) = target.staticcall(abi.encodeWithSignature("pending()"));
        if (ok && data.length >= 32) {
            snapshot.readSucceeded = true;
            snapshot.progress = abi.decode(data, (uint256));
            return snapshot;
        }
        (ok, data) = target.staticcall(abi.encodeWithSignature("queueLength()"));
        if (ok && data.length >= 32) {
            snapshot.readSucceeded = true;
            snapshot.progress = abi.decode(data, (uint256));
            return snapshot;
        }
        (ok, data) = target.staticcall(abi.encodeWithSignature("totalPending()"));
        if (ok && data.length >= 32) {
            snapshot.readSucceeded = true;
            snapshot.progress = abi.decode(data, (uint256));
            return snapshot;
        }
        (ok, data) = target.staticcall(abi.encodeWithSignature("claimable(address)", address(this)));
        if (ok && data.length >= 32) {
            snapshot.readSucceeded = true;
            snapshot.progress = abi.decode(data, (uint256));
            return snapshot;
        }
    }

    function _exerciseLivenessPath(address target) internal returns (bool attempted, bool succeeded) {
        attempted = true;
        (bool ok,) = target.call(abi.encodeWithSignature("queue(uint256)", 1));
        if (ok) return (true, true);
        (ok,) = target.call(abi.encodeWithSignature("request(uint256)", 1));
        if (ok) return (true, true);
        (ok,) = target.call(abi.encodeWithSignature("process()"));
        if (ok) return (true, true);
        (ok,) = target.call(abi.encodeWithSignature("claim()"));
        if (ok) return (true, true);
        (ok,) = target.call(abi.encodeWithSignature("settle()"));
        if (ok) return (true, true);
        (ok,) = target.call(abi.encodeWithSignature("finalize()"));
        if (ok) return (true, true);
        (ok,) = target.call(abi.encodeWithSignature("unlock()"));
        if (ok) return (true, true);
        return (true, false);
    }
'''


def render_mev_helpers(manifest_entry: dict) -> str:
    if not is_mev_candidate(manifest_entry):
        return ""
    return '''
error ApexMevObservation(
    uint256 readSucceeded,
    uint256 signalBefore,
    uint256 signalMid,
    uint256 signalAfter,
    uint256 alternateAfter,
    uint256 firstAttempted,
    uint256 firstSucceeded,
    uint256 secondAttempted,
    uint256 secondSucceeded,
    uint256 orderingObserved
);

error ApexMevConversionObservation(
    uint256 signalBefore,
    uint256 signalAfter,
    uint256 alternateAfter,
    uint256 orderingObserved,
    uint256 conversionReady
);

struct MevSnapshot {
    bool readSucceeded;
    uint256 signal;
}

    function _readMevUint(address target, bytes4 selector) internal view returns (bool, uint256) {
        (bool ok, bytes memory data) = target.staticcall(abi.encodeWithSelector(selector));
        if (!ok || data.length < 32) {
            return (false, 0);
        }
        return (true, abi.decode(data, (uint256)));
    }

    function _snapshotMev(address target) internal view returns (MevSnapshot memory snapshot) {
        snapshot.readSucceeded = false;
        (snapshot.readSucceeded, snapshot.signal) = _readMevUint(target, bytes4(keccak256("quote()")));
        if (snapshot.readSucceeded) {
            return snapshot;
        }
        (snapshot.readSucceeded, snapshot.signal) = _readMevUint(target, bytes4(keccak256("getQuote()")));
        if (snapshot.readSucceeded) {
            return snapshot;
        }
        (snapshot.readSucceeded, snapshot.signal) = _readMevUint(target, bytes4(keccak256("price()")));
        if (snapshot.readSucceeded) {
            return snapshot;
        }
        (snapshot.readSucceeded, snapshot.signal) = _readMevUint(target, bytes4(keccak256("currentPrice()")));
        if (snapshot.readSucceeded) {
            return snapshot;
        }
        (snapshot.readSucceeded, snapshot.signal) = _readMevUint(target, bytes4(keccak256("state()")));
        if (snapshot.readSucceeded) {
            return snapshot;
        }
        (snapshot.readSucceeded, snapshot.signal) = _readMevUint(target, bytes4(keccak256("counter()")));
    }

    function _exerciseFirstMevPath(address target) internal returns (bool attempted, bool succeeded) {
        attempted = true;
        (bool ok,) = target.call(abi.encodeWithSignature("arm()"));
        if (ok) return (true, true);
        (ok,) = target.call(abi.encodeWithSignature("queue(uint256)", 1));
        if (ok) return (true, true);
        (ok,) = target.call(abi.encodeWithSignature("deposit(uint256)", 1));
        if (ok) return (true, true);
        (ok,) = target.call(abi.encodeWithSignature("swap(uint256)", 1));
        if (ok) return (true, true);
        (ok,) = target.call(abi.encodeWithSignature("updatePrice(uint256)", 101));
        if (ok) return (true, true);
        (ok,) = target.call(abi.encodeWithSignature("poke()"));
        if (ok) return (true, true);
        return (true, false);
    }

    function _exerciseSecondMevPath(address target) internal returns (bool attempted, bool succeeded) {
        attempted = true;
        (bool ok,) = target.call(abi.encodeWithSignature("trigger()"));
        if (ok) return (true, true);
        (ok,) = target.call(abi.encodeWithSignature("settle()"));
        if (ok) return (true, true);
        (ok,) = target.call(abi.encodeWithSignature("execute()"));
        if (ok) return (true, true);
        (ok,) = target.call(abi.encodeWithSignature("claim()"));
        if (ok) return (true, true);
        (ok,) = target.call(abi.encodeWithSignature("finalize()"));
        if (ok) return (true, true);
        return (true, false);
    }
'''


def render_cross_chain_helpers(manifest_entry: dict) -> str:
    if not is_cross_chain_candidate(manifest_entry):
        return ""
    return '''
error ApexCrossChainObservation(
    uint256 counterBefore,
    uint256 counterAfter,
    uint256 actionAttempted,
    uint256 actionSucceeded,
    uint256 deltaObserved,
    uint256 replayObserved
);

error ApexCrossChainConversionObservation(
    uint256 counterBefore,
    uint256 counterAfter,
    uint256 acceptanceObserved,
    uint256 conversionReady
);

struct CrossChainSnapshot {
    bool readSucceeded;
    uint256 counter;
}

    function _readCrossChainUint(address target, bytes4 selector) internal view returns (bool, uint256) {
        (bool ok, bytes memory data) = target.staticcall(abi.encodeWithSelector(selector));
        if (!ok || data.length < 32) {
            return (false, 0);
        }
        return (true, abi.decode(data, (uint256)));
    }

    function _snapshotCrossChain(address target) internal view returns (CrossChainSnapshot memory snapshot) {
        snapshot.readSucceeded = false;
        (snapshot.readSucceeded, snapshot.counter) = _readCrossChainUint(target, bytes4(keccak256("messageCount()")));
        if (snapshot.readSucceeded) {
            return snapshot;
        }
        (snapshot.readSucceeded, snapshot.counter) = _readCrossChainUint(target, bytes4(keccak256("processedCount()")));
        if (snapshot.readSucceeded) {
            return snapshot;
        }
        (snapshot.readSucceeded, snapshot.counter) = _readCrossChainUint(target, bytes4(keccak256("receivedCount()")));
        if (snapshot.readSucceeded) {
            return snapshot;
        }
        (snapshot.readSucceeded, snapshot.counter) = _readCrossChainUint(target, bytes4(keccak256("nonce()")));
    }

    function _exerciseCrossChainPath(address target) internal returns (bool attempted, bool succeeded) {
        attempted = true;
        (bool ok,) = target.call(abi.encodeWithSignature("receiveMessage(bytes)", bytes("apex")));
        if (ok) return (true, true);
        (ok,) = target.call(abi.encodeWithSignature("receiveMessage(bytes32,uint16,bytes)", bytes32(uint256(1)), uint16(1), bytes("apex")));
        if (ok) return (true, true);
        (ok,) = target.call(abi.encodeWithSignature("processMessage(bytes)", bytes("apex")));
        if (ok) return (true, true);
        (ok,) = target.call(abi.encodeWithSignature("handle(uint32,bytes32,bytes)", uint32(1), bytes32(uint256(1)), bytes("apex")));
        if (ok) return (true, true);
        (ok,) = target.call(abi.encodeWithSignature("lzReceive(uint16,bytes,uint64,bytes)", uint16(1), bytes("apex"), uint64(1), bytes("apex")));
        if (ok) return (true, true);
        (ok,) = target.call(abi.encodeWithSignature("handleMessage(bytes)", bytes("apex")));
        if (ok) return (true, true);
        return (true, false);
    }
'''


def render_sequence_functions(manifest_entry: dict) -> str:
    steps = manifest_entry.get("transaction_sequence", [])
    functions = []
    accounting_candidate = is_accounting_candidate(manifest_entry)
    oracle_candidate = is_oracle_candidate(manifest_entry)
    mev_candidate = is_mev_candidate(manifest_entry)
    token_candidate = is_token_candidate(manifest_entry)
    liveness_candidate = is_liveness_candidate(manifest_entry)
    cross_chain_candidate = is_cross_chain_candidate(manifest_entry)
    for index, step in enumerate(steps, start=1):
        fn_name = f"_step{index}"
        if (accounting_candidate or oracle_candidate or mev_candidate or token_candidate or liveness_candidate or cross_chain_candidate) and index == 1:
            functions.append(
                f'''    function {fn_name}() internal {{
        if (primaryTarget == address(0)) {{
            revert AssertionFailed("missing primary target for accounting harness");
        }}
        // {escape_solidity_string(step)}
    }}'''
            )
            continue
        if accounting_candidate or oracle_candidate or mev_candidate or token_candidate or liveness_candidate or cross_chain_candidate:
            functions.append(
                f'''    function {fn_name}() internal {{
        // {escape_solidity_string(step)}
    }}'''
            )
            continue
        functions.append(
            f'''    function {fn_name}() internal {{
        // {escape_solidity_string(step)}
        revert AssertionFailed("sequence placeholder: implement {fn_name}");
    }}'''
        )
    return "\n\n".join(functions)


def render_accounting_execution(manifest_entry: dict) -> str:
    conversion_mode = manifest_entry.get("real_execution_mode") == "accounting-conversion-observation"
    if conversion_mode:
        return '''        if (primaryTarget == address(0)) {
            revert AssertionFailed("accounting conversion harness requires a bound primary target");
        }

        AccountingSnapshot memory beforeState = _snapshotAccounting(primaryTarget);
        (bool actionAttempted, bool actionSucceeded) = _exerciseAccountingPath(primaryTarget);
        AccountingSnapshot memory afterState = _snapshotAccounting(primaryTarget);
        bool deltaObserved = _observedAccountingDelta(beforeState, afterState);
        bool conversionReady = deltaObserved && actionSucceeded;

        if (!actionAttempted) {
            revert AssertionFailed("accounting conversion harness could not attempt any target action");
        }

        revert ApexAccountingConversionObservation(
            beforeState.totalAssets,
            afterState.totalAssets,
            beforeState.totalSupply,
            afterState.totalSupply,
            beforeState.attackerBalance,
            afterState.attackerBalance,
            deltaObserved ? 1 : 0,
            conversionReady ? 1 : 0
        );'''
    return '''        if (primaryTarget == address(0)) {
            revert AssertionFailed("accounting harness requires a bound primary target");
        }

        AccountingSnapshot memory beforeState = _snapshotAccounting(primaryTarget);
        (bool actionAttempted, bool actionSucceeded) = _exerciseAccountingPath(primaryTarget);
        AccountingSnapshot memory afterState = _snapshotAccounting(primaryTarget);
        bool deltaObserved = _observedAccountingDelta(beforeState, afterState);

        if (!actionAttempted) {
            revert AssertionFailed("accounting harness could not attempt any target action");
        }

        revert ApexAccountingObservation(
            beforeState.totalAssets,
            afterState.totalAssets,
            beforeState.totalSupply,
            afterState.totalSupply,
            beforeState.attackerBalance,
            afterState.attackerBalance,
            actionAttempted ? 1 : 0,
            actionSucceeded ? 1 : 0,
            deltaObserved ? 1 : 0
        );'''


def render_oracle_execution(manifest_entry: dict) -> str:
    conversion_mode = manifest_entry.get("real_execution_mode") == "oracle-conversion-observation"
    if conversion_mode:
        return '''        if (primaryTarget == address(0)) {
            revert AssertionFailed("oracle conversion harness requires a bound primary target");
        }

        OracleSnapshot memory beforeState = _snapshotOracle(primaryTarget);
        if (!beforeState.readSucceeded) {
            revert AssertionFailed("oracle conversion harness could not read a price-like value");
        }

        (bool updateAttempted, bool updateSucceeded) = _exerciseOraclePath(primaryTarget, beforeState.price);
        OracleSnapshot memory afterState = _snapshotOracle(primaryTarget);
        bool deltaObserved = afterState.readSucceeded && beforeState.price != afterState.price;
        bool conversionReady = deltaObserved && updateSucceeded;

        if (!updateAttempted) {
            revert AssertionFailed("oracle conversion harness could not attempt an update path");
        }

        revert ApexOracleConversionObservation(
            beforeState.price,
            afterState.price,
            deltaObserved ? 1 : 0,
            conversionReady ? 1 : 0
        );'''
    return '''        if (primaryTarget == address(0)) {
            revert AssertionFailed("oracle harness requires a bound primary target");
        }

        OracleSnapshot memory beforeState = _snapshotOracle(primaryTarget);
        if (!beforeState.readSucceeded) {
            revert AssertionFailed("oracle harness could not read a price-like value");
        }

        (bool updateAttempted, bool updateSucceeded) = _exerciseOraclePath(primaryTarget, beforeState.price);
        OracleSnapshot memory afterState = _snapshotOracle(primaryTarget);
        bool deltaObserved = afterState.readSucceeded && beforeState.price != afterState.price;

        revert ApexOracleObservation(
            beforeState.price,
            afterState.price,
            beforeState.readSucceeded ? 1 : 0,
            updateAttempted ? 1 : 0,
            updateSucceeded ? 1 : 0,
            deltaObserved ? 1 : 0
        );'''


def render_token_execution(manifest_entry: dict) -> str:
    conversion_mode = manifest_entry.get("real_execution_mode") == "token-conversion-observation"
    if conversion_mode:
        return '''        if (primaryTarget == address(0)) {
            revert AssertionFailed("token conversion harness requires a bound primary target");
        }

        TokenSnapshot memory beforeState = _snapshotToken(primaryTarget);
        if (!beforeState.readSucceeded) {
            revert AssertionFailed("token conversion harness could not read balanceOf state");
        }

        (bool transferAttempted, bool transferSucceeded) = _exerciseTokenPath(primaryTarget);
        TokenSnapshot memory afterState = _snapshotToken(primaryTarget);
        bool senderDelta = beforeState.senderBalance != afterState.senderBalance;
        bool receiverDelta = beforeState.receiverBalance != afterState.receiverBalance;
        bool mismatchObserved = senderDelta != receiverDelta;
        bool conversionReady = mismatchObserved && transferSucceeded;

        if (!transferAttempted) {
            revert AssertionFailed("token conversion harness could not attempt a token path");
        }

        revert ApexTokenConversionObservation(
            beforeState.senderBalance,
            afterState.senderBalance,
            beforeState.receiverBalance,
            afterState.receiverBalance,
            mismatchObserved ? 1 : 0,
            conversionReady ? 1 : 0
        );'''
    return '''        if (primaryTarget == address(0)) {
            revert AssertionFailed("token harness requires a bound primary target");
        }

        TokenSnapshot memory beforeState = _snapshotToken(primaryTarget);
        if (!beforeState.readSucceeded) {
            revert AssertionFailed("token harness could not read balanceOf state");
        }

        (bool transferAttempted, bool transferSucceeded) = _exerciseTokenPath(primaryTarget);
        TokenSnapshot memory afterState = _snapshotToken(primaryTarget);
        bool deltaObserved = beforeState.senderBalance != afterState.senderBalance || beforeState.receiverBalance != afterState.receiverBalance;
        uint256 senderDelta = beforeState.senderBalance > afterState.senderBalance ? beforeState.senderBalance - afterState.senderBalance : afterState.senderBalance - beforeState.senderBalance;
        uint256 receiverDelta = afterState.receiverBalance > beforeState.receiverBalance ? afterState.receiverBalance - beforeState.receiverBalance : beforeState.receiverBalance - afterState.receiverBalance;
        bool mismatchObserved = senderDelta != receiverDelta;

        revert ApexTokenObservation(
            beforeState.senderBalance,
            afterState.senderBalance,
            beforeState.receiverBalance,
            afterState.receiverBalance,
            transferAttempted ? 1 : 0,
            transferSucceeded ? 1 : 0,
            deltaObserved ? 1 : 0,
            mismatchObserved ? 1 : 0
        );'''


def render_liveness_execution(manifest_entry: dict) -> str:
    conversion_mode = manifest_entry.get("real_execution_mode") == "liveness-conversion-observation"
    if conversion_mode:
        return '''        if (primaryTarget == address(0)) {
            revert AssertionFailed("liveness conversion harness requires a bound primary target");
        }

        LivenessSnapshot memory beforeState = _snapshotLiveness(primaryTarget);
        if (!beforeState.readSucceeded) {
            revert AssertionFailed("liveness conversion harness could not read a progress-like value");
        }

        (bool actionAttempted, bool actionSucceeded) = _exerciseLivenessPath(primaryTarget);
        LivenessSnapshot memory afterState = _snapshotLiveness(primaryTarget);
        bool progressObserved = afterState.readSucceeded && beforeState.progress != afterState.progress;
        bool stuckObserved = actionAttempted && !progressObserved;
        bool conversionReady = stuckObserved && actionSucceeded;

        if (!actionAttempted) {
            revert AssertionFailed("liveness conversion harness could not attempt a liveness path");
        }

        revert ApexLivenessConversionObservation(
            beforeState.progress,
            afterState.progress,
            stuckObserved ? 1 : 0,
            conversionReady ? 1 : 0
        );'''
    return '''        if (primaryTarget == address(0)) {
            revert AssertionFailed("liveness harness requires a bound primary target");
        }

        LivenessSnapshot memory beforeState = _snapshotLiveness(primaryTarget);
        if (!beforeState.readSucceeded) {
            revert AssertionFailed("liveness harness could not read a progress-like value");
        }

        (bool actionAttempted, bool actionSucceeded) = _exerciseLivenessPath(primaryTarget);
        LivenessSnapshot memory afterState = _snapshotLiveness(primaryTarget);
        bool progressObserved = afterState.readSucceeded && beforeState.progress != afterState.progress;
        bool stuckObserved = actionAttempted && !progressObserved;

        revert ApexLivenessObservation(
            beforeState.progress,
            afterState.progress,
            actionAttempted ? 1 : 0,
            actionSucceeded ? 1 : 0,
            progressObserved ? 1 : 0,
            stuckObserved ? 1 : 0
        );'''


def render_mev_execution(manifest_entry: dict) -> str:
    conversion_mode = manifest_entry.get("real_execution_mode") == "mev-conversion-observation"
    resolved = manifest_entry.get("resolved_target_contracts", [])
    deployable = next((c for c in resolved if c.get("resolved") and c.get("deployable")), None)
    if deployable:
        contract_name = deployable["name"]
        if conversion_mode:
            return f'''        if (primaryTarget == address(0)) {{
            revert AssertionFailed("mev conversion harness requires a bound primary target");
        }}

        MevSnapshot memory beforeState = _snapshotMev(primaryTarget);
        if (!beforeState.readSucceeded) {{
            revert AssertionFailed("mev conversion harness could not read an ordering-sensitive signal");
        }}

        (bool firstAttempted, bool firstSucceeded) = _exerciseFirstMevPath(primaryTarget);
        MevSnapshot memory midState = _snapshotMev(primaryTarget);
        (bool secondAttempted, bool secondSucceeded) = _exerciseSecondMevPath(primaryTarget);
        MevSnapshot memory afterState = _snapshotMev(primaryTarget);

        {contract_name} shadowTarget = new {contract_name}();
        _exerciseSecondMevPath(address(shadowTarget));
        _exerciseFirstMevPath(address(shadowTarget));
        MevSnapshot memory alternateState = _snapshotMev(address(shadowTarget));
        bool orderingObserved = afterState.readSucceeded && alternateState.readSucceeded && afterState.signal != alternateState.signal;
        bool conversionReady = orderingObserved && (afterState.signal != beforeState.signal || alternateState.signal != beforeState.signal);

        if (!firstAttempted && !secondAttempted) {{
            revert AssertionFailed("mev conversion harness could not attempt any ordering path");
        }}

        revert ApexMevConversionObservation(
            beforeState.signal,
            afterState.signal,
            alternateState.signal,
            orderingObserved ? 1 : 0,
            conversionReady ? 1 : 0
        );'''
        return f'''        if (primaryTarget == address(0)) {{
            revert AssertionFailed("mev harness requires a bound primary target");
        }}

        MevSnapshot memory beforeState = _snapshotMev(primaryTarget);
        if (!beforeState.readSucceeded) {{
            revert AssertionFailed("mev harness could not read an ordering-sensitive signal");
        }}

        (bool firstAttempted, bool firstSucceeded) = _exerciseFirstMevPath(primaryTarget);
        MevSnapshot memory midState = _snapshotMev(primaryTarget);
        (bool secondAttempted, bool secondSucceeded) = _exerciseSecondMevPath(primaryTarget);
        MevSnapshot memory afterState = _snapshotMev(primaryTarget);

        {contract_name} shadowTarget = new {contract_name}();
        _exerciseSecondMevPath(address(shadowTarget));
        _exerciseFirstMevPath(address(shadowTarget));
        MevSnapshot memory alternateState = _snapshotMev(address(shadowTarget));
        bool orderingObserved = afterState.readSucceeded && alternateState.readSucceeded && afterState.signal != alternateState.signal;

        revert ApexMevObservation(
            beforeState.readSucceeded ? 1 : 0,
            beforeState.signal,
            midState.signal,
            afterState.signal,
            alternateState.signal,
            firstAttempted ? 1 : 0,
            firstSucceeded ? 1 : 0,
            secondAttempted ? 1 : 0,
            secondSucceeded ? 1 : 0,
            orderingObserved ? 1 : 0
        );'''
    if conversion_mode:
        return '''        if (primaryTarget == address(0)) {
            revert AssertionFailed("mev conversion harness requires a bound primary target");
        }

        MevSnapshot memory beforeState = _snapshotMev(primaryTarget);
        if (!beforeState.readSucceeded) {
            revert AssertionFailed("mev conversion harness could not read an ordering-sensitive signal");
        }

        (bool firstAttempted, bool firstSucceeded) = _exerciseFirstMevPath(primaryTarget);
        MevSnapshot memory midState = _snapshotMev(primaryTarget);
        (bool secondAttempted, bool secondSucceeded) = _exerciseSecondMevPath(primaryTarget);
        MevSnapshot memory afterState = _snapshotMev(primaryTarget);
        bool orderingObserved = firstSucceeded && secondSucceeded && beforeState.signal != midState.signal && midState.signal != afterState.signal;
        bool conversionReady = orderingObserved && afterState.signal != beforeState.signal;

        if (!firstAttempted && !secondAttempted) {
            revert AssertionFailed("mev conversion harness could not attempt any ordering path");
        }

        revert ApexMevConversionObservation(
            beforeState.signal,
            afterState.signal,
            afterState.signal,
            orderingObserved ? 1 : 0,
            conversionReady ? 1 : 0
        );'''
    return '''        if (primaryTarget == address(0)) {
            revert AssertionFailed("mev harness requires a bound primary target");
        }

        MevSnapshot memory beforeState = _snapshotMev(primaryTarget);
        if (!beforeState.readSucceeded) {
            revert AssertionFailed("mev harness could not read an ordering-sensitive signal");
        }

        (bool firstAttempted, bool firstSucceeded) = _exerciseFirstMevPath(primaryTarget);
        MevSnapshot memory midState = _snapshotMev(primaryTarget);
        (bool secondAttempted, bool secondSucceeded) = _exerciseSecondMevPath(primaryTarget);
        MevSnapshot memory afterState = _snapshotMev(primaryTarget);
        bool orderingObserved = firstSucceeded && secondSucceeded && beforeState.signal != midState.signal && midState.signal != afterState.signal;

        revert ApexMevObservation(
            beforeState.readSucceeded ? 1 : 0,
            beforeState.signal,
            midState.signal,
            afterState.signal,
            afterState.signal,
            firstAttempted ? 1 : 0,
            firstSucceeded ? 1 : 0,
            secondAttempted ? 1 : 0,
            secondSucceeded ? 1 : 0,
            orderingObserved ? 1 : 0
        );'''


def render_cross_chain_execution(manifest_entry: dict) -> str:
    conversion_mode = manifest_entry.get("real_execution_mode") == "cross-chain-conversion-observation"
    if conversion_mode:
        return '''        if (primaryTarget == address(0)) {
            revert AssertionFailed("cross-chain conversion harness requires a bound primary target");
        }

        CrossChainSnapshot memory beforeState = _snapshotCrossChain(primaryTarget);
        if (!beforeState.readSucceeded) {
            revert AssertionFailed("cross-chain conversion harness could not read a message progress value");
        }

        (bool actionAttempted, bool actionSucceeded) = _exerciseCrossChainPath(primaryTarget);
        CrossChainSnapshot memory afterState = _snapshotCrossChain(primaryTarget);
        bool acceptanceObserved = afterState.readSucceeded && beforeState.counter != afterState.counter;
        bool conversionReady = acceptanceObserved && actionSucceeded;

        if (!actionAttempted) {
            revert AssertionFailed("cross-chain conversion harness could not attempt any message path");
        }

        revert ApexCrossChainConversionObservation(
            beforeState.counter,
            afterState.counter,
            acceptanceObserved ? 1 : 0,
            conversionReady ? 1 : 0
        );'''
    return '''        if (primaryTarget == address(0)) {
            revert AssertionFailed("cross-chain harness requires a bound primary target");
        }

        CrossChainSnapshot memory beforeState = _snapshotCrossChain(primaryTarget);
        if (!beforeState.readSucceeded) {
            revert AssertionFailed("cross-chain harness could not read a message progress value");
        }

        (bool actionAttempted, bool actionSucceeded) = _exerciseCrossChainPath(primaryTarget);
        CrossChainSnapshot memory afterState = _snapshotCrossChain(primaryTarget);
        bool deltaObserved = afterState.readSucceeded && beforeState.counter != afterState.counter;
        bool replayObserved = actionAttempted && actionSucceeded && deltaObserved;

        revert ApexCrossChainObservation(
            beforeState.counter,
            afterState.counter,
            actionAttempted ? 1 : 0,
            actionSucceeded ? 1 : 0,
            deltaObserved ? 1 : 0,
            replayObserved ? 1 : 0
        );'''


def render_test_contract(item: dict, manifest_entry: dict) -> str:
    candidate = item["candidate"]
    ranking = item["ranking"]
    contract_name = pascal_case(candidate["id"]) + pascal_case(manifest_entry.get("candidate_variant", "primary")) + "Test"
    fronts = ", ".join(ranking.get("fronts", [])) or "unclassified"
    targets = ", ".join(candidate.get("target_contracts", [])) or "unknown"
    invariants = ", ".join(candidate.get("affected_invariants", [])) or "unknown"
    candidate_id = escape_solidity_string(candidate["id"])
    target_end_state = escape_solidity_string(candidate.get("target_end_state", ""))
    title = escape_solidity_string(candidate["title"])
    hypothesis = escape_solidity_string(candidate.get("exploit_hypothesis", ""))
    objective = escape_solidity_string(candidate.get("attacker_objective", ""))
    imports = render_imports(manifest_entry.get("resolved_target_contracts", []))
    import_block = f"{imports}\n\n" if imports else ""
    accounting_candidate = is_accounting_candidate(manifest_entry)
    oracle_candidate = is_oracle_candidate(manifest_entry)
    mev_candidate = is_mev_candidate(manifest_entry)
    token_candidate = is_token_candidate(manifest_entry)
    liveness_candidate = is_liveness_candidate(manifest_entry)
    cross_chain_candidate = is_cross_chain_candidate(manifest_entry)
    sequence_invocations = "\n".join(
        f"        _step{index}();" for index, _ in enumerate(manifest_entry.get("transaction_sequence", []), start=1)
    ) or "        revert AssertionFailed(\"sequence placeholder: no transaction sequence generated\");"
    assertion_lines = "\n".join(
        f"        // ASSERT: {assertion}" for assertion in manifest_entry.get("success_assertions", [])
    ) or "        // ASSERT: replace with a measurable failure condition"
    contradiction_lines = render_comment_block(manifest_entry.get("supporting_contradictions", []))
    primitive_lines = render_comment_block(manifest_entry.get("supporting_primitives", []))
    falsification_lines = render_comment_block(manifest_entry.get("falsification_conditions", []))
    family_view = manifest_entry.get("family_view", {})
    family_lines = render_comment_block([
        f"root candidate: {family_view.get('root_candidate')}",
        f"top sibling branch: {family_view.get('top_candidate')}",
        f"family posture: {family_view.get('progress_posture')}",
        f"sibling count: {family_view.get('sibling_count', 0)}",
        *[f"sibling failed node: {node}" for node in family_view.get('sibling_failed_nodes', [])[:3]],
    ])
    if oracle_candidate:
        execution_block = render_oracle_execution(manifest_entry)
    elif mev_candidate:
        execution_block = render_mev_execution(manifest_entry)
    elif cross_chain_candidate:
        execution_block = render_cross_chain_execution(manifest_entry)
    elif token_candidate:
        execution_block = render_token_execution(manifest_entry)
    elif liveness_candidate:
        execution_block = render_liveness_execution(manifest_entry)
    elif accounting_candidate:
        execution_block = render_accounting_execution(manifest_entry)
    else:
        execution_block = sequence_invocations + "\n\n        // Success assertions to replace placeholder logic:\n" + assertion_lines + "\n\n        // Falsification conditions to keep in mind while hardening:\n" + falsification_lines + "\n        revert AssertionFailed(\"assertion placeholder: implement protocol end-state checks\");"
    accounting_helpers = render_accounting_helpers(manifest_entry)
    oracle_helpers = render_oracle_helpers(manifest_entry)
    mev_helpers = render_mev_helpers(manifest_entry)
    token_helpers = render_token_helpers(manifest_entry)
    liveness_helpers = render_liveness_helpers(manifest_entry)
    cross_chain_helpers = render_cross_chain_helpers(manifest_entry)
    return f'''// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.20;

{import_block}error AssertionFailed(string reason);

contract {contract_name} {{
    string internal constant CANDIDATE_ID = "{candidate_id}";
    string internal constant TARGET_END_STATE = "{target_end_state}";

{accounting_helpers}{oracle_helpers}{mev_helpers}{token_helpers}{liveness_helpers}{cross_chain_helpers}
{render_declarations(manifest_entry.get("resolved_target_contracts", []))}

    function setUp() public {{
        // Target candidate: {candidate_id}
        // Title: {title}
        // Ranked fronts: {fronts}
        // Target contracts: {targets}
        // Affected invariants: {invariants}
        // Expected end-state: {target_end_state}
        // Exploit hypothesis: {hypothesis}
        // Attacker objective: {objective}
{render_setup_body(manifest_entry)}
    }}

    function test_ExploitPath() public {{
        // Supporting contradictions:
{contradiction_lines}

        // Supporting primitives:
{primitive_lines}

        // Attack pressure plan:
{render_comment_block(manifest_entry.get("attack_steps", []))}

        // Branch family context:
{family_lines}

        // Transaction sequence:
{render_comment_block(manifest_entry.get("transaction_sequence", []))}

{execution_block}
    }}

{render_sequence_functions(manifest_entry)}
}}
'''

def write_foundry_project(output_dir: Path, workspace: Path) -> None:
    foundry_toml = output_dir / "foundry.toml"
    foundry_toml.write_text(
        """[profile.default]
src = \"src\"
test = \"test\"
out = \"out\"
libs = [\"../../../lib\", \"../../../node_modules\", \"lib\", \"node_modules\"]
solc_version = \"0.8.20\"
optimizer = true
optimizer_runs = 200
fs_permissions = [{ access = \"read\", path = \"../../..\" }]
"""
    )
    (output_dir / ".gitignore").write_text("out/\ncache/\n")
    (output_dir / "src").mkdir(parents=True, exist_ok=True)
    (output_dir / "src" / "Placeholder.sol").write_text(
        """// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.20;

contract PlaceholderTarget {
    uint256 internal sentinel;

    function touch() external {
        sentinel += 1;
    }
}
"""
    )
    workspace_link = output_dir / "workspace"
    if workspace_link.exists() or workspace_link.is_symlink():
        workspace_link.unlink()
    workspace_link.symlink_to(workspace, target_is_directory=True)
    (output_dir / "README.md").write_text(
        "\n".join(
            [
                "# Foundry Proof Scaffolds",
                "",
                f"Target workspace: `{workspace}`",
                "",
                "These tests are generated proof harnesses. They resolve real target contract files when possible and derive setup, sequence, and assertion planning from contradiction-native board state, falling back to function matching only for target binding.",
            ]
        )
        + "\n"
    )


def write_proof_context(output_dir: Path, workspace: Path, manifest_entries: list[dict]) -> None:
    write_json(
        output_dir / "proof-context.json",
        {
            "workspace": str(workspace),
            "proof_count": len(manifest_entries),
            "proofs": manifest_entries,
        },
    )


def main() -> None:
    args = parse_args()
    board_path = Path(args.board).resolve()
    rankings_path = Path(args.rankings).resolve()
    output_dir = Path(args.output_dir).resolve() if args.output_dir else board_path.parent / "proof_scaffolds" / "foundry"
    workspace = board_path.parent.parent.resolve()

    board = load_json(board_path)
    rankings = load_json(rankings_path)
    selected = select_candidates(board, rankings, args.top, set(args.exclude_candidate), set(args.exclude_attempt))
    family_context = branch_family_context(board, rankings)
    discovered = discover_contracts(workspace)

    tests_dir = output_dir / "test"
    tests_dir.mkdir(parents=True, exist_ok=True)
    write_foundry_project(output_dir, workspace)

    manifest_entries = []
    for item in selected:
        resolved_contracts = resolve_target_contracts(item["candidate"], workspace, output_dir, discovered)
        variant_suffix = pascal_case(candidate_variant(item["candidate"]))
        contract_name = pascal_case(item["candidate"]["id"]) + variant_suffix + "Test"
        test_file = tests_dir / f"{contract_name}.t.sol"
        family_view = candidate_family_view(item["candidate"], family_context)
        manifest_entry = build_manifest_entry(item, test_file.relative_to(output_dir), workspace, output_dir, resolved_contracts, family_view)
        test_file.write_text(render_test_contract(item, manifest_entry))
        manifest_entries.append(manifest_entry)

    manifest = {
        "scaffold_count": len(manifest_entries),
        "generated_from": {
            "board": str(board_path),
            "rankings": str(rankings_path),
        },
        "project_root": str(output_dir),
        "workspace": str(workspace),
        "proofs": manifest_entries,
    }
    write_json(output_dir / "proof-manifest.json", manifest)
    write_proof_context(output_dir, workspace, manifest_entries)
    print(output_dir)


if __name__ == "__main__":
    main()
