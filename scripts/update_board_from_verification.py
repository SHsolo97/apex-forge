#!/usr/bin/env python3
"""Merge verification outcomes back into the board to preserve proof pressure."""

from __future__ import annotations

import argparse
import copy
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

PROGRESS_SIGNAL = {
    "deepened": "progress-deepened",
    "lateral": "progress-lateral-churn",
    "regressed": "progress-regressed",
}


VARIANT_BY_STAGE = {
    "setup": "setup-deepening",
    "sequence": "sequence-deepening",
    "trigger": "trigger-deepening",
    "transition": "transition-deepening",
    "assertion": "assertion-deepening",
    "unknown": "general-deepening",
}


STATE_REACHED_VARIANTS = {
    "accounting-delta-observed": "accounting-assertion-deepening",
    "accounting-impact-conversion-observed": "accounting-impact-conversion-deepening",
    "accounting-path-executed": "accounting-transition-deepening",
    "oracle-delta-observed": "oracle-assertion-deepening",
    "oracle-impact-conversion-observed": "oracle-impact-conversion-deepening",
    "oracle-update-executed": "oracle-update-deepening",
    "token-mismatch-observed": "token-mismatch-deepening",
    "token-impact-conversion-observed": "token-impact-conversion-deepening",
    "token-delta-observed": "token-delta-deepening",
    "progress-delta-observed": "liveness-progress-deepening",
    "stuck-state-observed": "liveness-stuck-state-deepening",
    "liveness-impact-conversion-observed": "liveness-impact-conversion-deepening",
    "cross-chain-acceptance-observed": "cross-chain-acceptance-impact-deepening",
    "cross-chain-impact-conversion-observed": "cross-chain-impact-conversion-deepening",
    "cross-chain-path-executed": "cross-chain-path-deepening",
    "ordering-delta-observed": "ordering-assertion-deepening",
    "ordering-extraction-conversion-observed": "ordering-impact-conversion-deepening",
    "ordering-path-executed": "ordering-path-deepening",
}


def rejection_evidence_bundle(rejection: dict) -> dict:
    evidence = rejection.get("execution_evidence", {}) or {}
    if isinstance(evidence, dict) and evidence.get("raw"):
        return evidence
    raw = evidence if isinstance(evidence, dict) else {}
    return {
        "raw": raw,
        "state_reached": (rejection.get("trace_summary") or {}).get("state_reached"),
        "proof_maturity": rejection.get("proof_maturity"),
        "evidence_confidence": rejection.get("evidence_confidence"),
    }


def evidence_native_variant(rejection: dict) -> str:
    evidence = rejection_evidence_bundle(rejection)
    state_reached = evidence.get("state_reached")
    if state_reached in STATE_REACHED_VARIANTS:
        return STATE_REACHED_VARIANTS[state_reached]
    failed_node = rejection.get("failed_node") or ""
    if failed_node == "observed-ordering-delta":
        return "ordering-assertion-deepening"
    if failed_node == "observed-cross-chain-message-acceptance":
        return "cross-chain-acceptance-impact-deepening"
    if failed_node == "observed-token-mismatch":
        return "token-mismatch-deepening"
    if failed_node == "observed-stuck-state":
        return "liveness-stuck-state-deepening"
    if failed_node == "observed-oracle-delta":
        return "oracle-assertion-deepening"
    if failed_node == "observed-accounting-delta":
        return "accounting-assertion-deepening"
    return VARIANT_BY_STAGE.get(rejection.get("failure_stage") or "unknown", "general-deepening")


