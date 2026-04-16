#!/usr/bin/env python3
"""Shared JSON data models for apex-forge."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, is_dataclass
from pathlib import Path
from typing import Any
import json


def _normalize(value: Any) -> Any:
    if is_dataclass(value):
        return {key: _normalize(val) for key, val in asdict(value).items()}
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, list):
        return [_normalize(item) for item in value]
    if isinstance(value, dict):
        return {key: _normalize(val) for key, val in value.items()}
    return value


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(_normalize(payload), indent=2, sort_keys=True) + "\n")


@dataclass
class WorkspaceProfile:
    workspace_path: str
    project_type: str
    build_system: str
    foundry_available: bool
    chain_assumptions: list[str] = field(default_factory=list)
    deployment_assumptions: list[str] = field(default_factory=list)
    dependencies: list[str] = field(default_factory=list)


@dataclass
class ContractSurface:
    name: str
    source_path: str
    role: str
    upgradeability_model: str
    privileged_entrypoints: list[str] = field(default_factory=list)
    state_responsibilities: list[str] = field(default_factory=list)
    value_responsibilities: list[str] = field(default_factory=list)
    trust_imports: list[str] = field(default_factory=list)


@dataclass
class ValueSystem:
    assets: list[str] = field(default_factory=list)
    accounting_units: list[str] = field(default_factory=list)
    flows: list[str] = field(default_factory=list)
    fee_surfaces: list[str] = field(default_factory=list)
    insolvency_surfaces: list[str] = field(default_factory=list)


@dataclass
class AuthoritySystem:
    admin_authorities: list[str] = field(default_factory=list)
    governance_authorities: list[str] = field(default_factory=list)
    operator_roles: list[str] = field(default_factory=list)
    upgrade_keys: list[str] = field(default_factory=list)
    emergency_powers: list[str] = field(default_factory=list)


@dataclass
class IntegrationSurfaces:
    oracle_dependencies: list[str] = field(default_factory=list)
    dex_dependencies: list[str] = field(default_factory=list)
    lending_dependencies: list[str] = field(default_factory=list)
    bridge_dependencies: list[str] = field(default_factory=list)
    signer_dependencies: list[str] = field(default_factory=list)
    callback_surfaces: list[str] = field(default_factory=list)


@dataclass
class TimeAndOrdering:
    epoch_boundaries: list[str] = field(default_factory=list)
    queue_processing: list[str] = field(default_factory=list)
    delayed_settlement: list[str] = field(default_factory=list)
    accrual_cadence: list[str] = field(default_factory=list)
    liquidation_windows: list[str] = field(default_factory=list)
    oracle_freshness: list[str] = field(default_factory=list)
    mempool_sensitivity: list[str] = field(default_factory=list)


@dataclass
class TerrainReport:
    workspace_profile: WorkspaceProfile
    contracts: list[ContractSurface]
    value_system: ValueSystem
    authority_system: AuthoritySystem
    integration_surfaces: IntegrationSurfaces
    time_and_ordering: TimeAndOrdering
    notes: list[str] = field(default_factory=list)


@dataclass
class ProtocolClaim:
    id: str
    statement: str
    evidence: list[str] = field(default_factory=list)


@dataclass
class Invariant:
    id: str
    category: str
    statement: str
    backing_claims: list[str] = field(default_factory=list)


@dataclass
class Primitive:
    id: str
    source_location: str
    condition: str
    why_it_matters: str
    chain_potential: str


@dataclass
class Contradiction:
    id: str
    tension: str
    evidence: list[str] = field(default_factory=list)


@dataclass
class AttackFront:
    id: str
    name: str
    priority: int
    rationale: str
    candidate_ids: list[str] = field(default_factory=list)


@dataclass
class ChainCandidate:
    id: str
    title: str
    involved_primitives: list[str]
    target_end_state: str
    blocker_assumptions: list[str]
    execution_medium: str
    prerequisites: list[str]
    maturity: str
    affected_invariants: list[str] = field(default_factory=list)
    target_contracts: list[str] = field(default_factory=list)
    exploit_hypothesis: str = ""
    pressure_signals: list[str] = field(default_factory=list)
    economic_profile: dict[str, Any] = field(default_factory=dict)
    supporting_contradictions: list[str] = field(default_factory=list)
    supporting_contradiction_evidence: dict[str, list[str]] = field(default_factory=dict)
    supporting_primitives: list[str] = field(default_factory=list)
    attacker_objective: str = ""
    setup_requirements: list[str] = field(default_factory=list)
    state_transition_targets: list[str] = field(default_factory=list)
    assertion_targets: list[str] = field(default_factory=list)
    falsification_conditions: list[str] = field(default_factory=list)
    candidate_lineage: dict[str, Any] = field(default_factory=dict)
    attempt_history: list[dict[str, Any]] = field(default_factory=list)
    open_blockers: list[str] = field(default_factory=list)
    resolved_blockers: list[str] = field(default_factory=list)
    proof_plan_state: dict[str, Any] = field(default_factory=dict)


@dataclass
class ProofTarget:
    candidate_id: str
    scaffold_status: str
    environment_setup: list[str]
    success_assertions: list[str]
    blocking_gaps: list[str]
    plan_nodes: list[str] = field(default_factory=list)
    sequence_nodes: list[str] = field(default_factory=list)
    assertion_nodes: list[str] = field(default_factory=list)
    failure_history: list[dict[str, Any]] = field(default_factory=list)
    current_variant: str = "primary"


@dataclass
class VerifiedProof:
    candidate_id: str
    verifier: str
    status: str
    artifact_path: str


@dataclass
class SubmissionItem:
    verified_proof_id: str
    impact_statement: str
    affected_invariants: list[str]
    reproduction_summary: str


@dataclass
class BoardReport:
    protocol_claims: list[ProtocolClaim]
    invariants: list[Invariant]
    primitives: list[Primitive]
    contradictions: list[Contradiction]
    attack_fronts: list[AttackFront]
    chain_candidates: list[ChainCandidate]
    proof_queue: list[ProofTarget]
    verified_proofs: list[VerifiedProof]
    submission_queue: list[SubmissionItem]
