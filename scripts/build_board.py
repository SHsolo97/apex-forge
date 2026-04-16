#!/usr/bin/env python3
"""Build a machine-usable board JSON from a terrain report."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from models import (
    AttackFront,
    BoardReport,
    ChainCandidate,
    Contradiction,
    Invariant,
    Primitive,
    ProofTarget,
    ProtocolClaim,
    write_json,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("terrain", help="Path to terrain.json emitted by map_terrain.py.")
    parser.add_argument(
        "--output",
        help="Path to write board JSON. Defaults to <terrain-dir>/board.json.",
    )
    return parser.parse_args()


def build_claims(terrain: dict) -> list[ProtocolClaim]:
    claims = [
        ProtocolClaim(
            id="claim-solvency",
            statement="Value-bearing flows remain solvent under expected execution.",
            evidence=terrain["value_system"]["insolvency_surfaces"],
        ),
        ProtocolClaim(
            id="claim-privilege",
            statement="Privileged transitions remain within intended authority bounds.",
            evidence=terrain["authority_system"]["admin_authorities"] + terrain["authority_system"]["upgrade_keys"],
        ),
        ProtocolClaim(
            id="claim-integrations",
            statement="Imported trust from integrations does not violate local assumptions.",
            evidence=sum(terrain["integration_surfaces"].values(), []),
        ),
    ]
    return [claim for claim in claims if claim.evidence]


def build_invariants(claims: list[ProtocolClaim], terrain: dict) -> list[Invariant]:
    claim_ids = {claim.id for claim in claims}
    invariants = []
    if terrain["value_system"]["flows"]:
        invariants.append(
            Invariant(
                id="inv-accounting",
                category="accounting",
                statement="Accounting units stay aligned with asset-moving flows.",
                backing_claims=sorted(claim_ids & {"claim-solvency"}),
            )
        )
    if terrain["authority_system"]["admin_authorities"] or terrain["authority_system"]["upgrade_keys"]:
        invariants.append(
            Invariant(
                id="inv-authority",
                category="authority",
                statement="Privileged transitions require intended callers and lifecycle constraints.",
                backing_claims=sorted(claim_ids & {"claim-privilege"}),
            )
        )
    if sum(terrain["integration_surfaces"].values(), []):
        invariants.append(
            Invariant(
                id="inv-integrations",
                category="integration",
                statement="External dependencies cannot break local safety assumptions.",
                backing_claims=sorted(claim_ids & {"claim-integrations"}),
            )
        )
    return invariants


def build_primitives(terrain: dict) -> list[Primitive]:
    primitives = []
    for contract in terrain["contracts"]:
        contract_path = contract["source_path"]
        if contract["upgradeability_model"] != "direct-or-unknown":
            primitives.append(
                Primitive(
                    id=f"primitive-upgrade-{contract['name'].lower()}",
                    source_location=contract_path,
                    condition="Upgradeable or initializable contract surface present.",
                    why_it_matters="Upgrade and initialization paths commonly import authority and lifecycle risk.",
                    chain_potential="upgrade and initialization",
                )
            )
        if contract["privileged_entrypoints"]:
            primitives.append(
                Primitive(
                    id=f"primitive-privilege-{contract['name'].lower()}",
                    source_location=contract_path,
                    condition="Privileged entrypoints detected.",
                    why_it_matters="Authority slippage can chain into governance or direct asset-impact paths.",
                    chain_potential="authority and governance",
                )
            )
        if contract["trust_imports"]:
            primitives.append(
                Primitive(
                    id=f"primitive-trust-{contract['name'].lower()}",
                    source_location=contract_path,
                    condition="External trust imports detected.",
                    why_it_matters="Imported assumptions often fail under adversarial composition.",
                    chain_potential="composability and imported trust",
                )
            )
        if any(flow in contract["value_responsibilities"] for flow in ("borrow flow", "withdraw flow", "settlement flow")):
            primitives.append(
                Primitive(
                    id=f"primitive-accounting-{contract['name'].lower()}",
                    source_location=contract_path,
                    condition="Value-critical accounting flow detected.",
                    why_it_matters="Accounting asymmetry can unlock insolvency or unfair extraction.",
                    chain_potential="accounting and solvency",
                )
            )
    return primitives


def build_contradictions(terrain: dict) -> list[Contradiction]:
    contradictions = []
    if terrain["authority_system"]["upgrade_keys"] and not terrain["authority_system"]["governance_authorities"]:
        contradictions.append(
            Contradiction(
                id="contr-upgrade-without-governance",
                tension="Upgradeable surfaces exist without an obvious governance lane.",
                evidence=terrain["authority_system"]["upgrade_keys"],
            )
        )
    if terrain["value_system"]["insolvency_surfaces"] and terrain["integration_surfaces"]["oracle_dependencies"]:
        contradictions.append(
            Contradiction(
                id="contr-solvency-oracle-coupling",
                tension="Solvency-sensitive flows appear coupled to oracle-dependent surfaces.",
                evidence=terrain["value_system"]["insolvency_surfaces"] + terrain["integration_surfaces"]["oracle_dependencies"],
            )
        )
    return contradictions


def build_fronts(primitives: list[Primitive]) -> list[AttackFront]:
    front_order = [
        "accounting and solvency",
        "authority and governance",
        "composability and imported trust",
        "upgrade and initialization",
    ]
    fronts = []
    for index, name in enumerate(front_order, start=1):
        candidate_ids = [primitive.id for primitive in primitives if primitive.chain_potential == name]
        if not candidate_ids:
            continue
        fronts.append(
            AttackFront(
                id=f"front-{index}",
                name=name,
                priority=index,
                rationale="Ranked from doctrine-native Web3 fronts surfaced by terrain-derived primitives.",
                candidate_ids=candidate_ids,
            )
        )
    return fronts


def build_chain_candidates(fronts: list[AttackFront]) -> list[ChainCandidate]:
    return [
        ChainCandidate(
            id=f"candidate-{front.id}",
            title=f"Probe {front.name}",
            involved_primitives=front.candidate_ids,
            target_end_state=f"Demonstrate a credible {front.name} failure path.",
            blocker_assumptions=["Need source-level validation and target-specific state setup."],
            execution_medium="foundry",
            prerequisites=["Terrain-enriched review", "Board-guided target setup"],
            maturity="plausible",
        )
        for front in fronts
    ]


def build_proof_queue(candidates: list[ChainCandidate]) -> list[ProofTarget]:
    return [
        ProofTarget(
            candidate_id=candidate.id,
            scaffold_status="pending",
            environment_setup=["Foundry harness", "State preconditions captured from target workspace"],
            success_assertions=[candidate.target_end_state],
            blocking_gaps=candidate.blocker_assumptions,
        )
        for candidate in candidates
    ]


def main() -> None:
    args = parse_args()
    terrain_path = Path(args.terrain).resolve()
    output = Path(args.output).resolve() if args.output else terrain_path.with_name("board.json")
    terrain = json.loads(terrain_path.read_text())

    claims = build_claims(terrain)
    invariants = build_invariants(claims, terrain)
    primitives = build_primitives(terrain)
    contradictions = build_contradictions(terrain)
    fronts = build_fronts(primitives)
    candidates = build_chain_candidates(fronts)

    board = BoardReport(
        protocol_claims=claims,
        invariants=invariants,
        primitives=primitives,
        contradictions=contradictions,
        attack_fronts=fronts,
        chain_candidates=candidates,
        proof_queue=build_proof_queue(candidates),
        verified_proofs=[],
        submission_queue=[],
    )
    write_json(output, board)
    print(output)


if __name__ == "__main__":
    main()