def sibling_variant_specs(rejection: dict) -> list[dict]:
    evidence = rejection_evidence_bundle(rejection)
    state_reached = evidence.get("state_reached")
    failed_node = rejection.get("failed_node") or ""
    if state_reached == "ordering-delta-observed" or failed_node == "observed-ordering-delta":
        return [{
            "variant": "ordering-extraction-deepening",
            "title_suffix": "Ordering Extraction Focus",
            "exploit_hypothesis": "The observed ordering-sensitive delta can likely be converted into a concrete extraction or user-loss branch by replaying the stronger order under extraction conditions.",
            "attacker_objective": "Convert the observed ordering delta into a concrete extraction or user-loss outcome.",
            "target_end_state": "A reordered execution path yields a concrete extraction or user-loss end-state, not merely a shifted intermediate quote.",
            "setup_requirement": "Convert the observed ordering delta into a concrete extraction or user-loss path.",
            "assertion_target": "Prove a concrete extraction or user-loss end-state from the observed ordering delta.",
            "pressure_signal": "sibling-ordering-extraction",
        }]
    if state_reached == "cross-chain-acceptance-observed" or failed_node == "observed-cross-chain-message-acceptance":
        return [{
            "variant": "cross-chain-impact-deepening",
            "title_suffix": "Cross-Chain Impact Focus",
            "exploit_hypothesis": "The observed cross-chain message acceptance can likely be converted into downstream asset movement, accounting distortion, or control impact.",
            "attacker_objective": "Turn the observed cross-chain acceptance into concrete downstream impact.",
            "target_end_state": "A forged or replay-like cross-chain message causes measurable downstream asset, accounting, or control impact.",
            "setup_requirement": "Convert the observed cross-chain acceptance into measurable downstream asset or control impact.",
            "assertion_target": "Prove downstream asset, accounting, or control impact from the observed cross-chain acceptance.",
            "pressure_signal": "sibling-cross-chain-impact",
        }]
    if state_reached == "token-mismatch-observed" or failed_node == "observed-token-mismatch":
        return [{
            "variant": "token-accounting-impact-deepening",
            "title_suffix": "Token Impact Focus",
            "exploit_hypothesis": "The observed hostile-token mismatch can likely be converted into an accounting, share-price, or solvency failure under the right integration path.",
            "attacker_objective": "Turn the observed hostile-token mismatch into concrete accounting or solvency impact.",
            "target_end_state": "A hostile-token semantic mismatch produces measurable accounting or solvency impact, not just an intermediate balance mismatch.",
            "setup_requirement": "Convert the observed hostile-token mismatch into measurable accounting or solvency impact.",
            "assertion_target": "Prove accounting or solvency impact from the observed hostile-token mismatch.",
            "pressure_signal": "sibling-token-impact",
        }]
    if state_reached == "oracle-delta-observed" or failed_node == "observed-oracle-delta":
        return [{
            "variant": "oracle-impact-deepening",
            "title_suffix": "Oracle Impact Focus",
            "exploit_hypothesis": "The observed oracle delta can likely be converted into liquidation, pricing, or accounting impact by driving the dependent protocol path to its end-state.",
            "attacker_objective": "Turn the observed oracle delta into liquidation, pricing, or accounting impact.",
            "target_end_state": "An observed oracle shift produces measurable liquidation, pricing, or accounting impact in the dependent path.",
            "setup_requirement": "Convert the observed oracle delta into liquidation, pricing, or accounting impact.",
            "assertion_target": "Prove liquidation, pricing, or accounting impact from the observed oracle delta.",
            "pressure_signal": "sibling-oracle-impact",
        }]
    if state_reached == "accounting-delta-observed" or failed_node == "observed-accounting-delta":
        return [{
            "variant": "accounting-impact-deepening",
            "title_suffix": "Accounting Impact Focus",
            "exploit_hypothesis": "The observed accounting delta can likely be hardened into a durable invariant break or extraction path by pressing the value-conversion end-state.",
            "attacker_objective": "Convert the observed accounting delta into a durable invariant break or extraction path.",
            "target_end_state": "An observed accounting delta becomes a durable invariant break or concrete extraction path.",
            "setup_requirement": "Convert the observed accounting delta into a durable invariant break or extraction path.",
            "assertion_target": "Prove invariant break or extraction impact from the observed accounting delta.",
            "pressure_signal": "sibling-accounting-impact",
        }]
    if state_reached == "stuck-state-observed" or failed_node == "observed-stuck-state":
        return [{
            "variant": "liveness-impact-deepening",
            "title_suffix": "Liveness Impact Focus",
            "exploit_hypothesis": "The observed stuck-state can likely be converted into durable denial, griefing, or user-loss impact by pressing the stalled lifecycle branch to its final effect.",
            "attacker_objective": "Convert the observed stuck-state into durable denial, griefing, or user-loss impact.",
            "target_end_state": "An observed stuck-state produces durable denial, griefing, or user-loss impact rather than only a transient stall.",
            "setup_requirement": "Convert the observed stuck-state into durable user-loss, denial, or griefing impact.",
            "assertion_target": "Prove durable user-loss or griefing impact from the observed stuck-state.",
            "pressure_signal": "sibling-liveness-impact",
        }]
    return []


