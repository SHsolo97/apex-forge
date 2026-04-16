#!/usr/bin/env python3
"""Render a target-specific skill via the skill-creator initializer."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from models import write_json


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("summary", help="Path to forge-run.json emitted by run_forge.py.")
    parser.add_argument("skill_name", help="Name of the compiled target-specific skill to create.")
    parser.add_argument(
        "--skill-path",
        help="Directory where the skill should be created. Defaults to ${CODEX_HOME:-$HOME/.codex}/skills.",
    )
    return parser.parse_args()


def default_skill_path() -> Path:
    codex_home = os.environ.get("CODEX_HOME")
    if codex_home:
        return Path(codex_home) / "skills"
    return Path.home() / ".codex" / "skills"


def load_json(path: Path | None) -> dict:
    if path is None or not path.exists():
        return {}
    return json.loads(path.read_text())


def call_init_skill(skill_name: str, skill_path: Path) -> Path:
    init_script = Path('/home/suhail/.codex/skills/.system/skill-creator/scripts/init_skill.py')
    command = [
        sys.executable,
        str(init_script),
        skill_name,
        '--path',
        str(skill_path),
        '--resources',
        'scripts,references',
        '--interface',
        'display_name=' + skill_name.replace('-', ' ').title(),
        '--interface',
        'short_description=Target-specific Web3 audit runtime',
        '--interface',
        'default_prompt=Use this skill on its bound target workspace and consume the prepared .apex artifacts before deepening proofs.',
    ]
    subprocess.run(command, check=True, capture_output=True, text=True)
    return skill_path / skill_name




def derive_subagent_profiles(strategic_state: dict) -> list[dict]:
    dominant_fronts = [item.get("name") for item in strategic_state.get("dominant_fronts", [])]
    profiles = [
        {
            "id": "terrain-structural-explorer",
            "role": "Terrain Structural Explorer",
            "model": "gpt-5.4-mini",
            "model_reasoning_effort": "medium",
            "when_to_use": "Use when the user explicitly asks for subagents and you need fast structural extraction, contract mapping, privilege review, or integration surface indexing.",
            "routing_rule": "Prefer this agent for read-heavy terrain and topology work before contradiction synthesis.",
            "prompt": "Map target structure, privilege surfaces, integration edges, and runtime-relevant topology. Return only a distilled summary with concrete file references and no raw logs.",
        },
        {
            "id": "contradiction-pressure-hunter",
            "role": "Contradiction Pressure Hunter",
            "model": "gpt-5.4",
            "model_reasoning_effort": "high",
            "when_to_use": "Use when the user explicitly asks for subagents and the main agent needs bounded help finding or sharpening contradiction chains.",
            "routing_rule": "Prefer this agent for ambiguity-heavy exploit reasoning, broken-claim synthesis, and branch-deepening suggestions.",
            "prompt": "Take the current board state and identify the strongest contradiction chains, broken claims, and exploit hypotheses worth deepening next. Return only prioritized contradictions with concise rationale.",
        },
        {
            "id": "proof-repair-worker",
            "role": "Proof Repair Worker",
            "model": "gpt-5.4",
            "model_reasoning_effort": "high",
            "when_to_use": "Use when the user explicitly asks for subagents and a bounded proof harness, failing PoC, or target-specific setup path needs repair.",
            "routing_rule": "Prefer this agent for write-heavy proof repair, harness restructuring, and execution-path fixes tied to one branch.",
            "prompt": "Repair one bounded proof branch. Use the current proof manifest, failed node, and branch-family context to improve setup, transaction sequence, and assertions without changing unrelated files.",
        },
        {
            "id": "economic-feasibility-scanner",
            "role": "Economic Feasibility Scanner",
            "model": "gpt-5.4-mini",
            "model_reasoning_effort": "medium",
            "when_to_use": "Use when the user explicitly asks for subagents and a candidate needs quick economic, liquidity, oracle, or timing realism checks.",
            "routing_rule": "Prefer this agent for capital, liquidity, oracle, timing, and manipulation-cost sanity checks that can refine ranking or proof assumptions.",
            "prompt": "Evaluate candidate feasibility under realistic capital, liquidity, timing, and oracle assumptions. Return only concise feasibility notes and blockers.",
        },
    ]
    if any(front in {"oracle and pricing", "mev and ordering", "hostile token semantics", "cross-chain messaging"} for front in dominant_fronts):
        profiles.append(
            {
                "id": "domain-specialist-worker",
                "role": "Domain Specialist Worker",
                "model": "gpt-5.4",
                "model_reasoning_effort": "high",
                "when_to_use": "Use when the user explicitly asks for subagents and the dominant front needs domain-specific reasoning beyond generic Web3 pressure.",
                "routing_rule": "Spawn exactly one specialist aligned to the dominant front: oracle, MEV, hostile-token, or cross-chain. Do not use this for generic board work.",
                "prompt": "Deepen the dominant domain-specific front with target-bound reasoning, concrete attack conditions, and proof-shaping advice. Return only domain-specific deltas that the main agent can integrate.",
            }
        )
    return profiles


def proof_lane_map(proof_lanes: dict) -> dict[str, dict]:
    return {item.get("front"): item for item in proof_lanes.get("lanes", []) if item.get("front")}


def evidence_kind_map(evidence_summary: dict) -> dict[str, dict]:
    return {item.get("kind"): item for item in evidence_summary.get("evidence", []) if item.get("kind")}


def operator_bias_map(operator_bias: dict) -> dict[str, dict]:
    return {item.get("front"): item for item in operator_bias.get("front_bias", []) if item.get("front")}


def proof_contradiction_class(contradiction_id: str) -> str | None:
    if not contradiction_id.startswith("contr-proof-"):
        return None
    for marker, label in (
        ("ordering-delta", "ordering-delta"),
        ("cross-chain-acceptance", "cross-chain-acceptance"),
        ("token-mismatch", "token-mismatch"),
        ("token-delta", "token-delta"),
        ("oracle-delta", "oracle-delta"),
        ("accounting-delta", "accounting-delta"),
        ("liveness-stuck", "liveness-stuck"),
        ("liveness-progress", "liveness-progress"),
        ("authority", "authority-boundary"),
        ("setup", "setup-gap"),
        ("sequencing", "sequencing-gap"),
        ("economics", "economic-gap"),
        ("execution", "execution-gap"),
        ("general", "general-proof-gap"),
    ):
        if marker in contradiction_id:
            return label
    return contradiction_id.removeprefix("contr-proof-")


def compact_values(values: list[str], *, limit: int = 4) -> list[str]:
    return sorted(set(item for item in values if item))[:limit]


def goal_signals(*texts: str | None) -> list[str]:
    combined = " ".join(text.lower() for text in texts if text)
    signals: list[str] = []
    for needle, label in (
        ("extraction", "extraction"),
        ("user-loss", "user-loss"),
        ("liquidation", "liquidation"),
        ("pricing", "pricing"),
        ("accounting", "accounting-impact"),
        ("solvency", "solvency-impact"),
        ("control impact", "control-impact"),
        ("control", "control-impact"),
        ("asset movement", "asset-movement"),
        ("griefing", "griefing-impact"),
        ("denial", "denial-impact"),
        ("stuck-state", "stuck-state"),
        ("replay", "replay-acceptance"),
    ):
        if needle in combined:
            signals.append(label)
    return compact_values(signals, limit=6)


def branch_conversion_contract(packet: dict) -> dict:
    observed_state = packet.get("state_reached") or "unknown-observed-state"
    desired_end_state = packet.get("sibling_goal") or packet.get("sibling_objective") or "unknown-end-state"
    contradiction_classes = packet.get("contradiction_classes", []) or []
    goal_classes = packet.get("goal_classes", []) or []
    blockers = packet.get("blocking_gaps", []) or []
    success_condition = (
        f"Convert observed state `{observed_state}` into the branch end-state `{desired_end_state}` with a concrete proof assertion."
    )
    if packet.get("failure_stage") in {"setup", "environment"}:
        success_condition = (
            f"Clear blockers and reach the first real exploit step beyond `{observed_state}` while preserving the target end-state `{desired_end_state}`."
        )
    elif packet.get("failure_stage") in {"trigger", "sequence", "transition"}:
        success_condition = (
            f"Advance from `{observed_state}` into a deeper exploit node that materially converts the contradiction toward `{desired_end_state}`."
        )
    blocker_contract = blockers[:3] or ["no explicit blocker recorded"]
    return {
        "observed_state": observed_state,
        "desired_end_state": desired_end_state,
        "contradiction_classes": contradiction_classes,
        "goal_classes": goal_classes,
        "blocking_gaps": blocker_contract,
        "success_condition": success_condition,
    }


def lane_conversion_program(lane: dict) -> dict:
    observed_state = (lane.get("state_reached") or ["unknown-observed-state"])[0]
    desired_end_state = (lane.get("goal_end_states") or ["unknown-end-state"])[0]
    contradiction_classes = lane.get("contradiction_classes", []) or []
    goal_classes = goal_signals(desired_end_state, " ".join(lane.get("sibling_focuses", [])))
    return {
        "front": lane.get("front"),
        "observed_state": observed_state,
        "desired_end_state": desired_end_state,
        "contradiction_classes": contradiction_classes,
        "goal_classes": goal_classes,
        "success_condition": f"Convert `{observed_state}` into `{desired_end_state}` for the {lane.get('front', 'active')} lane.",
    }


def render_subagent_profiles_reference(profiles: list[dict]) -> str:
    return json.dumps({"subagents": profiles}, indent=2, sort_keys=True) + "\n"


def render_agents_yaml(summary: dict, profiles: list[dict]) -> str:
    display = summary.get("workspace", "Target").split("/")[-1].replace("-", " ").title()
    lines = [
        "interface:",
        f'  display_name: "{display} Bound Auditor"',
        '  short_description: "Target-specific Web3 audit runtime with doctrine-bound subagent profiles"',
        '  default_prompt: "Use this skill on its bound workspace, load the .apex artifacts first, and only use subagents when the user explicitly asks for delegation or parallel work."',
        "",
        "subagents:",
    ]
    for profile in profiles:
        lines.extend([
            f'  - id: {profile["id"]}',
            f'    role: "{profile["role"]}"',
            f'    model: "{profile["model"]}"',
            f'    model_reasoning_effort: "{profile["model_reasoning_effort"]}"',
            f'    when_to_use: "{profile["when_to_use"].replace(chr(34), chr(39))}"',
            f'    routing_rule: "{profile["routing_rule"].replace(chr(34), chr(39))}"',
        ])
    return "\n".join(lines) + "\n"


def render_subagent_prompt(profile: dict, strategic_state: dict, proof_lanes: dict, evidence_summary: dict, operator_bias: dict) -> str:
    dominant = ", ".join(front.get("name") for front in strategic_state.get("dominant_fronts", [])[:3]) or "none recorded"
    next_moves = "\n".join(
        f"- {item.get('candidate_id')}: {item.get('why_now')}" for item in strategic_state.get("next_moves", [])[:4]
    ) or "- none recorded"
    lane_lines = "\n".join(
        f"- {lane.get('front')}: maturity {', '.join(lane.get('proof_maturity_levels', []) or ['none'])}; states {', '.join(lane.get('state_reached', []) or ['none'])}; evidence {', '.join(lane.get('evidence_kinds', []) or ['none'])}; contradiction classes {', '.join(lane.get('contradiction_classes', []) or ['none'])}; sibling focuses {', '.join(lane.get('sibling_focuses', []) or ['none'])}; goal end-states {', '.join(lane.get('goal_end_states', []) or ['none'])}"
        for lane in proof_lanes.get("lanes", [])[:4]
    ) or "- none recorded"
    evidence_lines = "\n".join(
        f"- {item.get('kind')}: confidence {', '.join(item.get('confidence_levels', []) or ['none'])}; states {', '.join(item.get('states_reached', []) or ['none'])}; sibling focuses {', '.join(item.get('sibling_focuses', []) or ['none'])}; goal end-states {', '.join(item.get('goal_end_states', []) or ['none'])}"
        for item in evidence_summary.get("evidence", [])[:4]
    ) or "- none recorded"
    bias_lines = "\n".join(
        f"- {item.get('front')}: {item.get('posture')} because {', '.join(item.get('rationale', []) or ['no rationale'])}"
        for item in operator_bias.get("front_bias", [])[:4]
    ) or "- none recorded"
    lines = [
        f'# {profile["role"]}',
        "",
        f'Model: `{profile["model"]}`',
        f'Reasoning: `{profile["model_reasoning_effort"]}`',
        "",
        "## Use Rule",
        profile["when_to_use"],
        "",
        "## Routing Rule",
        profile["routing_rule"],
        "",
        "## Target Context",
        f'- dominant fronts: {dominant}',
        f'- stop reason: {strategic_state.get("stop_reason")}',
        "",
        "## Proof Lanes",
        lane_lines,
        "",
        "## Evidence Summary",
        evidence_lines,
        "",
        "## Operator Bias",
        bias_lines,
        "",
        "## Current Next Moves",
        next_moves,
        "",
        "## Prompt Contract",
        profile["prompt"],
        "",
        "Return only a compressed, integration-ready summary. Do not dump raw logs or long tool output into the main thread.",
    ]
    return "\n".join(lines) + "\n"



def profile_map(profiles: list[dict]) -> dict[str, dict]:
    return {profile["id"]: profile for profile in profiles}


def family_posture_map(strategic_state: dict) -> dict[str, dict]:
    families = strategic_state.get("branch_families", {}).get("families", [])
    return {item.get("root_candidate"): item for item in families}


def candidate_map(board: dict) -> dict[str, dict]:
    return {item.get("id"): item for item in board.get("chain_candidates", [])}


def proof_manifest_candidate_map(proof_manifest: dict) -> dict[str, dict]:
    mapping: dict[str, dict] = {}
    entries = proof_manifest.get("proof_targets") or proof_manifest.get("proofs") or []
    for item in entries:
        candidate_id = item.get("candidate_id")
        if candidate_id:
            mapping[candidate_id] = item
    return mapping


def designated_subagent(packet: dict, profiles: list[dict]) -> dict:
    profile_index = profile_map(profiles)
    available_ids = set(profile_index)
    failure_mode = packet.get("failure_mode")
    failure_stage = packet.get("failure_stage")
    fronts = set(packet.get("fronts", []))
    lane_posture = packet.get("lane_posture")
    lane_maturity = packet.get("lane_maturity_levels", []) or []
    evidence_kind = packet.get("evidence_kind")
    evidence_confidence = packet.get("evidence_confidence")
    state_reached = packet.get("state_reached")
    goal_classes = set(packet.get("goal_classes", []))

    if lane_posture == "clear-blockers-first" and failure_mode in {"setup", "authority"}:
        return profile_index.get("terrain-structural-explorer", profile_index.get("proof-repair-worker", next(iter(profile_index.values()))))
    if (
        any(front in {"oracle and pricing", "mev and ordering", "hostile token semantics", "cross-chain messaging"} for front in fronts)
        and any(level in {"assertion-grounded", "verified", "exploit-signal-observed"} for level in lane_maturity)
        and "domain-specialist-worker" in available_ids
        and goal_classes.intersection({"extraction", "user-loss", "liquidation", "control-impact", "replay-acceptance"})
    ):
        return profile_index["domain-specialist-worker"]
    if evidence_kind in {"oracle-observation", "mev-observation"} or failure_mode in {"economics"} or goal_classes.intersection({"extraction", "liquidation", "pricing", "solvency-impact"}):
        return profile_index.get("economic-feasibility-scanner", profile_index.get("proof-repair-worker", next(iter(profile_index.values()))))
    if evidence_confidence == "high" and state_reached and state_reached.endswith("observed") and goal_classes.intersection({"user-loss", "control-impact", "asset-movement", "griefing-impact", "denial-impact"}):
        return profile_index.get("proof-repair-worker", next(iter(profile_index.values())))
    if evidence_confidence == "high" and state_reached and state_reached.endswith("observed"):
        return profile_index.get("contradiction-pressure-hunter", next(iter(profile_index.values())))
    if failure_stage in {"setup", "environment"} or failure_mode in {"setup", "authority"}:
        return profile_index.get("terrain-structural-explorer", profile_index.get("proof-repair-worker", next(iter(profile_index.values()))))
    if packet.get("progress_classification") in {"lateral", "regressed"} or failure_stage in {"trigger", "transition", "assertion"}:
        return profile_index.get("proof-repair-worker", next(iter(profile_index.values())))
    return profile_index.get("contradiction-pressure-hunter", next(iter(profile_index.values())))


def candidate_file_refs(summary: dict, manifest_entry: dict, verification_item: dict | None) -> dict[str, list[str]]:
    artifacts = summary.get("artifacts", {})
    read_paths = [
        artifacts.get("terrain"),
        artifacts.get("board"),
        artifacts.get("fronts"),
        artifacts.get("rankings"),
        artifacts.get("proof_manifest"),
        artifacts.get("verification_report"),
    ]
    edit_paths = []
    project_root = manifest_entry.get("project_root")
    test_file = manifest_entry.get("test_file")
    if test_file and project_root and not Path(test_file).is_absolute():
        test_file = str(Path(project_root) / test_file)
    if not test_file:
        test_file = ((manifest_entry.get("project_files") or {}).get("test_file"))
        if test_file and project_root and not Path(test_file).is_absolute():
            test_file = str(Path(project_root) / test_file)
    if test_file:
        edit_paths.append(test_file)
        read_paths.append(test_file)
    artifact_path = (verification_item or {}).get("artifact_path")
    if artifact_path:
        read_paths.append(artifact_path)
    deduped_read = [item for item in dict.fromkeys(path for path in read_paths if path)]
    deduped_edit = [item for item in dict.fromkeys(path for path in edit_paths if path)]
    return {"files_to_read": deduped_read, "files_to_edit": deduped_edit}


def finish_line(packet: dict) -> str:
    sibling_goal = packet.get("sibling_goal")
    sibling_objective = packet.get("sibling_objective")
    contradiction_classes = ", ".join(packet.get("contradiction_classes", [])[:2])
    goal_classes = packet.get("goal_classes", []) or []
    goal_phrase = sibling_goal or sibling_objective
    if packet.get("failure_stage") == "setup":
        if goal_phrase:
            return f"Produce a runnable proof branch that clears setup blockers and reaches the first real exploit step toward this branch goal: {goal_phrase}"
        return "Produce a runnable proof branch that reaches the first non-setup exploit step under the current variant."
    if packet.get("failure_stage") in {"trigger", "sequence", "transition"}:
        if goal_phrase:
            return f"Produce a runnable proof branch that reaches a deeper exploit node and starts converting the current contradiction into this end-state: {goal_phrase}"
        return "Produce a runnable proof branch that reaches a deeper exploit node than the current failed branch."
    if packet.get("failure_stage") == "assertion":
        if goal_phrase:
            return f"Produce a runnable proof branch that preserves the exploit path and proves the branch-specific end-state with a concrete assertion: {goal_phrase}"
        return "Produce a runnable proof branch that preserves the exploit path and demonstrates the targeted invariant break with a concrete assertion."
    if packet.get("status") == "unverified":
        if goal_phrase:
            return f"Convert the planned branch into a runnable proof that reaches at least one observed exploit-state transition on the way to: {goal_phrase}"
        return "Convert the planned branch into a runnable proof with at least one observed exploit-state transition."
    if contradiction_classes or goal_classes:
        tail = []
        if contradiction_classes:
            tail.append(f"contradiction class {contradiction_classes}")
        if goal_classes:
            tail.append(f"goal classes {', '.join(goal_classes[:3])}")
        return "Deepen the current branch into a runnable proof or fail fast with a sharper blocker that narrows the next branch mutation around " + " and ".join(tail) + "."
    return "Deepen the current branch into a runnable proof or fail fast with a sharper blocker that narrows the next branch mutation."


def bounded_task_prompt(packet: dict, designated: dict) -> str:
    files = "\n".join(f"- {path}" for path in packet.get("files_to_read", [])) or "- none recorded"
    edit_files = "\n".join(f"- {path}" for path in packet.get("files_to_edit", [])) or "- none recorded"
    blockers = "\n".join(f"- {gap}" for gap in packet.get("blocking_gaps", [])) or "- none recorded"
    fronts = ", ".join(packet.get("fronts", [])) or "none recorded"
    contradictions = ", ".join(packet.get("supporting_contradictions", [])) or "none recorded"
    contradiction_classes = ", ".join(packet.get("contradiction_classes", []) or ["none recorded"])
    lane_maturity = ", ".join(packet.get("lane_maturity_levels", []) or ["none recorded"])
    lane_states = ", ".join(packet.get("lane_states_reached", []) or ["none recorded"])
    lane_evidence = ", ".join(packet.get("lane_evidence_kinds", []) or ["none recorded"])
    sibling_focus = packet.get("sibling_focus") or "none recorded"
    sibling_goal = packet.get("sibling_goal") or "none recorded"
    sibling_objective = packet.get("sibling_objective") or "none recorded"
    sibling_hypothesis = packet.get("sibling_hypothesis") or "none recorded"
    goal_classes = ", ".join(packet.get("goal_classes", []) or ["none recorded"])
    conversion = packet.get("branch_conversion_contract", {}) or {}
    conversion_observed = conversion.get("observed_state", "none recorded")
    conversion_target = conversion.get("desired_end_state", "none recorded")
    conversion_success = conversion.get("success_condition", "none recorded")
    return "\n".join(
        [
            f"You are the `{designated['id']}` subagent.",
            f"Work only on branch `{packet['candidate_id']}` variant `{packet.get('candidate_variant', 'primary')}`.",
            f"Current fronts: {fronts}.",
            f"Supporting contradictions: {contradictions}.",
            f"Contradiction classes: {contradiction_classes}.",
            f"Failure stage: {packet.get('failure_stage', 'unknown')}.",
            f"Failed node: {packet.get('failed_node', 'unknown')}.",
            f"Branch family posture: {packet.get('branch_family_posture', 'unknown')}.",
            f"Lane posture: {packet.get('lane_posture', 'unknown')}.",
            f"Lane maturity: {lane_maturity}.",
            f"Lane reached states: {lane_states}.",
            f"Lane evidence kinds: {lane_evidence}.",
            f"Current evidence confidence: {packet.get('evidence_confidence', 'unknown')}.",
            f"Current reached state: {packet.get('state_reached', 'unknown')}.",
            f"Sibling focus: {sibling_focus}.",
            f"Sibling goal: {sibling_goal}.",
            f"Sibling objective: {sibling_objective}.",
            f"Sibling hypothesis: {sibling_hypothesis}.",
            f"Goal classes: {goal_classes}.",
            f"Conversion observed state: {conversion_observed}.",
            f"Conversion target end-state: {conversion_target}.",
            f"Conversion success condition: {conversion_success}.",
            "Read these files first:",
            files,
            "You may edit only these files unless a directly adjacent fix is required:",
            edit_files,
            "Current blockers:",
            blockers,
            f"Finish line: {packet['expected_finish_line']}",
            "Return only an integration-ready summary: what changed, what still blocks, and whether the branch deepened or failed fast.",
        ]
    )


def derive_proof_escalation(summary: dict, strategic_state: dict, profiles: list[dict], proof_lanes: dict, evidence_summary: dict, operator_bias: dict) -> dict:
    artifacts = summary.get("artifacts", {})
    board = load_json(Path(artifacts["board"])) if artifacts.get("board") else {}
    rankings = load_json(Path(artifacts["rankings"])) if artifacts.get("rankings") else {}
    verification = load_json(Path(artifacts["verification_report"])) if artifacts.get("verification_report") else {}
    proof_manifest = load_json(Path(artifacts["proof_manifest"])) if artifacts.get("proof_manifest") else {}

    candidates = candidate_map(board)
    manifests = proof_manifest_candidate_map(proof_manifest)
    family_map = family_posture_map(strategic_state)
    lane_map = proof_lane_map(proof_lanes)
    evidence_map = evidence_kind_map(evidence_summary)
    bias_map = operator_bias_map(operator_bias)
    ranked_by_id = {item.get("candidate_id"): item for item in rankings.get("ranked_candidates", [])}
    rejected_by_id = {item.get("candidate_id"): item for item in verification.get("rejected_proofs", [])}

    packets = []
    for candidate_id in summary.get("attempted_candidates", []):
        candidate = candidates.get(candidate_id)
        if not candidate:
            continue
        manifest_entry = manifests.get(candidate_id, {})
        verification_item = rejected_by_id.get(candidate_id)
        lineage = candidate.get("candidate_lineage", {})
        root_candidate = lineage.get("root_candidate", candidate_id)
        family = family_map.get(root_candidate, {})
        ranked = ranked_by_id.get(candidate_id, {})
        lane_front = next((front for front in candidate.get("fronts", []) if front in lane_map), candidate.get("fronts", [None])[0])
        lane = lane_map.get(lane_front, {}) if lane_front else {}
        lane_bias = bias_map.get(lane_front, {}) if lane_front else {}
        evidence = (verification_item or {}).get("execution_evidence", {}) or {}
        evidence_kind = evidence.get("kind")
        contradiction_classes = compact_values([
            proof_contradiction_class(item) or ""
            for item in candidate.get("supporting_contradictions", [])
        ])
        goal_classes = goal_signals(candidate.get("target_end_state"), candidate.get("attacker_objective"), candidate.get("exploit_hypothesis"))
        packet = {
            "candidate_id": candidate_id,
            "candidate_variant": lineage.get("variant", candidate.get("proof_plan_state", {}).get("current_variant", "primary")),
            "root_candidate": root_candidate,
            "title": candidate.get("title"),
            "fronts": candidate.get("fronts", []),
            "supporting_contradictions": candidate.get("supporting_contradictions", []),
            "failed_node": (verification_item or {}).get("failed_node"),
            "failure_stage": (verification_item or {}).get("failure_stage"),
            "failure_mode": (verification_item or {}).get("failure_mode"),
            "status": (verification_item or {}).get("status", "pending"),
            "progress_classification": ((verification_item or {}).get("progress") or {}).get("classification") or (lineage.get("progress_assessment") or {}).get("classification"),
            "branch_family_posture": family.get("progress_posture"),
            "blocking_gaps": (verification_item or {}).get("blocking_gaps", []),
            "why_now": ranked.get("why_now"),
            "proof_maturity": (verification_item or {}).get("proof_maturity") or (candidate.get("proof_plan_state") or {}).get("proof_maturity"),
            "evidence_confidence": (verification_item or {}).get("evidence_confidence") or (candidate.get("proof_plan_state") or {}).get("evidence_confidence"),
            "state_reached": evidence.get("state_reached") or ((verification_item or {}).get("trace_summary") or {}).get("state_reached"),
            "evidence_kind": evidence_kind,
            "contradiction_classes": contradiction_classes,
            "sibling_focus": lineage.get("sibling_focus"),
            "sibling_goal": candidate.get("target_end_state"),
            "sibling_objective": candidate.get("attacker_objective"),
            "sibling_hypothesis": candidate.get("exploit_hypothesis"),
            "goal_classes": goal_classes,
            "lane_front": lane_front,
            "lane_posture": lane_bias.get("posture"),
            "lane_rationale": lane_bias.get("rationale", []),
            "lane_maturity_levels": lane.get("proof_maturity_levels", []),
            "lane_states_reached": lane.get("state_reached", []),
            "lane_evidence_kinds": lane.get("evidence_kinds", []),
            "lane_contradiction_classes": lane.get("contradiction_classes", []),
            "lane_sibling_focuses": lane.get("sibling_focuses", []),
            "lane_goal_end_states": lane.get("goal_end_states", []),
            "lane_verified_candidates": lane.get("verified_candidates", []),
            "lane_blocked_candidates": lane.get("blocked_candidates", []),
            "evidence_summary": evidence_map.get(evidence_kind, {}) if evidence_kind else {},
        }
        packet.update(candidate_file_refs(summary, manifest_entry, verification_item))
        packet["branch_conversion_contract"] = branch_conversion_contract(packet)
        packet["expected_finish_line"] = finish_line(packet)
        designated = designated_subagent(packet, profiles)
        packet["designated_subagent_id"] = designated["id"]
        packet["designated_model"] = designated["model"]
        packet["designated_model_reasoning_effort"] = designated["model_reasoning_effort"]
        packet["bounded_task_prompt"] = bounded_task_prompt(packet, designated)
        packets.append(packet)

    return {
        "workspace": summary.get("workspace"),
        "stop_reason": strategic_state.get("stop_reason"),
        "dispatch_packets": packets,
    }


def derive_strategic_state(summary: dict) -> dict:
    artifacts = summary.get("artifacts", {})
    board = load_json(Path(artifacts["board"])) if artifacts.get("board") else {}
    fronts_payload = load_json(Path(artifacts["fronts"])) if artifacts.get("fronts") else {}
    rankings = load_json(Path(artifacts["rankings"])) if artifacts.get("rankings") else {}
    verification = load_json(Path(artifacts["verification_report"])) if artifacts.get("verification_report") else {}

    front_map = {item["name"]: item for item in fronts_payload.get("fronts", [])}
    dominant_fronts = []
    for front in sorted(board.get("attack_fronts", []), key=lambda item: item.get("priority", 99))[:5]:
        expanded = front_map.get(front["name"], {})
        dominant_fronts.append(
            {
                "name": front["name"],
                "priority": front.get("priority"),
                "focus_areas": expanded.get("focus_areas", []),
                "supporting_contradictions": expanded.get("supporting_contradictions", []),
                "terrain_context": expanded.get("terrain_context", [])[:6],
            }
        )

    contradictions = [
        {
            "id": item.get("id"),
            "tension": item.get("tension"),
            "evidence": item.get("evidence", [])[:5],
        }
        for item in board.get("contradictions", [])[:8]
    ]

    proof_blockers = [
        {
            "candidate_id": item.get("candidate_id"),
            "status": item.get("status"),
            "failure_mode": item.get("failure_mode"),
            "blocking_gaps": item.get("blocking_gaps", [])[:5],
        }
        for item in verification.get("rejected_proofs", [])[:8]
    ]

    next_moves = []
    for ranked in rankings.get("ranked_candidates", [])[:5]:
        reasoning = ranked.get("reasoning", {})
        economic = reasoning.get("economic", {})
        next_moves.append(
            {
                "candidate_id": ranked.get("candidate_id"),
                "title": ranked.get("title"),
                "rank": ranked.get("rank"),
                "fronts": ranked.get("fronts", []),
                "why_now": ranked.get("why_now"),
                "blocking_pressure": reasoning.get("contradiction_pressure"),
                "economic_feasibility": economic.get("feasibility"),
            }
        )

    recent_wave = (summary.get("waves") or [])[-1] if summary.get("waves") else None
    branch_families = summary.get("branch_families", {})

    return {
        "workspace": summary.get("workspace"),
        "stop_reason": summary.get("stop_reason"),
        "waves_completed": summary.get("waves_completed", 0),
        "dominant_fronts": dominant_fronts,
        "active_contradictions": contradictions,
        "proof_blockers": proof_blockers,
        "next_moves": next_moves,
        "attempted_candidates": summary.get("attempted_candidates", []),
        "attempted_attempts": summary.get("attempted_attempts", []),
        "branch_families": branch_families,
        "recent_wave": recent_wave,
        "verified_count": verification.get("verified_count", 0),
        "submission_queue_size": len(verification.get("submission_queue", [])),
    }


def verification_items(verification: dict) -> list[dict]:
    return (verification.get("verified_proofs") or []) + (verification.get("rejected_proofs") or [])


def derive_proof_lanes(summary: dict, strategic_state: dict) -> dict:
    artifacts = summary.get("artifacts", {})
    board = load_json(Path(artifacts["board"])) if artifacts.get("board") else {}
    verification = load_json(Path(artifacts["verification_report"])) if artifacts.get("verification_report") else {}
    proof_manifest = load_json(Path(artifacts["proof_manifest"])) if artifacts.get("proof_manifest") else {}
    manifests = proof_manifest_candidate_map(proof_manifest)
    verification_by_id = {item.get("candidate_id"): item for item in verification_items(verification) if item.get("candidate_id")}
    lanes: dict[str, dict] = {}
    for candidate in board.get("chain_candidates", []):
        for front in candidate.get("fronts", []):
            lane = lanes.setdefault(front, {
                "front": front,
                "candidate_count": 0,
                "active_candidates": [],
                "proof_maturity_levels": [],
                "state_reached": [],
                "evidence_kinds": [],
                "contradiction_classes": [],
                "sibling_focuses": [],
                "goal_end_states": [],
                "conversion_programs": [],
                "verified_candidates": [],
                "blocked_candidates": [],
            })
            lane["candidate_count"] += 1
            lane["active_candidates"].append(candidate.get("id"))
            lineage = candidate.get("candidate_lineage", {}) or {}
            if lineage.get("sibling_focus"):
                lane["sibling_focuses"].append(lineage.get("sibling_focus"))
            if candidate.get("target_end_state"):
                lane["goal_end_states"].append(candidate.get("target_end_state"))
            lane["conversion_programs"].append({
                "observed_state": ((verification_by_id.get(candidate.get("id"), {}) or {}).get("execution_evidence", {}) or {}).get("state_reached") or (((verification_by_id.get(candidate.get("id"), {}) or {}).get("trace_summary") or {}).get("state_reached")) or "unknown-observed-state",
                "desired_end_state": candidate.get("target_end_state") or candidate.get("attacker_objective") or "unknown-end-state",
                "goal_classes": goal_signals(candidate.get("target_end_state"), candidate.get("attacker_objective"), candidate.get("exploit_hypothesis")),
            })
            for contradiction_id in candidate.get("supporting_contradictions", []):
                contradiction_class = proof_contradiction_class(contradiction_id)
                if contradiction_class:
                    lane["contradiction_classes"].append(contradiction_class)
            candidate_id = candidate.get("id")
            verification_item = verification_by_id.get(candidate_id, {})
            manifest_entry = manifests.get(candidate_id, {})
            maturity = verification_item.get("proof_maturity") or ((candidate.get("proof_plan_state") or {}).get("proof_maturity")) or manifest_entry.get("proof_state")
            if maturity:
                lane["proof_maturity_levels"].append(maturity)
            evidence = verification_item.get("execution_evidence", {}) or {}
            if evidence.get("kind"):
                lane["evidence_kinds"].append(evidence.get("kind"))
            if evidence.get("state_reached"):
                lane["state_reached"].append(evidence.get("state_reached"))
            if verification_item.get("status") == "verified":
                lane["verified_candidates"].append(candidate_id)
            if verification_item.get("status") in {"rejected", "unverified"}:
                lane["blocked_candidates"].append(candidate_id)
    ordered = []
    for front in strategic_state.get("dominant_fronts", []):
        lane = lanes.pop(front.get("name"), None)
        if lane:
            lane["proof_maturity_levels"] = sorted(set(lane.get("proof_maturity_levels", [])))
            lane["state_reached"] = sorted(set(lane.get("state_reached", [])))
            lane["evidence_kinds"] = sorted(set(lane.get("evidence_kinds", [])))
            lane["active_candidates"] = sorted(set(lane.get("active_candidates", [])))
            lane["contradiction_classes"] = compact_values(lane.get("contradiction_classes", []))
            lane["sibling_focuses"] = compact_values(lane.get("sibling_focuses", []))
            lane["goal_end_states"] = compact_values(lane.get("goal_end_states", []))
            lane["conversion_programs"] = [lane_conversion_program(lane)] if lane.get("goal_end_states") or lane.get("state_reached") else []
            lane["verified_candidates"] = sorted(set(lane.get("verified_candidates", [])))
            lane["blocked_candidates"] = sorted(set(lane.get("blocked_candidates", [])))
            ordered.append(lane)
    for lane in lanes.values():
        lane["proof_maturity_levels"] = sorted(set(lane.get("proof_maturity_levels", [])))
        lane["state_reached"] = sorted(set(lane.get("state_reached", [])))
        lane["evidence_kinds"] = sorted(set(lane.get("evidence_kinds", [])))
        lane["active_candidates"] = sorted(set(lane.get("active_candidates", [])))
        lane["contradiction_classes"] = compact_values(lane.get("contradiction_classes", []))
        lane["sibling_focuses"] = compact_values(lane.get("sibling_focuses", []))
        lane["goal_end_states"] = compact_values(lane.get("goal_end_states", []))
        lane["conversion_programs"] = [lane_conversion_program(lane)] if lane.get("goal_end_states") or lane.get("state_reached") else []
        lane["verified_candidates"] = sorted(set(lane.get("verified_candidates", [])))
        lane["blocked_candidates"] = sorted(set(lane.get("blocked_candidates", [])))
        ordered.append(lane)
    return {"workspace": summary.get("workspace"), "lanes": ordered}


def derive_evidence_summary(summary: dict, strategic_state: dict) -> dict:
    artifacts = summary.get("artifacts", {})
    board = load_json(Path(artifacts["board"])) if artifacts.get("board") else {}
    candidate_index = candidate_map(board)
    verification = load_json(Path(artifacts["verification_report"])) if artifacts.get("verification_report") else {}
    by_kind: dict[str, dict] = {}
    for item in verification_items(verification):
        evidence = item.get("execution_evidence", {}) or {}
        kind = evidence.get("kind")
        if not kind:
            continue
        bucket = by_kind.setdefault(kind, {
            "kind": kind,
            "count": 0,
            "states_reached": [],
            "maturity_levels": [],
            "confidence_levels": [],
            "contradiction_classes": [],
            "sibling_focuses": [],
            "goal_end_states": [],
            "conversion_programs": [],
            "sample_candidates": [],
        })
        bucket["count"] += 1
        if evidence.get("state_reached"):
            bucket["states_reached"].append(evidence.get("state_reached"))
        if item.get("proof_maturity"):
            bucket["maturity_levels"].append(item.get("proof_maturity"))
        if item.get("evidence_confidence"):
            bucket["confidence_levels"].append(item.get("evidence_confidence"))
        if item.get("candidate_id"):
            bucket["sample_candidates"].append(item.get("candidate_id"))
        candidate = candidate_index.get(item.get("candidate_id"))
        if candidate:
            lineage = candidate.get("candidate_lineage", {}) or {}
            if lineage.get("sibling_focus"):
                bucket["sibling_focuses"].append(lineage.get("sibling_focus"))
            if candidate.get("target_end_state"):
                bucket["goal_end_states"].append(candidate.get("target_end_state"))
            for contradiction_id in candidate.get("supporting_contradictions", []):
                contradiction_class = proof_contradiction_class(contradiction_id)
                if contradiction_class:
                    bucket["contradiction_classes"].append(contradiction_class)
            bucket["conversion_programs"].append({
                "observed_state": evidence.get("state_reached") or "unknown-observed-state",
                "desired_end_state": candidate.get("target_end_state") or candidate.get("attacker_objective") or "unknown-end-state",
                "goal_classes": goal_signals(candidate.get("target_end_state"), candidate.get("attacker_objective"), candidate.get("exploit_hypothesis")),
            })
    evidence_items = []
    for bucket in by_kind.values():
        bucket["states_reached"] = sorted(set(bucket["states_reached"]))
        bucket["maturity_levels"] = sorted(set(bucket["maturity_levels"]))
        bucket["confidence_levels"] = sorted(set(bucket["confidence_levels"]))
        bucket["contradiction_classes"] = compact_values(bucket["contradiction_classes"])
        bucket["sibling_focuses"] = compact_values(bucket["sibling_focuses"])
        bucket["goal_end_states"] = compact_values(bucket["goal_end_states"])
        bucket["conversion_programs"] = [{
            "observed_state": item.get("observed_state", "unknown-observed-state"),
            "desired_end_state": item.get("desired_end_state", "unknown-end-state"),
            "goal_classes": item.get("goal_classes", []),
        } for item in bucket.get("conversion_programs", [])[:3]]
        bucket["sample_candidates"] = sorted(set(bucket["sample_candidates"]))[:5]
        evidence_items.append(bucket)
    evidence_items.sort(key=lambda item: (-item.get("count", 0), item.get("kind", "")))
    return {
        "workspace": summary.get("workspace"),
        "verified_count": verification.get("verified_count", 0),
        "rejected_count": verification.get("rejected_count", 0),
        "evidence": evidence_items,
    }


def derive_operator_bias(summary: dict, strategic_state: dict, proof_lanes: dict, evidence_summary: dict) -> dict:
    dominant_fronts = [item.get("name") for item in strategic_state.get("dominant_fronts", [])]
    blockers = strategic_state.get("proof_blockers", [])
    front_bias = []
    for lane in proof_lanes.get("lanes", []):
        posture = "deepen"
        rationale = []
        if lane.get("verified_candidates"):
            posture = "harvest-and-harden"
            rationale.append("lane already has verified candidates")
        elif any(level in {"assertion-grounded", "verified"} for level in lane.get("proof_maturity_levels", [])):
            posture = "deepen"
            rationale.append("lane has assertion-grounded evidence")
        elif lane.get("blocked_candidates") and not lane.get("state_reached"):
            posture = "clear-blockers-first"
            rationale.append("lane is blocked without concrete reached state")
        elif lane.get("evidence_kinds"):
            posture = "deepen"
            rationale.append("lane has typed execution evidence")
        else:
            posture = "explore-cautiously"
            rationale.append("lane lacks typed execution evidence")
        if lane.get("contradiction_classes"):
            rationale.append(f"contradiction classes: {', '.join(lane.get('contradiction_classes', [])[:3])}")
        if lane.get("sibling_focuses"):
            rationale.append(f"sibling focuses: {', '.join(lane.get('sibling_focuses', [])[:3])}")
            if lane.get("goal_end_states"):
                rationale.append(f"goal end-states: {', '.join(lane.get('goal_end_states', [])[:2])}")
        front_bias.append({
            "front": lane.get("front"),
            "posture": posture,
            "rationale": rationale,
            "conversion_programs": lane.get("conversion_programs", [])[:2],
        })
    avoid = []
    for blocker in blockers[:8]:
        if blocker.get("failure_mode") in {"setup", "authority"} and blocker.get("candidate_id"):
            avoid.append({
                "candidate_id": blocker.get("candidate_id"),
                "why": blocker.get("failure_mode"),
            })
    return {
        "workspace": summary.get("workspace"),
        "dominant_fronts": dominant_fronts,
        "front_bias": front_bias,
        "avoid_until_cleared": avoid,
        "preferred_next_action": (front_bias[0]["posture"] if front_bias else "explore-cautiously"),
        "stop_reason": strategic_state.get("stop_reason"),
    }


def render_json_reference(payload: dict) -> str:
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"


def render_skill_md(summary: dict, skill_name: str, strategic_state: dict, proof_lanes: dict, evidence_summary: dict, operator_bias: dict) -> str:
    workspace = summary["workspace"]
    artifacts = summary["artifacts"]

    dominant_front_lines = "\n".join(
        f"- {front['name']} (priority {front['priority']}): " + ", ".join(front.get("focus_areas", [])[:3])
        for front in strategic_state.get("dominant_fronts", [])
    ) or "- none recorded"
    contradiction_lines = "\n".join(
        f"- {item['id']}: {item['tension']}"
        for item in strategic_state.get("active_contradictions", [])[:5]
    ) or "- none recorded"
    blocker_lines = "\n".join(
        f"- {item['candidate_id']} ({item.get('failure_mode', 'unknown')}): " + ", ".join(item.get("blocking_gaps", [])[:2])
        for item in strategic_state.get("proof_blockers", [])[:5]
    ) or "- none recorded"
    next_move_lines = "\n".join(
        f"- {item['candidate_id']}: {item.get('why_now', 'Pressure next.')}"
        for item in strategic_state.get("next_moves", [])[:5]
    ) or "- none recorded"
    branch_lines = "\n".join(
        f"- {family['root_candidate']}: {family.get('branch_count', 0)} branches, {family.get('active_count', 0)} active, deepened {family.get('deepened_count', 0)}, stalled {family.get('lateral_count', 0)}, regressed {family.get('regressed_count', 0)}, posture {family.get('progress_posture')}"
        for family in strategic_state.get("branch_families", {}).get("families", [])[:5]
    ) or "- none recorded"
    proof_lane_lines = "\n".join(
        f"- {lane['front']}: maturity {', '.join(lane.get('proof_maturity_levels', []) or ['none'])}; states {', '.join(lane.get('state_reached', []) or ['none'])}; evidence {', '.join(lane.get('evidence_kinds', []) or ['none'])}; contradiction classes {', '.join(lane.get('contradiction_classes', []) or ['none'])}; sibling focuses {', '.join(lane.get('sibling_focuses', []) or ['none'])}; goal end-states {', '.join(lane.get('goal_end_states', []) or ['none'])}; conversion {((lane.get('conversion_programs') or [{}])[0]).get('observed_state', 'unknown')} -> {((lane.get('conversion_programs') or [{}])[0]).get('desired_end_state', 'unknown')}"
        for lane in proof_lanes.get('lanes', [])[:6]
    ) or "- none recorded"
    evidence_lines = "\n".join(
        f"- {item['kind']}: count {item.get('count', 0)}, states {', '.join(item.get('states_reached', []) or ['none'])}, confidence {', '.join(item.get('confidence_levels', []) or ['none'])}, contradiction classes {', '.join(item.get('contradiction_classes', []) or ['none'])}, sibling focuses {', '.join(item.get('sibling_focuses', []) or ['none'])}, goal end-states {', '.join(item.get('goal_end_states', []) or ['none'])}"
        for item in evidence_summary.get('evidence', [])[:6]
    ) or "- none recorded"
    operator_bias_lines = "\n".join(
        f"- {item['front']}: {item.get('posture')} because {', '.join(item.get('rationale', []) or ['no rationale'])}; conversion {((item.get('conversion_programs') or [{}])[0]).get('observed_state', 'unknown')} -> {((item.get('conversion_programs') or [{}])[0]).get('desired_end_state', 'unknown')}"
        for item in operator_bias.get('front_bias', [])[:6]
    ) or "- none recorded"

    return f'''---
name: {skill_name}
description: Target-specific Web3 audit runtime bound to {workspace}. Use when operating on this exact workspace and when the prepared .apex artifacts should shape further proof work rather than rebuilding context from scratch.
---

# {skill_name.replace('-', ' ').title()}

This skill is bound to the target workspace at `{workspace}`.

Use it to continue operating on that workspace after `apex-forge` has already prepared runtime artifacts in the target `.apex` tree.

## Bound Workspace

- target workspace: `{workspace}`
- terrain: `{artifacts['terrain']}`
- board: `{artifacts['board']}`
- fronts: `{artifacts['fronts']}`
- rankings: `{artifacts['rankings']}`
- proof manifest: `{artifacts['proof_manifest']}`
- verification report: `{artifacts['verification_report']}`
- submission bundle dir: `{artifacts['submission_bundle_dir']}`
- strategic state: `references/strategic-state.json`
- proof lanes: `references/proof-lanes.json`
- evidence summary: `references/evidence-summary.json`
- operator bias: `references/operator-bias.json`

## Live Battle State

- stop reason: `{strategic_state.get('stop_reason')}`
- waves completed: `{strategic_state.get('waves_completed')}`
- verified proofs: `{strategic_state.get('verified_count')}`
- submission queue size: `{strategic_state.get('submission_queue_size')}`

### Dominant Fronts
{dominant_front_lines}

### Active Contradictions
{contradiction_lines}

### Proof Blockers
{blocker_lines}

### Branch Families
{branch_lines}

### Proof Lanes
{proof_lane_lines}

### Evidence Summary
{evidence_lines}

### Operator Bias
{operator_bias_lines}

### Next Moves
{next_move_lines}

### Subagent Profiles
- agent definitions: `agents/openai.yaml`
- pinned subagent profiles: `references/subagent-profiles.json`
- role prompts: `agents/*.md`
- escalation packets: `references/proof-escalation.json`

## Operating Rule

Do not recreate the skill scaffold manually.
This compiled skill was initialized through the same `skill-creator` initializer path used for normal skill creation.

Do not move the runtime artifacts into this skill folder.
They belong in the target workspace and should continue to be updated there.

## Execution Posture

1. Load the target `.apex` artifacts first.
2. Read `references/strategic-state.json`, `references/proof-lanes.json`, and `references/operator-bias.json` before choosing the next pressure move.
3. Use the board, rankings, proof manifest, and `references/evidence-summary.json` as the current attack memory.
4. Prefer fronts whose proof lanes already have typed evidence and stronger maturity.
5. Deepen or repair proofs in the bound target workspace.
6. Update verification and submission artifacts in the target workspace rather than duplicating them here.

## Subagent Rule

Do not spawn subagents automatically.
Only use subagent workflows when the user explicitly asks for subagents or parallel agent work.
When subagents are used, follow `references/subagents.md` exactly.
'''


def render_runtime_reference(summary: dict) -> str:
    return json.dumps(summary, indent=2, sort_keys=True) + '\n'


def render_strategic_state_reference(strategic_state: dict) -> str:
    return json.dumps(strategic_state, indent=2, sort_keys=True) + '\n'


def render_subagents_reference() -> str:
    return Path('/home/suhail/Projects/Personal/skills/apex-forge/references/subagents.md').read_text()


def render_proof_escalation_reference(escalation: dict) -> str:
    return json.dumps(escalation, indent=2, sort_keys=True) + "\n"


def render_helper_script() -> str:
    return '''#!/usr/bin/env python3
"""Print the bound target workspace, forge artifacts, and strategic state for this compiled skill."""

from __future__ import annotations

import json
from pathlib import Path


def main() -> None:
    root = Path(__file__).resolve().parent.parent / 'references'
    runtime = json.loads((root / 'bound-runtime.json').read_text())
    strategic_state = json.loads((root / 'strategic-state.json').read_text())
    print(json.dumps({
        'workspace': runtime['workspace'],
        'artifacts': runtime['artifacts'],
        'strategic_state': strategic_state,
    }, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
'''


def main() -> None:
    args = parse_args()
    summary_path = Path(args.summary).resolve()
    summary = load_json(summary_path)
    strategic_state = derive_strategic_state(summary)
    proof_lanes = derive_proof_lanes(summary, strategic_state)
    evidence_summary = derive_evidence_summary(summary, strategic_state)
    operator_bias = derive_operator_bias(summary, strategic_state, proof_lanes, evidence_summary)
    subagent_profiles = derive_subagent_profiles(strategic_state)
    escalation = derive_proof_escalation(summary, strategic_state, subagent_profiles, proof_lanes, evidence_summary, operator_bias)
    skill_path = Path(args.skill_path).resolve() if args.skill_path else default_skill_path()
    skill_dir = skill_path / args.skill_name

    if skill_dir.exists():
        shutil.rmtree(skill_dir)

    rendered_skill_dir = call_init_skill(args.skill_name, skill_path)
    (rendered_skill_dir / 'SKILL.md').write_text(render_skill_md(summary, args.skill_name, strategic_state, proof_lanes, evidence_summary, operator_bias))
    (rendered_skill_dir / 'references' / 'bound-runtime.json').write_text(render_runtime_reference(summary))
    (rendered_skill_dir / 'references' / 'strategic-state.json').write_text(render_strategic_state_reference(strategic_state))
    (rendered_skill_dir / 'references' / 'proof-lanes.json').write_text(render_json_reference(proof_lanes))
    (rendered_skill_dir / 'references' / 'evidence-summary.json').write_text(render_json_reference(evidence_summary))
    (rendered_skill_dir / 'references' / 'operator-bias.json').write_text(render_json_reference(operator_bias))
    (rendered_skill_dir / 'references' / 'subagents.md').write_text(render_subagents_reference())
    (rendered_skill_dir / 'references' / 'subagent-profiles.json').write_text(render_subagent_profiles_reference(subagent_profiles))
    (rendered_skill_dir / 'references' / 'proof-escalation.json').write_text(render_proof_escalation_reference(escalation))
    agents_dir = rendered_skill_dir / 'agents'
    agents_dir.mkdir(parents=True, exist_ok=True)
    (agents_dir / 'openai.yaml').write_text(render_agents_yaml(summary, subagent_profiles))
    for profile in subagent_profiles:
        (agents_dir / f"{profile['id']}.md").write_text(render_subagent_prompt(profile, strategic_state, proof_lanes, evidence_summary, operator_bias))
    helper = rendered_skill_dir / 'scripts' / 'show_bound_runtime.py'
    helper.write_text(render_helper_script())
    helper.chmod(0o755)

    metadata = {
        'rendered_skill': str(rendered_skill_dir),
        'target_workspace': summary['workspace'],
        'artifact_root': str(Path(summary['artifacts']['terrain']).resolve().parent),
    }
    write_json(rendered_skill_dir / 'references' / 'render-metadata.json', metadata)
    print(rendered_skill_dir)


if __name__ == '__main__':
    main()
