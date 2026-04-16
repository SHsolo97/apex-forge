#!/usr/bin/env python3
"""Verify proof manifests against runtime results or direct Foundry execution and emit verification JSON."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path

from models import write_json


PASS_STATES = {"passed", "pass", "verified", "ok", "success"}
FAIL_STATES = {"failed", "fail", "rejected", "error", "timeout"}
PLACEHOLDER_MARKERS = (
    "proof scaffold placeholder",
    "implement _step",
    "assertion placeholder",
)


ACCOUNTING_OBSERVATION_RE = re.compile(r"ApexAccountingObservation\(([^)]*)\)")
ACCOUNTING_CONVERSION_OBSERVATION_RE = re.compile(r"ApexAccountingConversionObservation\(([^)]*)\)")
ORACLE_OBSERVATION_RE = re.compile(r"ApexOracleObservation\(([^)]*)\)")
ORACLE_CONVERSION_OBSERVATION_RE = re.compile(r"ApexOracleConversionObservation\(([^)]*)\)")
TOKEN_OBSERVATION_RE = re.compile(r"ApexTokenObservation\(([^)]*)\)")
TOKEN_CONVERSION_OBSERVATION_RE = re.compile(r"ApexTokenConversionObservation\(([^)]*)\)")
LIVENESS_OBSERVATION_RE = re.compile(r"ApexLivenessObservation\(([^)]*)\)")
LIVENESS_CONVERSION_OBSERVATION_RE = re.compile(r"ApexLivenessConversionObservation\(([^)]*)\)")
CROSS_CHAIN_OBSERVATION_RE = re.compile(r"ApexCrossChainObservation\(([^)]*)\)")
CROSS_CHAIN_CONVERSION_OBSERVATION_RE = re.compile(r"ApexCrossChainConversionObservation\(([^)]*)\)")
MEV_OBSERVATION_RE = re.compile(r"ApexMevObservation\(([^)]*)\)")
MEV_CONVERSION_OBSERVATION_RE = re.compile(r"ApexMevConversionObservation\(([^)]*)\)")


def parse_execution_evidence(notes: list[str]) -> dict:
    joined = " ".join(notes)
    match = ACCOUNTING_CONVERSION_OBSERVATION_RE.search(joined)
    if match:
        try:
            values = [int(part.strip()) for part in match.group(1).split(",")]
        except ValueError:
            values = []
        if len(values) == 8:
            evidence = {
                "kind": "accounting-conversion-observation",
                "assets_before": values[0],
                "assets_after": values[1],
                "supply_before": values[2],
                "supply_after": values[3],
                "attacker_before": values[4],
                "attacker_after": values[5],
                "delta_observed": bool(values[6]),
                "conversion_ready": bool(values[7]),
            }
            evidence["observed_deltas"] = {
                "total_assets": evidence["assets_after"] - evidence["assets_before"],
                "total_supply": evidence["supply_after"] - evidence["supply_before"],
                "attacker_balance": evidence["attacker_after"] - evidence["attacker_before"],
            }
            return evidence
    match = ACCOUNTING_OBSERVATION_RE.search(joined)
    if match:
        try:
            values = [int(part.strip()) for part in match.group(1).split(",")]
        except ValueError:
            values = []
        if len(values) == 9:
            evidence = {
                "kind": "accounting-observation",
                "assets_before": values[0],
                "assets_after": values[1],
                "supply_before": values[2],
                "supply_after": values[3],
                "attacker_before": values[4],
                "attacker_after": values[5],
                "action_attempted": bool(values[6]),
                "action_succeeded": bool(values[7]),
                "delta_observed": bool(values[8]),
            }
            evidence["observed_deltas"] = {
                "total_assets": evidence["assets_after"] - evidence["assets_before"],
                "total_supply": evidence["supply_after"] - evidence["supply_before"],
                "attacker_balance": evidence["attacker_after"] - evidence["attacker_before"],
            }
            return evidence
    match = ORACLE_CONVERSION_OBSERVATION_RE.search(joined)
    if match:
        try:
            values = [int(part.strip()) for part in match.group(1).split(",")]
        except ValueError:
            values = []
        if len(values) == 4:
            evidence = {
                "kind": "oracle-conversion-observation",
                "price_before": values[0],
                "price_after": values[1],
                "delta_observed": bool(values[2]),
                "conversion_ready": bool(values[3]),
            }
            evidence["observed_deltas"] = {
                "price": evidence["price_after"] - evidence["price_before"],
            }
            return evidence
    match = ORACLE_OBSERVATION_RE.search(joined)
    if match:
        try:
            values = [int(part.strip()) for part in match.group(1).split(",")]
        except ValueError:
            values = []
        if len(values) == 6:
            evidence = {
                "kind": "oracle-observation",
                "price_before": values[0],
                "price_after": values[1],
                "read_succeeded": bool(values[2]),
                "update_attempted": bool(values[3]),
                "update_succeeded": bool(values[4]),
                "delta_observed": bool(values[5]),
            }
            evidence["observed_deltas"] = {
                "price": evidence["price_after"] - evidence["price_before"],
            }
            return evidence
    match = TOKEN_CONVERSION_OBSERVATION_RE.search(joined)
    if match:
        try:
            values = [int(part.strip()) for part in match.group(1).split(",")]
        except ValueError:
            values = []
        if len(values) == 6:
            evidence = {
                "kind": "token-conversion-observation",
                "sender_before": values[0],
                "sender_after": values[1],
                "receiver_before": values[2],
                "receiver_after": values[3],
                "mismatch_observed": bool(values[4]),
                "conversion_ready": bool(values[5]),
            }
            evidence["observed_deltas"] = {
                "sender": evidence["sender_after"] - evidence["sender_before"],
                "receiver": evidence["receiver_after"] - evidence["receiver_before"],
            }
            return evidence
    match = TOKEN_OBSERVATION_RE.search(joined)
    if match:
        try:
            values = [int(part.strip()) for part in match.group(1).split(",")]
        except ValueError:
            values = []
        if len(values) == 8:
            evidence = {
                "kind": "token-observation",
                "sender_before": values[0],
                "sender_after": values[1],
                "receiver_before": values[2],
                "receiver_after": values[3],
                "transfer_attempted": bool(values[4]),
                "transfer_succeeded": bool(values[5]),
                "delta_observed": bool(values[6]),
                "mismatch_observed": bool(values[7]),
            }
            evidence["observed_deltas"] = {
                "sender": evidence["sender_after"] - evidence["sender_before"],
                "receiver": evidence["receiver_after"] - evidence["receiver_before"],
            }
            return evidence
    match = LIVENESS_CONVERSION_OBSERVATION_RE.search(joined)
    if match:
        try:
            values = [int(part.strip()) for part in match.group(1).split(",")]
        except ValueError:
            values = []
        if len(values) == 4:
            evidence = {
                "kind": "liveness-conversion-observation",
                "progress_before": values[0],
                "progress_after": values[1],
                "stuck_observed": bool(values[2]),
                "conversion_ready": bool(values[3]),
            }
            evidence["observed_deltas"] = {
                "progress": evidence["progress_after"] - evidence["progress_before"],
            }
            return evidence
    match = LIVENESS_OBSERVATION_RE.search(joined)
    if match:
        try:
            values = [int(part.strip()) for part in match.group(1).split(",")]
        except ValueError:
            values = []
        if len(values) == 6:
            evidence = {
                "kind": "liveness-observation",
                "progress_before": values[0],
                "progress_after": values[1],
                "action_attempted": bool(values[2]),
                "action_succeeded": bool(values[3]),
                "progress_observed": bool(values[4]),
                "stuck_observed": bool(values[5]),
            }
            evidence["observed_deltas"] = {
                "progress": evidence["progress_after"] - evidence["progress_before"],
            }
            return evidence
    match = CROSS_CHAIN_CONVERSION_OBSERVATION_RE.search(joined)
    if match:
        try:
            values = [int(part.strip()) for part in match.group(1).split(",")]
        except ValueError:
            values = []
        if len(values) == 4:
            evidence = {
                "kind": "cross-chain-conversion-observation",
                "counter_before": values[0],
                "counter_after": values[1],
                "acceptance_observed": bool(values[2]),
                "conversion_ready": bool(values[3]),
            }
            evidence["observed_deltas"] = {
                "counter": evidence["counter_after"] - evidence["counter_before"],
            }
            return evidence
    match = CROSS_CHAIN_OBSERVATION_RE.search(joined)
    if match:
        try:
            values = [int(part.strip()) for part in match.group(1).split(",")]
        except ValueError:
            values = []
        if len(values) == 6:
            evidence = {
                "kind": "cross-chain-observation",
                "counter_before": values[0],
                "counter_after": values[1],
                "action_attempted": bool(values[2]),
                "action_succeeded": bool(values[3]),
                "delta_observed": bool(values[4]),
                "replay_observed": bool(values[5]),
            }
            evidence["observed_deltas"] = {
                "counter": evidence["counter_after"] - evidence["counter_before"],
            }
            return evidence
    match = MEV_CONVERSION_OBSERVATION_RE.search(joined)
    if match:
        try:
            values = [int(part.strip()) for part in match.group(1).split(",")]
        except ValueError:
            values = []
        if len(values) == 5:
            evidence = {
                "kind": "mev-conversion-observation",
                "signal_before": values[0],
                "signal_after": values[1],
                "alternate_after": values[2],
                "ordering_observed": bool(values[3]),
                "conversion_ready": bool(values[4]),
            }
            evidence["observed_deltas"] = {
                "primary_path": evidence["signal_after"] - evidence["signal_before"],
                "alternate_path": evidence["alternate_after"] - evidence["signal_before"],
            }
            return evidence
    match = MEV_OBSERVATION_RE.search(joined)
    if not match:
        return {}
    try:
        values = [int(part.strip()) for part in match.group(1).split(",")]
    except ValueError:
        return {}
    if len(values) != 10:
        return {}
    evidence = {
        "kind": "mev-observation",
        "read_succeeded": bool(values[0]),
        "signal_before": values[1],
        "signal_mid": values[2],
        "signal_after": values[3],
        "alternate_after": values[4],
        "first_attempted": bool(values[5]),
        "first_succeeded": bool(values[6]),
        "second_attempted": bool(values[7]),
        "second_succeeded": bool(values[8]),
        "ordering_observed": bool(values[9]),
    }
    evidence["observed_deltas"] = {
        "primary_path": evidence["signal_after"] - evidence["signal_before"],
        "alternate_path": evidence["alternate_after"] - evidence["signal_before"],
    }
    return evidence


def evidence_flags(evidence: dict) -> list[str]:
    flags = []
    for key, value in evidence.items():
        if key in {"kind", "observed_deltas"}:
            continue
        if isinstance(value, bool) and value:
            flags.append(key)
    return flags


def execution_signal_category(evidence: dict) -> str:
    kind = evidence.get("kind")
    mapping = {
        "accounting-observation": "economic-state",
        "accounting-conversion-observation": "economic-conversion",
        "oracle-observation": "oracle-state",
        "oracle-conversion-observation": "oracle-conversion",
        "token-observation": "token-semantics",
        "token-conversion-observation": "token-conversion",
        "liveness-observation": "liveness-state",
        "liveness-conversion-observation": "liveness-conversion",
        "cross-chain-observation": "message-validation",
        "cross-chain-conversion-observation": "message-conversion",
        "mev-observation": "ordering-state",
        "mev-conversion-observation": "ordering-conversion",
    }
    return mapping.get(kind, "unknown")


def state_reached_from_evidence(evidence: dict, failure_stage: str) -> str:
    if not evidence:
        mapping = {
            "setup": "setup-incomplete",
            "trigger": "trigger-blocked",
            "sequence": "sequence-incomplete",
            "transition": "transition-unproven",
            "assertion": "assertion-unproven",
            "verified": "verified-end-state",
        }
        return mapping.get(failure_stage or "unknown", "unknown")
    kind = evidence.get("kind")
    if kind == "accounting-conversion-observation":
        if evidence.get("conversion_ready"):
            return "accounting-impact-conversion-observed"
        if evidence.get("delta_observed"):
            return "accounting-delta-observed"
    if kind == "accounting-observation":
        if evidence.get("delta_observed"):
            return "accounting-delta-observed"
        if evidence.get("action_succeeded"):
            return "accounting-path-executed"
        if evidence.get("action_attempted"):
            return "accounting-path-attempted"
    if kind == "oracle-conversion-observation":
        if evidence.get("conversion_ready"):
            return "oracle-impact-conversion-observed"
        if evidence.get("delta_observed"):
            return "oracle-delta-observed"
    if kind == "oracle-observation":
        if evidence.get("delta_observed"):
            return "oracle-delta-observed"
        if evidence.get("update_succeeded"):
            return "oracle-update-executed"
        if evidence.get("read_succeeded"):
            return "oracle-read-established"
    if kind == "token-conversion-observation":
        if evidence.get("conversion_ready"):
            return "token-impact-conversion-observed"
        if evidence.get("mismatch_observed"):
            return "token-mismatch-observed"
    if kind == "token-observation":
        if evidence.get("mismatch_observed"):
            return "token-mismatch-observed"
        if evidence.get("delta_observed"):
            return "token-delta-observed"
        if evidence.get("transfer_succeeded"):
            return "token-transfer-executed"
        if evidence.get("transfer_attempted"):
            return "token-transfer-attempted"
    if kind == "liveness-observation":
        if evidence.get("stuck_observed"):
            return "stuck-state-observed"
        if evidence.get("progress_observed"):
            return "progress-delta-observed"
        if evidence.get("action_succeeded"):
            return "liveness-action-executed"
        if evidence.get("action_attempted"):
            return "liveness-action-attempted"
    if kind == "liveness-conversion-observation":
        if evidence.get("conversion_ready"):
            return "liveness-impact-conversion-observed"
        if evidence.get("stuck_observed"):
            return "stuck-state-observed"
    if kind == "cross-chain-conversion-observation":
        if evidence.get("conversion_ready"):
            return "cross-chain-impact-conversion-observed"
        if evidence.get("acceptance_observed"):
            return "cross-chain-acceptance-observed"
    if kind == "cross-chain-observation":
        if evidence.get("replay_observed") or evidence.get("delta_observed"):
            return "cross-chain-acceptance-observed"
        if evidence.get("action_succeeded"):
            return "cross-chain-path-executed"
        if evidence.get("action_attempted"):
            return "cross-chain-path-attempted"
    if kind == "mev-conversion-observation":
        if evidence.get("conversion_ready"):
            return "ordering-extraction-conversion-observed"
        if evidence.get("ordering_observed"):
            return "ordering-delta-observed"
    if kind == "mev-observation":
        if evidence.get("ordering_observed"):
            return "ordering-delta-observed"
        if evidence.get("first_succeeded") or evidence.get("second_succeeded"):
            return "ordering-path-executed"
        if evidence.get("first_attempted") or evidence.get("second_attempted"):
            return "ordering-path-attempted"
    return "unknown"


def determine_proof_maturity(status: str, failure_stage: str, evidence: dict) -> str:
    if status == "verified":
        return "verified"
    if not evidence:
        if failure_stage in {"setup", "unknown"}:
            return "planned"
        if failure_stage in {"trigger", "sequence"}:
            return "path-executed"
        if failure_stage == "transition":
            return "state-transition-observed"
        if failure_stage == "assertion":
            return "assertion-grounded"
        return "planned"
    if state_reached_from_evidence(evidence, failure_stage).endswith("observed"):
        if failure_stage == "assertion":
            return "assertion-grounded"
        return "exploit-signal-observed"
    if any(evidence.get(flag) for flag in (
        "action_succeeded", "update_succeeded", "transfer_succeeded", "progress_observed",
        "action_succeeded", "first_succeeded", "second_succeeded", "read_succeeded"
    )):
        return "state-transition-observed"
    if any(evidence.get(flag) for flag in (
        "action_attempted", "transfer_attempted", "first_attempted", "second_attempted"
    )):
        return "path-executed"
    return "planned"


def evidence_confidence(status: str, evidence: dict, notes: list[str]) -> str:
    if status == "verified":
        return "high"
    if not evidence:
        return "low"
    observed = state_reached_from_evidence(evidence, "unknown")
    if observed.endswith("observed"):
        return "high"
    if any("compilation failed" in line.lower() for line in notes):
        return "low"
    return "medium"


def trace_summary(runtime: dict, evidence: dict, failure_stage: str, failed_node: str | None) -> dict:
    notes = runtime.get("notes", []) or []
    return {
        "state_reached": state_reached_from_evidence(evidence, failure_stage),
        "failed_node": failed_node,
        "signal_category": execution_signal_category(evidence),
        "evidence_flags": evidence_flags(evidence),
        "note_tail": notes[-5:],
    }


def normalize_execution_evidence(evidence: dict, status: str, failure_stage: str, failed_node: str | None, runtime: dict) -> dict:
    if not evidence:
        return {}
    return {
        "kind": evidence.get("kind"),
        "signal_category": execution_signal_category(evidence),
        "state_reached": state_reached_from_evidence(evidence, failure_stage),
        "evidence_flags": evidence_flags(evidence),
        "observed_deltas": evidence.get("observed_deltas", {}),
        "raw": evidence,
        "trace_summary": trace_summary(runtime, evidence, failure_stage, failed_node),
        "proof_maturity": determine_proof_maturity(status, failure_stage, evidence),
        "evidence_confidence": evidence_confidence(status, evidence, runtime.get("notes", []) or []),
    }


def mutation_recommendation(failure_stage: str, failed_node: str | None, step_index: int | None, evidence: dict) -> str:
    base = suggested_refinement(failure_stage, failed_node, step_index)
    state_reached = state_reached_from_evidence(evidence, failure_stage)
    if state_reached != "unknown":
        return f"{base} Preserve and deepen from reached state `{state_reached}`."
    return base


STAGE_DEPTH = {
    "unknown": 0,
    "setup": 1,
    "trigger": 2,
    "sequence": 3,
    "transition": 4,
    "assertion": 5,
    "verified": 6,
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", help="Path to proof-manifest.json emitted by generate_foundry_scaffolds.py.")
    parser.add_argument(
        "--results",
        help="Optional runtime results JSON. Expected shape: {\"results\": [{...}]} or {\"candidate-id\": {...}}.",
    )
    parser.add_argument(
        "--execute-foundry",
        action="store_true",
        help="Execute generated proof contracts with forge test when no external result is present.",
    )
    parser.add_argument(
        "--output",
        help="Path to write verification JSON. Defaults to <manifest-dir>/verification-report.json.",
    )
    return parser.parse_args()


def load_json(path: Path | None) -> dict:
    if path is None:
        return {}
    return json.loads(path.read_text())


def normalize_results(payload: dict) -> dict[str, dict]:
    if not payload:
        return {}
    if "results" in payload and isinstance(payload["results"], list):
        normalized = {}
        for item in payload["results"]:
            candidate_id = item.get("candidate_id")
            if candidate_id:
                normalized[candidate_id] = item
        return normalized
    return {key: value for key, value in payload.items() if isinstance(value, dict)}


def classify_result(entry: dict) -> tuple[str, list[str]]:
    status = str(entry.get("status", "")).strip().lower()
    blockers = entry.get("blocking_gaps", []) or []
    if status in PASS_STATES:
        return "verified", []
    if status in FAIL_STATES:
        return "rejected", blockers or ["runtime execution did not pass"]
    return "unverified", blockers or ["no runtime pass result supplied"]


def classify_failure_mode(proof: dict, runtime: dict, blockers: list[str]) -> str:
    evidence = parse_execution_evidence(runtime.get("notes", []) or [])
    if evidence.get("kind") == "accounting-conversion-observation" and evidence.get("conversion_ready"):
        return "execution"
    if evidence.get("kind") == "accounting-conversion-observation" and evidence.get("delta_observed"):
        return "economics"
    if evidence.get("kind") == "accounting-observation" and (evidence.get("delta_observed") or evidence.get("action_succeeded")):
        return "economics"
    if evidence.get("kind") == "oracle-conversion-observation" and evidence.get("conversion_ready"):
        return "execution"
    if evidence.get("kind") == "oracle-conversion-observation" and evidence.get("delta_observed"):
        return "economics"
    if evidence.get("kind") == "oracle-observation" and (evidence.get("delta_observed") or evidence.get("update_succeeded")):
        return "economics"
    if evidence.get("kind") == "token-conversion-observation" and evidence.get("conversion_ready"):
        return "execution"
    if evidence.get("kind") == "token-conversion-observation" and evidence.get("mismatch_observed"):
        return "execution"
    if evidence.get("kind") == "token-observation" and (evidence.get("delta_observed") or evidence.get("transfer_succeeded")):
        return "execution"
    if evidence.get("kind") == "liveness-conversion-observation" and evidence.get("conversion_ready"):
        return "execution"
    if evidence.get("kind") == "liveness-conversion-observation" and evidence.get("stuck_observed"):
        return "execution"
    if evidence.get("kind") == "liveness-observation" and (evidence.get("stuck_observed") or evidence.get("progress_observed") or evidence.get("action_succeeded")):
        return "execution"
    if evidence.get("kind") == "cross-chain-conversion-observation" and evidence.get("conversion_ready"):
        return "execution"
    if evidence.get("kind") == "cross-chain-conversion-observation" and evidence.get("acceptance_observed"):
        return "authority"
    if evidence.get("kind") == "cross-chain-observation" and (evidence.get("replay_observed") or evidence.get("delta_observed")):
        return "authority"
    if evidence.get("kind") == "cross-chain-observation" and evidence.get("action_succeeded"):
        return "execution"
    if evidence.get("kind") == "mev-conversion-observation" and evidence.get("conversion_ready"):
        return "execution"
    if evidence.get("kind") == "mev-conversion-observation" and evidence.get("ordering_observed"):
        return "sequencing"
    if evidence.get("kind") == "mev-observation" and evidence.get("ordering_observed"):
        return "sequencing"
    if evidence.get("kind") == "mev-observation" and (evidence.get("first_succeeded") or evidence.get("second_succeeded")):
        return "execution"
    text = " ".join(
        [
            proof.get("target_end_state", ""),
            proof.get("exploit_hypothesis", ""),
            proof.get("attacker_objective", ""),
            " ".join(proof.get("fronts", [])),
            " ".join(blockers),
            " ".join(runtime.get("notes", [])),
            str(runtime.get("status", "")),
        ]
    ).lower()
    if any(term in text for term in ("auth", "authority", "onlyowner", "govern", "admin", "role", "privilege")):
        return "authority"
    if any(term in text for term in ("setup", "state", "fork", "fixture", "precondition", "environment", "bind", "deploy")):
        return "setup"
    if any(term in text for term in ("sequence", "ordering", "timing", "window", "queue", "settlement", "step")):
        return "sequencing"
    if any(term in text for term in ("capital", "liquidity", "solvency", "accounting", "price", "oracle", "economic")):
        return "economics"
    if any(term in text for term in ("assert", "revert", "timeout", "execution", "runtime", "call")):
        return "execution"
    return "general"


def sequence_nodes(proof: dict) -> list[str]:
    plan = proof.get("proof_plan_state", {}) or {}
    return plan.get("sequence_nodes", []) or proof.get("transaction_sequence", [])


def assertion_nodes(proof: dict) -> list[str]:
    plan = proof.get("proof_plan_state", {}) or {}
    return plan.get("assertion_nodes", []) or proof.get("success_assertions", [])


def plan_nodes(proof: dict) -> list[str]:
    plan = proof.get("proof_plan_state", {}) or {}
    return plan.get("plan_nodes", []) or ["setup", "trigger", "transition", "assertion"]


def prior_progress_depth(proof: dict) -> int:
    history = ((proof.get("proof_plan_state", {}) or {}).get("failure_history", []) or [])
    prior = 0
    for entry in history:
        prior = max(prior, STAGE_DEPTH.get(entry.get("failure_stage") or "unknown", 0))
    return prior


def progress_assessment(proof: dict, status: str, failure_stage: str) -> dict:
    prior_depth = prior_progress_depth(proof)
    current_stage = "verified" if status == "verified" else (failure_stage or "unknown")
    current_depth = STAGE_DEPTH.get(current_stage, 0)
    delta = current_depth - prior_depth
    if status == "verified":
        classification = "deepened"
    elif delta > 0:
        classification = "deepened"
    elif delta == 0:
        classification = "lateral"
    else:
        classification = "regressed"
    return {
        "prior_depth": prior_depth,
        "current_depth": current_depth,
        "depth_delta": delta,
        "classification": classification,
    }


def suggested_refinement(stage: str, node: str | None, step_index: int | None) -> str:
    clean_node = (node or "").rstrip(". ")
    if stage == "setup":
        return f"Reconstruct setup and fixture state before retrying{f' around {clean_node}' if clean_node else ''}."
    if stage == "sequence":
        if step_index is not None and clean_node:
            return f"Refine sequence step {step_index}: {clean_node}."
        if clean_node:
            return f"Refine the sequence node: {clean_node}."
        return "Refine the transaction sequence before retrying."
    if stage == "trigger":
        return f"Refine trigger activation{f' around {clean_node}' if clean_node else ''} to cross the boundary cleanly."
    if stage == "transition":
        return f"Refine the state transition{f' around {clean_node}' if clean_node else ''} and its economic feasibility."
    if stage == "assertion":
        return f"Tighten the end-state assertion{f' around {clean_node}' if clean_node else ''} and verify the reached state."
    return "Refine the unresolved proof-plan node before retrying."


def classify_failure_stage(proof: dict, runtime: dict, blockers: list[str]) -> tuple[str, int | None, str | None]:
    notes = runtime.get("notes", []) or []
    evidence = parse_execution_evidence(notes)
    if evidence.get("kind") == "accounting-conversion-observation":
        if evidence.get("conversion_ready"):
            return "assertion", None, "observed-accounting-impact-conversion"
        if evidence.get("delta_observed"):
            return "transition", None, "accounting-conversion-path"
        return "sequence", 1, "accounting-conversion-path"
    if evidence.get("kind") == "accounting-observation":
        if not evidence.get("action_attempted"):
            return "setup", None, "accounting-harness"
        if evidence.get("delta_observed"):
            return "assertion", None, "observed-accounting-delta"
        if evidence.get("action_succeeded"):
            return "transition", None, "accounting-state-transition"
        return "sequence", 1, "accounting-call-path"
    if evidence.get("kind") == "oracle-conversion-observation":
        if evidence.get("conversion_ready"):
            return "assertion", None, "observed-oracle-impact-conversion"
        if evidence.get("delta_observed"):
            return "transition", None, "oracle-conversion-path"
        return "sequence", 1, "oracle-conversion-path"
    if evidence.get("kind") == "oracle-observation":
        if not evidence.get("read_succeeded"):
            return "setup", None, "oracle-read-path"
        if evidence.get("delta_observed"):
            return "assertion", None, "observed-oracle-delta"
        if evidence.get("update_succeeded"):
            return "transition", None, "oracle-update-path"
        return "sequence", 1, "oracle-call-path"
    if evidence.get("kind") == "token-conversion-observation":
        if evidence.get("conversion_ready"):
            return "assertion", None, "observed-token-impact-conversion"
        if evidence.get("mismatch_observed"):
            return "transition", None, "token-conversion-path"
        return "sequence", 1, "token-conversion-path"
    if evidence.get("kind") == "token-observation":
        if not evidence.get("transfer_attempted"):
            return "setup", None, "token-balance-read-path"
        if evidence.get("mismatch_observed"):
            return "assertion", None, "observed-token-mismatch"
        if evidence.get("delta_observed"):
            return "transition", None, "observed-token-delta"
        if evidence.get("transfer_succeeded"):
            return "transition", None, "token-transfer-path"
        return "sequence", 1, "token-call-path"
    if evidence.get("kind") == "liveness-observation":
        if not evidence.get("action_attempted"):
            return "setup", None, "liveness-read-path"
        if evidence.get("stuck_observed"):
            return "assertion", None, "observed-stuck-state"
        if evidence.get("progress_observed"):
            return "transition", None, "observed-progress-state"
        if evidence.get("action_succeeded"):
            return "transition", None, "liveness-action-path"
        return "sequence", 1, "liveness-call-path"
    if evidence.get("kind") == "liveness-conversion-observation":
        if evidence.get("conversion_ready"):
            return "assertion", None, "observed-liveness-impact-conversion"
        if evidence.get("stuck_observed"):
            return "transition", None, "liveness-conversion-path"
        return "sequence", 1, "liveness-conversion-path"
    if evidence.get("kind") == "cross-chain-conversion-observation":
        if evidence.get("conversion_ready"):
            return "assertion", None, "observed-cross-chain-impact-conversion"
        if evidence.get("acceptance_observed"):
            return "transition", None, "cross-chain-conversion-path"
        return "sequence", 1, "cross-chain-conversion-path"
    if evidence.get("kind") == "cross-chain-observation":
        if not evidence.get("action_attempted"):
            return "setup", None, "cross-chain-read-path"
        if evidence.get("replay_observed") or evidence.get("delta_observed"):
            return "assertion", None, "observed-cross-chain-message-acceptance"
        if evidence.get("action_succeeded"):
            return "transition", None, "cross-chain-message-path"
        return "sequence", 1, "cross-chain-call-path"
    if evidence.get("kind") == "mev-conversion-observation":
        if evidence.get("conversion_ready"):
            return "assertion", None, "observed-ordering-extraction-conversion"
        if evidence.get("ordering_observed"):
            return "transition", None, "ordering-conversion-path"
        return "sequence", 1, "mev-conversion-path"
    if evidence.get("kind") == "mev-observation":
        if not evidence.get("read_succeeded"):
            return "setup", None, "mev-read-path"
        if evidence.get("ordering_observed"):
            return "assertion", None, "observed-ordering-delta"
        if evidence.get("first_succeeded") or evidence.get("second_succeeded"):
            return "transition", None, "mev-sequence-path"
        return "sequence", 1, "mev-call-path"
    joined = " ".join(notes + blockers).lower()
    sequence = sequence_nodes(proof)
    assertions = assertion_nodes(proof)
    plans = plan_nodes(proof)
    for idx, step in enumerate(sequence, start=1):
        marker = f"_step{idx}"
        if marker.lower() in joined:
            return "sequence", idx, step
        if step and step.lower() in joined:
            return "sequence", idx, step
    for assertion in assertions:
        if assertion and assertion.lower() in joined:
            return "assertion", None, assertion
    if any("assertion placeholder" in line.lower() for line in notes):
        return "assertion", None, assertions[0] if assertions else "assertion-placeholder"
    if any("proof scaffold remains a placeholder" in blocker.lower() for blocker in blockers):
        return "sequence", 1, sequence[0] if sequence else "_step1"
    if any(term in joined for term in ("setup", "fixture", "deploy", "constructor", "bind", "fork", "environment")):
        return "setup", None, "setup"
    if any(term in joined for term in ("trigger", "onlyowner", "admin", "role", "governance", "privilege")):
        return "trigger", None, "trigger"
    if any(term in joined for term in ("capital", "liquidity", "pricing", "oracle", "solvency", "timing", "settlement")):
        return "transition", None, "transition"
    mode = classify_failure_mode(proof, runtime, blockers)
    mapping = {
        "setup": ("setup", None, "setup" if "setup" in plans else None),
        "sequencing": ("sequence", None, sequence[0] if sequence else None),
        "authority": ("trigger", None, "trigger" if "trigger" in plans else None),
        "economics": ("transition", None, "transition" if "transition" in plans else None),
        "execution": ("assertion", None, assertions[0] if assertions else None),
    }
    return mapping.get(mode, ("unknown", None, None))


def is_placeholder_failure(notes: list[str]) -> bool:
    lowered = " ".join(notes).lower()
    return any(marker in lowered for marker in PLACEHOLDER_MARKERS)


def execute_foundry_for_proof(proof: dict, manifest: dict) -> dict:
    forge = shutil.which("forge")
    if not forge:
        return {
            "candidate_id": proof["candidate_id"],
            "status": "unverified",
            "blocking_gaps": ["forge executable not found"],
            "notes": ["direct Foundry execution was requested but forge is unavailable"],
        }

    project_root = Path(manifest.get("project_root", Path(proof.get("project_root", ".")))).resolve()
    command = [forge, "test", "--root", str(project_root), "--match-contract", proof["test_contract"], "-vv"]
    completed = subprocess.run(command, capture_output=True, text=True)
    combined = ((completed.stdout or "") + "\n" + (completed.stderr or "")).strip()
    notes = [line.strip() for line in combined.splitlines() if line.strip()][-20:]

    if completed.returncode == 0:
        return {
            "candidate_id": proof["candidate_id"],
            "status": "passed",
            "verifier": "forge-test",
            "artifact_path": proof.get("test_file", ""),
            "notes": ["direct Foundry execution passed"],
        }

    if is_placeholder_failure(notes):
        return {
            "candidate_id": proof["candidate_id"],
            "status": "unverified",
            "verifier": "forge-test",
            "artifact_path": proof.get("test_file", ""),
            "blocking_gaps": ["proof scaffold remains a placeholder"],
            "notes": notes or ["generated proof scaffold still contains the placeholder assertion"],
        }

    blocker = "forge test execution failed"
    if any("assert" in line.lower() for line in notes):
        blocker = "proof assertions did not hold during execution"
    elif any("revert" in line.lower() for line in notes):
        blocker = "exploit path reverted during execution"
    return {
        "candidate_id": proof["candidate_id"],
        "status": "failed",
        "verifier": "forge-test",
        "artifact_path": proof.get("test_file", ""),
        "blocking_gaps": [blocker],
        "notes": notes or ["forge test returned non-zero exit status"],
    }


def summarize_verification(proof: dict, runtime: dict | None) -> tuple[dict | None, dict | None, dict | None]:
    runtime = runtime or {}
    status, blockers = classify_result(runtime)
    test_file = proof.get("test_file", "")
    artifact_path = runtime.get("artifact_path") or test_file
    failure_stage, failed_step_index, failed_node = classify_failure_stage(proof, runtime, blockers)

    raw_evidence = parse_execution_evidence(runtime.get("notes", []) or [])
    execution_evidence = normalize_execution_evidence(raw_evidence, status, failure_stage, failed_node, runtime)
    proof_maturity = determine_proof_maturity(status, failure_stage, raw_evidence)
    progress = progress_assessment(proof, status, failure_stage)
    trace = trace_summary(runtime, raw_evidence, failure_stage, failed_node)
    verified = None
    submission = None
    rejected = None

    if status == "verified":
        verified = {
            "candidate_id": proof["candidate_id"],
            "candidate_variant": proof.get("proof_plan_state", {}).get("variant", "primary"),
            "verifier": runtime.get("verifier", "local-runtime"),
            "status": "verified",
            "artifact_path": artifact_path,
            "progress": progress,
            "proof_maturity": proof_maturity,
            "evidence_confidence": evidence_confidence(status, raw_evidence, runtime.get("notes", []) or []),
            "execution_evidence": execution_evidence,
            "trace_summary": trace,
            "evidence": {
                "test_file": test_file,
                "proof_summary": proof.get("target_end_state", ""),
                "success_assertions": proof.get("success_assertions", []),
            },
        }
        submission = {
            "verified_proof_id": proof["candidate_id"],
            "impact_statement": proof.get("target_end_state", ""),
            "affected_invariants": proof.get("affected_invariants", []),
            "reproduction_summary": f"Run {test_file} and confirm the recorded success assertions.",
            "progress": progress,
            "proof_maturity": proof_maturity,
            "evidence_confidence": evidence_confidence(status, raw_evidence, runtime.get("notes", []) or []),
            "execution_evidence": execution_evidence,
            "trace_summary": trace,
        }
    elif status in {"rejected", "unverified"}:
        recommended_refinement = mutation_recommendation(failure_stage, failed_node, failed_step_index, raw_evidence)
        rejected = {
            "candidate_id": proof["candidate_id"],
            "status": status,
            "failure_mode": classify_failure_mode(proof, runtime, blockers),
            "failure_stage": failure_stage,
            "failed_step_index": failed_step_index,
            "failed_node": failed_node,
            "artifact_path": artifact_path,
            "blocking_gaps": blockers,
            "notes": runtime.get("notes", []) or ["proof scaffold exists but no passing runtime result was supplied"],
            "recommended_refinement": recommended_refinement,
            "candidate_variant": proof.get("proof_plan_state", {}).get("variant", "primary"),
            "progress": progress,
            "proof_maturity": proof_maturity,
            "evidence_confidence": evidence_confidence(status, raw_evidence, runtime.get("notes", []) or []),
            "execution_evidence": execution_evidence,
            "trace_summary": trace,
        }

    return verified, rejected, submission


def verify_manifest(manifest: dict, runtime_results: dict[str, dict], execute_foundry: bool) -> dict:
    verified_proofs = []
    rejected_proofs = []
    submission_queue = []

    for proof in manifest.get("proofs", []):
        runtime = runtime_results.get(proof["candidate_id"])
        if runtime is None and execute_foundry:
            runtime = execute_foundry_for_proof(proof, manifest)
        verified, rejected, submission = summarize_verification(proof, runtime)
        if verified:
            verified_proofs.append(verified)
        if rejected:
            rejected_proofs.append(rejected)
        if submission:
            submission_queue.append(submission)

    return {
        "generated_from": manifest.get("generated_from", {}),
        "verified_count": len(verified_proofs),
        "rejected_count": len(rejected_proofs),
        "verified_proofs": verified_proofs,
        "rejected_proofs": rejected_proofs,
        "submission_queue": submission_queue,
    }


def main() -> None:
    args = parse_args()
    manifest_path = Path(args.manifest).resolve()
    results_path = Path(args.results).resolve() if args.results else None
    output = Path(args.output).resolve() if args.output else manifest_path.with_name("verification-report.json")

    manifest = load_json(manifest_path)
    runtime_results = normalize_results(load_json(results_path))
    write_json(output, verify_manifest(manifest, runtime_results, args.execute_foundry))
    print(output)


if __name__ == "__main__":
    main()