def contradiction_for_rejection(rejection: dict) -> tuple[str, str]:
    failure_mode = rejection.get("failure_mode", "general")
    candidate_id = rejection["candidate_id"]
    evidence = rejection_evidence_bundle(rejection)
    state_reached = evidence.get("state_reached") or ((rejection.get("trace_summary") or {}).get("state_reached"))
    failed_node = rejection.get("failed_node") or ""

    if state_reached == "ordering-extraction-conversion-observed" or failed_node == "observed-ordering-extraction-conversion":
        return (
            f"contr-proof-ordering-conversion-{candidate_id}",
            f"Proof attempt for {candidate_id} converted an ordering delta into a stronger extraction-oriented conversion signal that still needs final exploit proof.",
        )
    if state_reached == "ordering-delta-observed" or failed_node == "observed-ordering-delta":
        return (
            f"contr-proof-ordering-delta-{candidate_id}",
            f"Proof attempt for {candidate_id} observed an ordering-sensitive state delta that is not yet converted into a concrete extraction or user-loss proof.",
        )
    if state_reached == "accounting-impact-conversion-observed" or failed_node == "observed-accounting-impact-conversion":
        return (
            f"contr-proof-accounting-conversion-{candidate_id}",
            f"Proof attempt for {candidate_id} converted an accounting delta into a stronger invariant-break or extraction conversion signal that still needs final exploit proof.",
        )
    if state_reached == "token-impact-conversion-observed" or failed_node == "observed-token-impact-conversion":
        return (
            f"contr-proof-token-conversion-{candidate_id}",
            f"Proof attempt for {candidate_id} converted a hostile-token mismatch into a stronger accounting or solvency conversion signal that still needs final exploit proof.",
        )
    if state_reached == "oracle-impact-conversion-observed" or failed_node == "observed-oracle-impact-conversion":
        return (
            f"contr-proof-oracle-conversion-{candidate_id}",
            f"Proof attempt for {candidate_id} converted an oracle delta into a stronger liquidation, pricing, or accounting conversion signal that still needs final exploit proof.",
        )
    if state_reached == "cross-chain-impact-conversion-observed" or failed_node == "observed-cross-chain-impact-conversion":
        return (
            f"contr-proof-cross-chain-conversion-{candidate_id}",
            f"Proof attempt for {candidate_id} converted cross-chain acceptance into a stronger downstream impact signal that still needs final exploit proof.",
        )
    if state_reached == "cross-chain-acceptance-observed" or failed_node == "observed-cross-chain-message-acceptance":
        return (
            f"contr-proof-cross-chain-acceptance-{candidate_id}",
            f"Proof attempt for {candidate_id} observed unauthorized or replay-like cross-chain message acceptance without yet proving downstream impact.",
        )
    if state_reached == "token-mismatch-observed" or failed_node == "observed-token-mismatch":
        return (
            f"contr-proof-token-mismatch-{candidate_id}",
            f"Proof attempt for {candidate_id} observed a hostile token semantic mismatch that is not yet tied to a final invariant break.",
        )
    if state_reached == "token-delta-observed" or failed_node == "observed-token-delta":
        return (
            f"contr-proof-token-delta-{candidate_id}",
            f"Proof attempt for {candidate_id} observed a token balance delta that still needs to be converted into exploit impact.",
        )
    if state_reached == "oracle-delta-observed" or failed_node == "observed-oracle-delta":
        return (
            f"contr-proof-oracle-delta-{candidate_id}",
            f"Proof attempt for {candidate_id} observed an oracle or pricing delta that is not yet tied to liquidation, accounting, or settlement impact.",
        )
    if state_reached == "accounting-delta-observed" or failed_node == "observed-accounting-delta":
        return (
            f"contr-proof-accounting-delta-{candidate_id}",
            f"Proof attempt for {candidate_id} observed an accounting delta that still needs to be hardened into a concrete exploit assertion.",
        )
    if state_reached == "stuck-state-observed" or failed_node == "observed-stuck-state":
        return (
            f"contr-proof-liveness-stuck-{candidate_id}",
            f"Proof attempt for {candidate_id} observed a stuck or griefable liveness state that is not yet tied to durable user impact.",
        )
    if state_reached == "liveness-impact-conversion-observed" or failed_node == "observed-liveness-impact-conversion":
        return (
            f"contr-proof-liveness-conversion-{candidate_id}",
            f"Proof attempt for {candidate_id} converted a stuck or griefable liveness state into a stronger durable-impact conversion signal that still needs final exploit proof.",
        )
    if state_reached == "progress-delta-observed" or failed_node == "observed-progress-state":
        return (
            f"contr-proof-liveness-progress-{candidate_id}",
            f"Proof attempt for {candidate_id} observed a liveness progress delta whose exploit significance still needs to be established.",
        )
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


def failure_history_entry(rejection: dict) -> dict:
    return {
        "status": rejection.get("status"),
        "failure_mode": rejection.get("failure_mode"),
        "failure_stage": rejection.get("failure_stage"),
        "failed_step_index": rejection.get("failed_step_index"),
        "failed_node": rejection.get("failed_node"),
        "blocking_gaps": rejection.get("blocking_gaps", []),
        "recommended_refinement": rejection.get("recommended_refinement"),
        "candidate_variant": rejection.get("candidate_variant", "primary"),
        "progress": rejection.get("progress", {}),
        "proof_maturity": rejection.get("proof_maturity"),
        "evidence_confidence": rejection.get("evidence_confidence"),
        "trace_summary": rejection.get("trace_summary", {}),
        "execution_evidence": rejection.get("execution_evidence", {}),
    }


def mutated_lineage(candidate: dict, rejection: dict, variant: str) -> dict:
    lineage = copy.deepcopy(candidate.get("candidate_lineage", {}))
    lineage.setdefault("root_candidate", lineage.get("root_candidate") or candidate.get("id"))
    lineage.setdefault("lineage", []).append({
        "from_candidate": candidate.get("id"),
        "from_variant": rejection.get("candidate_variant", lineage.get("variant", "primary")),
        "to_variant": variant,
        "failure_stage": rejection.get("failure_stage") or "unknown",
        "failed_node": rejection.get("failed_node"),
    })
    lineage["variant"] = variant
    lineage["parent_candidate"] = candidate.get("id")
    return lineage


def apply_refinement(candidate: dict, rejection: dict, *, variant: str, branch_mode: bool) -> dict:
    updated = copy.deepcopy(candidate)
    failure_entry = failure_history_entry(rejection)
    updated.setdefault("attempt_history", []).append(failure_entry)
    blockers = rejection.get("blocking_gaps", updated.get("open_blockers", []))
    updated["open_blockers"] = sorted(set(blockers))
    updated["resolved_blockers"] = sorted(set(updated.get("resolved_blockers", [])) - set(updated["open_blockers"]))
    updated["blocker_assumptions"] = list(updated["open_blockers"])
    updated["candidate_lineage"] = mutated_lineage(updated, rejection, variant)

    proof_contradiction_id, _ = contradiction_for_rejection(rejection)
    updated.setdefault("supporting_contradictions", []).append(proof_contradiction_id)
    updated["supporting_contradictions"] = sorted(set(updated.get("supporting_contradictions", [])))

    proof_plan = copy.deepcopy(updated.get("proof_plan_state", {}))
    proof_plan["variant"] = variant
    proof_plan["proof_maturity"] = rejection.get("proof_maturity")
    proof_plan["evidence_confidence"] = rejection.get("evidence_confidence")
    proof_plan["last_failure_stage"] = rejection.get("failure_stage") or "unknown"
    proof_plan["last_failed_node"] = rejection.get("failed_node")
    proof_plan.setdefault("failure_history", []).append(failure_entry)
    if rejection.get("failed_node"):
        proof_plan["blocked_nodes"] = sorted(set(proof_plan.get("blocked_nodes", []) + [rejection["failed_node"]]))
    if rejection.get("failed_step_index") is not None:
        proof_plan["last_failed_step_index"] = rejection["failed_step_index"]
    updated["proof_plan_state"] = proof_plan
    if rejection.get("trace_summary"):
        updated["last_trace_summary"] = rejection.get("trace_summary", {})

    refinement = rejection.get("recommended_refinement")
    if refinement:
        updated.setdefault("setup_requirements", []).append(refinement)
        updated.setdefault("falsification_conditions", []).append(f"Falsify if refinement fails again: {refinement}")

    stage = rejection.get("failure_stage") or "unknown"
    evidence_bundle = rejection_evidence_bundle(rejection)
    evidence = evidence_bundle.get("raw", evidence_bundle) if isinstance(evidence_bundle, dict) else {}
    if stage == "setup":
        updated.setdefault("setup_requirements", []).append("Deepen environment and fixture reconstruction before retrying.")
    elif stage == "sequence":
        updated.setdefault("state_transition_targets", []).append("sequence-reconstruction")
    elif stage == "trigger":
        updated.setdefault("state_transition_targets", []).append("trigger-boundary-bypass")
    elif stage == "transition":
        updated.setdefault("state_transition_targets", []).append("transition-feasibility-check")
    elif stage == "assertion":
        updated.setdefault("assertion_targets", []).append("tighten end-state assertion around the reached state")

    if evidence.get("kind") == "accounting-conversion-observation":
        updated.setdefault("observed_evidence", []).append(evidence)
        if evidence.get("delta_observed"):
            updated.setdefault("state_transition_targets", []).append("observed-accounting-conversion-path")
            updated.setdefault("pressure_signals", []).append("observed-accounting-conversion")
        if evidence.get("conversion_ready"):
            updated.setdefault("assertion_targets", []).append("prove exploitability from observed accounting conversion signal")
            updated.setdefault("pressure_signals", []).append("observed-accounting-impact-conversion")
            updated.setdefault("pressure_signals", []).append("variant-accounting-conversion")
        else:
            updated.setdefault("setup_requirements", []).append("convert the accounting conversion signal into a durable invariant break or extraction proof")
    elif evidence.get("kind") == "accounting-observation":
        updated.setdefault("observed_evidence", []).append(evidence)
        if evidence.get("action_succeeded"):
            updated.setdefault("state_transition_targets", []).append("observed-accounting-state-delta")
            updated.setdefault("pressure_signals", []).append("observed-live-state-transition")
        updated.setdefault("pressure_signals", []).append("variant-accounting-transition")
        if evidence.get("delta_observed"):
            updated.setdefault("assertion_targets", []).append("prove exploitability from observed accounting delta")
            updated.setdefault("pressure_signals", []).append("observed-accounting-delta")
            updated.setdefault("pressure_signals", []).append("variant-accounting-assertion")
        else:
            updated.setdefault("setup_requirements", []).append("convert observed call path into measurable accounting delta")
    elif evidence.get("kind") == "oracle-conversion-observation":
        updated.setdefault("observed_evidence", []).append(evidence)
        if evidence.get("delta_observed"):
            updated.setdefault("state_transition_targets", []).append("observed-oracle-conversion-path")
            updated.setdefault("pressure_signals", []).append("observed-oracle-conversion")
        if evidence.get("conversion_ready"):
            updated.setdefault("assertion_targets", []).append("prove exploitability from observed oracle conversion signal")
            updated.setdefault("pressure_signals", []).append("observed-oracle-impact-conversion")
            updated.setdefault("pressure_signals", []).append("variant-oracle-conversion")
        else:
            updated.setdefault("setup_requirements", []).append("convert the oracle conversion signal into liquidation, pricing, or accounting proof")
    elif evidence.get("kind") == "oracle-observation":
        updated.setdefault("observed_evidence", []).append(evidence)
        if evidence.get("update_succeeded"):
            updated.setdefault("state_transition_targets", []).append("observed-oracle-update-path")
            updated.setdefault("pressure_signals", []).append("observed-oracle-update")
            updated.setdefault("pressure_signals", []).append("variant-oracle-update")
        if evidence.get("delta_observed"):
            updated.setdefault("assertion_targets", []).append("prove exploitability from observed oracle delta")
            updated.setdefault("pressure_signals", []).append("observed-oracle-delta")
            updated.setdefault("pressure_signals", []).append("variant-oracle-assertion")
        else:
            updated.setdefault("setup_requirements", []).append("convert observed oracle path into measurable downstream impact")
    elif evidence.get("kind") == "token-conversion-observation":
        updated.setdefault("observed_evidence", []).append(evidence)
        if evidence.get("mismatch_observed"):
            updated.setdefault("state_transition_targets", []).append("observed-token-conversion-path")
            updated.setdefault("pressure_signals", []).append("observed-token-conversion")
        if evidence.get("conversion_ready"):
            updated.setdefault("assertion_targets", []).append("prove exploitability from observed token conversion signal")
            updated.setdefault("pressure_signals", []).append("observed-token-impact-conversion")
            updated.setdefault("pressure_signals", []).append("variant-token-conversion")
        else:
            updated.setdefault("setup_requirements", []).append("convert the token conversion signal into concrete accounting or solvency proof")
    elif evidence.get("kind") == "token-observation":
        updated.setdefault("observed_evidence", []).append(evidence)
        if evidence.get("transfer_succeeded"):
            updated.setdefault("state_transition_targets", []).append("observed-token-transfer-path")
            updated.setdefault("pressure_signals", []).append("observed-token-transfer")
        if evidence.get("mismatch_observed"):
            updated.setdefault("assertion_targets", []).append("prove exploitability from observed token semantic mismatch")
            updated.setdefault("pressure_signals", []).append("observed-token-mismatch")
            updated.setdefault("pressure_signals", []).append("variant-token-mismatch")
        elif evidence.get("delta_observed"):
            updated.setdefault("assertion_targets", []).append("prove exploitability from observed token balance delta")
            updated.setdefault("pressure_signals", []).append("observed-token-delta")
            updated.setdefault("pressure_signals", []).append("variant-token-delta")
        else:
            updated.setdefault("setup_requirements", []).append("convert observed token path into measurable accounting or control impact")
    elif evidence.get("kind") == "liveness-observation":
        updated.setdefault("observed_evidence", []).append(evidence)
        if evidence.get("action_succeeded"):
            updated.setdefault("state_transition_targets", []).append("observed-liveness-action-path")
            updated.setdefault("pressure_signals", []).append("observed-liveness-action")
        if evidence.get("stuck_observed"):
            updated.setdefault("assertion_targets", []).append("prove exploitability from observed stuck-state")
            updated.setdefault("pressure_signals", []).append("observed-stuck-state")
            updated.setdefault("pressure_signals", []).append("variant-liveness-stuck")
        elif evidence.get("progress_observed"):
            updated.setdefault("assertion_targets", []).append("prove exploitability from observed liveness progress delta")
            updated.setdefault("pressure_signals", []).append("observed-progress-state")
            updated.setdefault("pressure_signals", []).append("variant-liveness-progress")
        else:
            updated.setdefault("setup_requirements", []).append("convert observed liveness path into measurable stuck-state impact")
    elif evidence.get("kind") == "liveness-conversion-observation":
        updated.setdefault("observed_evidence", []).append(evidence)
        if evidence.get("stuck_observed"):
            updated.setdefault("state_transition_targets", []).append("observed-liveness-conversion-path")
            updated.setdefault("pressure_signals", []).append("observed-liveness-conversion")
        if evidence.get("conversion_ready"):
            updated.setdefault("assertion_targets", []).append("prove durable denial, griefing, or user-loss from the observed liveness conversion signal")
            updated.setdefault("pressure_signals", []).append("observed-liveness-impact-conversion")
            updated.setdefault("pressure_signals", []).append("variant-liveness-conversion")
        else:
            updated.setdefault("setup_requirements", []).append("convert the liveness conversion signal into durable denial, griefing, or user-loss proof")
    elif evidence.get("kind") == "cross-chain-conversion-observation":
        updated.setdefault("observed_evidence", []).append(evidence)
        if evidence.get("acceptance_observed"):
            updated.setdefault("state_transition_targets", []).append("observed-cross-chain-conversion-path")
            updated.setdefault("pressure_signals", []).append("observed-cross-chain-conversion")
        if evidence.get("conversion_ready"):
            updated.setdefault("assertion_targets", []).append("prove exploitability from observed cross-chain conversion signal")
            updated.setdefault("pressure_signals", []).append("observed-cross-chain-impact-conversion")
            updated.setdefault("pressure_signals", []).append("variant-cross-chain-conversion")
        else:
            updated.setdefault("setup_requirements", []).append("convert the cross-chain conversion signal into concrete downstream impact proof")
    elif evidence.get("kind") == "cross-chain-observation":
        updated.setdefault("observed_evidence", []).append(evidence)
        if evidence.get("action_succeeded"):
            updated.setdefault("state_transition_targets", []).append("observed-cross-chain-message-path")
            updated.setdefault("pressure_signals", []).append("observed-cross-chain-message")
        if evidence.get("replay_observed") or evidence.get("delta_observed"):
            updated.setdefault("assertion_targets", []).append("prove exploitability from observed cross-chain message acceptance")
            updated.setdefault("pressure_signals", []).append("observed-cross-chain-acceptance")
            updated.setdefault("pressure_signals", []).append("variant-cross-chain-acceptance")
        else:
            updated.setdefault("setup_requirements", []).append("convert observed cross-chain path into measurable unauthorized state impact")
    elif evidence.get("kind") == "mev-conversion-observation":
        updated.setdefault("observed_evidence", []).append(evidence)
        if evidence.get("ordering_observed"):
            updated.setdefault("state_transition_targets", []).append("observed-mev-conversion-path")
            updated.setdefault("pressure_signals", []).append("observed-mev-conversion")
        if evidence.get("conversion_ready"):
            updated.setdefault("assertion_targets", []).append("prove exploitability from observed ordering conversion signal")
            updated.setdefault("pressure_signals", []).append("observed-ordering-conversion")
            updated.setdefault("pressure_signals", []).append("variant-ordering-conversion")
        else:
            updated.setdefault("setup_requirements", []).append("convert the ordering conversion signal into a concrete extraction or user-loss proof")
    elif evidence.get("kind") == "mev-observation":
        updated.setdefault("observed_evidence", []).append(evidence)
        if evidence.get("first_succeeded") or evidence.get("second_succeeded"):
            updated.setdefault("state_transition_targets", []).append("observed-mev-ordering-path")
            updated.setdefault("pressure_signals", []).append("observed-mev-path")
        if evidence.get("ordering_observed"):
            updated.setdefault("assertion_targets", []).append("prove exploitability from observed ordering-sensitive state delta")
            updated.setdefault("pressure_signals", []).append("observed-ordering-delta")
            updated.setdefault("pressure_signals", []).append("variant-ordering-assertion")
        else:
            updated.setdefault("setup_requirements", []).append("convert observed ordering path into measurable extraction or user-loss impact")

    updated["setup_requirements"] = sorted(set(updated.get("setup_requirements", [])))
    updated["state_transition_targets"] = sorted(set(updated.get("state_transition_targets", [])))
    updated["assertion_targets"] = sorted(set(updated.get("assertion_targets", [])))
    updated["falsification_conditions"] = sorted(set(updated.get("falsification_conditions", [])))
    if updated.get("observed_evidence"):
        updated["observed_evidence"] = updated.get("observed_evidence", [])[-5:]
    updated["pressure_signals"] = sorted(set(updated.get("pressure_signals", [])))
    if branch_mode:
        classification = progress_classification(rejection)
        updated["maturity"] = "plausible"
        updated["pressure_signals"] = sorted(set(updated.get("pressure_signals", []) + [f"variant-{variant}", "refined-branch"] + progress_pressure(rejection)))
        if classification == "lateral":
            updated["pressure_signals"].append("low-yield-branch")
        elif classification == "regressed":
            updated["pressure_signals"].append("regressed-branch")
        updated["pressure_signals"] = sorted(set(updated["pressure_signals"]))
    return updated


def next_branch_id(candidate: dict, variant: str, existing_ids: set[str]) -> str:
    base = f"{candidate['id']}--{variant}"
    if base not in existing_ids:
        return base
    index = 2
    while f"{base}-{index}" in existing_ids:
        index += 1
    return f"{base}-{index}"


def branch_candidate(candidate: dict, rejection: dict, existing_ids: set[str]) -> dict:
    variant = evidence_native_variant(rejection)
    child = apply_refinement(candidate, rejection, variant=variant, branch_mode=True)
    child_id = next_branch_id(candidate, variant, existing_ids)
    child["id"] = child_id
    child["title"] = f"{candidate.get('title', child_id)} [{variant}]"
    child["candidate_lineage"]["branch_parent"] = candidate.get("id")
    child["candidate_lineage"]["branch_variant"] = variant
    return child


def sibling_candidate(candidate: dict, rejection: dict, existing_ids: set[str], spec: dict) -> dict | None:
    primary_variant = evidence_native_variant(rejection)
    variant = spec.get("variant")
    if not variant or variant == primary_variant:
        return None
    child = apply_refinement(candidate, rejection, variant=variant, branch_mode=True)
    child_id = next_branch_id(candidate, variant, existing_ids)
    child["id"] = child_id
    title_suffix = spec.get("title_suffix") or variant
    child["title"] = f"{candidate.get('title', child_id)} [{title_suffix}]"
    child.setdefault("candidate_lineage", {})["branch_parent"] = candidate.get("id")
    child["candidate_lineage"]["branch_variant"] = variant
    child["candidate_lineage"]["sibling_focus"] = spec.get("pressure_signal")
    if spec.get("exploit_hypothesis"):
        child["exploit_hypothesis"] = spec["exploit_hypothesis"]
    if spec.get("attacker_objective"):
        child["attacker_objective"] = spec["attacker_objective"]
    if spec.get("target_end_state"):
        child["target_end_state"] = spec["target_end_state"]
    if spec.get("setup_requirement"):
        child.setdefault("setup_requirements", []).append(spec["setup_requirement"])
    if spec.get("assertion_target"):
        child.setdefault("assertion_targets", []).append(spec["assertion_target"])
    if spec.get("pressure_signal"):
        child.setdefault("pressure_signals", []).append(spec["pressure_signal"])
    child["setup_requirements"] = sorted(set(child.get("setup_requirements", [])))
    child["assertion_targets"] = sorted(set(child.get("assertion_targets", [])))
    child["pressure_signals"] = sorted(set(child.get("pressure_signals", []) + [f"variant-{variant}", "sibling-branch"]))
    return child


def progress_classification(payload: dict) -> str:
    progress = payload.get("progress", {}) or {}
    return progress.get("classification", "lateral")


def progress_pressure(payload: dict) -> list[str]:
    classification = progress_classification(payload)
    progress = payload.get("progress", {}) or {}
    signals = [PROGRESS_SIGNAL.get(classification, PROGRESS_SIGNAL["lateral"])]
    delta = progress.get("depth_delta", 0)
    if delta > 0:
        signals.append("progress-node-deeper")
    elif delta < 0:
        signals.append("progress-node-regressed")
    else:
        signals.append("progress-node-stalled")
    return signals


def build_proof_target(candidate: dict) -> dict:
    proof_plan = candidate.get("proof_plan_state", {}) or {}
    progress = (candidate.get("candidate_lineage", {}) or {}).get("progress_assessment")
    progress_history = [progress] if progress else []
    return {
        "candidate_id": candidate["id"],
        "scaffold_status": "pending",
        "environment_setup": sorted(set(["Foundry harness", "State preconditions captured from target workspace"] + candidate.get("setup_requirements", []))),
        "success_assertions": sorted(set([candidate.get("target_end_state", "")] + candidate.get("assertion_targets", []))),
        "blocking_gaps": candidate.get("open_blockers") or candidate.get("blocker_assumptions", []),
        "plan_nodes": proof_plan.get("plan_nodes", []),
        "sequence_nodes": proof_plan.get("sequence_nodes", []),
        "assertion_nodes": proof_plan.get("assertion_nodes", []),
        "failure_history": candidate.get("attempt_history", []),
        "progress_history": progress_history,
        "current_variant": candidate.get("candidate_lineage", {}).get("variant", "primary"),
    }


def merge_board(board: dict, verification: dict) -> dict:
    verified = verification.get("verified_proofs", [])
    rejected = verification.get("rejected_proofs", [])
    submission_queue = verification.get("submission_queue", [])

    board["verified_proofs"] = verified
    board["submission_queue"] = submission_queue

    rejected_map = {item["candidate_id"]: item for item in rejected}
    verified_ids = {item["candidate_id"] for item in verified}
    candidate_index = {candidate["id"]: candidate for candidate in board.get("chain_candidates", [])}
    proof_queue_index = {target["candidate_id"]: target for target in board.get("proof_queue", [])}
    existing_candidate_ids = set(candidate_index)
    new_candidates = []
    new_proof_targets = []

    for candidate in board.get("chain_candidates", []):
        if candidate["id"] in verified_ids:
            candidate["maturity"] = "verified"
            candidate["pressure_signals"] = sorted(set(candidate.get("pressure_signals", []) + ["proof-verified"]))
            candidate["blocker_assumptions"] = []
            candidate["open_blockers"] = []
            candidate["resolved_blockers"] = sorted(set(candidate.get("resolved_blockers", []) + ["proof-verified"]))
        elif candidate["id"] in rejected_map:
            rejection = rejected_map[candidate["id"]]
            failure_entry = failure_history_entry(rejection)
            candidate.setdefault("attempt_history", []).append(failure_entry)
            candidate["maturity"] = "blocked" if rejection.get("status") == "rejected" else "plausible"
            candidate["open_blockers"] = sorted(set(rejection.get("blocking_gaps", candidate.get("open_blockers", []))))
            candidate["blocker_assumptions"] = list(candidate["open_blockers"])
            candidate["pressure_signals"] = sorted(
                set(
                    candidate.get("pressure_signals", [])
                    + [f"verification-{rejection.get('status', 'unverified')}"]
                    + [FAILURE_MODE_SIGNAL.get(rejection.get("failure_mode", "general"), FAILURE_MODE_SIGNAL["general"])]
                    + progress_pressure(rejection)
                    + ["branch-created"]
                )
            )
            parent_variant = candidate.get("candidate_lineage", {}).get("variant", "primary")
            candidate.setdefault("candidate_lineage", {}).setdefault("archived_variants", []).append({
                "variant": parent_variant,
                "status": rejection.get("status", "rejected"),
                "failed_node": rejection.get("failed_node"),
                "progress": rejection.get("progress", {}),
            })
            child = branch_candidate(candidate, rejection, existing_candidate_ids)
            child.setdefault("candidate_lineage", {})["progress_assessment"] = rejection.get("progress", {})
            existing_candidate_ids.add(child["id"])
            new_candidates.append(child)
            new_proof_targets.append(build_proof_target(child))
            for spec in sibling_variant_specs(rejection):
                sibling = sibling_candidate(candidate, rejection, existing_candidate_ids, spec)
                if not sibling:
                    continue
                sibling.setdefault("candidate_lineage", {})["progress_assessment"] = rejection.get("progress", {})
                existing_candidate_ids.add(sibling["id"])
                new_candidates.append(sibling)
                new_proof_targets.append(build_proof_target(sibling))

    for proof_target in board.get("proof_queue", []):
        candidate_id = proof_target["candidate_id"]
        if candidate_id in verified_ids:
            proof_target["scaffold_status"] = "verified"
            proof_target["blocking_gaps"] = []
            proof_target["failure_history"] = []
            proof_target["current_variant"] = "verified"
        elif candidate_id in rejected_map:
            rejection = rejected_map[candidate_id]
            failure_entry = failure_history_entry(rejection)
            proof_target["scaffold_status"] = rejection.get("status", "rejected")
            proof_target["blocking_gaps"] = sorted(set(rejection.get("blocking_gaps", proof_target.get("blocking_gaps", []))))
            proof_target.setdefault("failure_history", []).append(failure_entry)
            proof_target.setdefault("progress_history", []).append(rejection.get("progress", {}))
            proof_target["current_variant"] = proof_target.get("current_variant", rejection.get("candidate_variant", "primary"))
            if rejection.get("failed_node"):
                stage = rejection.get("failure_stage") or "unknown"
                if stage == "assertion":
                    proof_target["assertion_nodes"] = sorted(set(proof_target.get("assertion_nodes", []) + [rejection["failed_node"]]))
                else:
                    proof_target["sequence_nodes"] = sorted(set(proof_target.get("sequence_nodes", []) + [rejection["failed_node"]]))

    board.setdefault("chain_candidates", []).extend(new_candidates)
    for target in new_proof_targets:
        if target["candidate_id"] not in proof_queue_index:
            board.setdefault("proof_queue", []).append(target)

    existing_ids = {item["id"] for item in board.get("contradictions", [])}
    for rejection in rejected:
        contradiction_id, tension = contradiction_for_rejection(rejection)
        if contradiction_id not in existing_ids:
            evidence_bundle = rejection_evidence_bundle(rejection)
            trace_summary = rejection.get("trace_summary", {}) or {}
            contradiction_evidence = [rejection.get("failure_mode", "general")]
            if evidence_bundle.get("state_reached"):
                contradiction_evidence.append(f"state_reached:{evidence_bundle.get('state_reached')}")
            if evidence_bundle.get("proof_maturity"):
                contradiction_evidence.append(f"proof_maturity:{evidence_bundle.get('proof_maturity')}")
            if evidence_bundle.get("evidence_confidence"):
                contradiction_evidence.append(f"evidence_confidence:{evidence_bundle.get('evidence_confidence')}")
            contradiction_evidence.extend(rejection.get("blocking_gaps", []))
            contradiction_evidence.extend(trace_summary.get("evidence_flags", []))
            contradiction_evidence.extend(rejection.get("notes", []))
            board.setdefault("contradictions", []).append(
                {
                    "id": contradiction_id,
                    "tension": tension,
                    "evidence": contradiction_evidence,
                }
            )
            existing_ids.add(contradiction_id)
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
