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


FRONT_PRIORITY_ORDER = [
    "accounting and solvency",
    "authority and governance",
    "composability and imported trust",
    "upgrade and initialization",
    "lifecycle and settlement timing",
]

FRONT_END_STATES = {
    "accounting and solvency": "Reach insolvency, unfair extraction, or redemption breakage through accounting drift.",
    "authority and governance": "Reach unauthorized control, treasury loss, or governance capture.",
    "composability and imported trust": "Break a local invariant through imported trust or adversarial composition.",
    "upgrade and initialization": "Take over upgrade or initialization paths to gain durable protocol control.",
    "lifecycle and settlement timing": "Abuse timing, settlement, or queue sequencing to break value or liveness guarantees.",
}

FRONT_HYPOTHESES = {
    "accounting and solvency": "Combine value-moving flows with accounting-sensitive surfaces until share, asset, or settlement assumptions break.",
    "authority and governance": "Use privileged transitions, emergency powers, or weak governance routing to cross a trust boundary that should hold.",
    "composability and imported trust": "Import an external assumption the protocol does not truly enforce, then shape execution around that gap.",
    "upgrade and initialization": "Use upgradeable or initializable surfaces to bypass intended lifecycle or authority constraints.",
    "lifecycle and settlement timing": "Exploit delayed settlement, queue timing, or lifecycle sequencing to reach an otherwise blocked end-state.",
}

FRONT_INVARIANT_HINTS = {
    "accounting and solvency": ["inv-accounting"],
    "authority and governance": ["inv-authority"],
    "composability and imported trust": ["inv-integrations"],
    "upgrade and initialization": ["inv-authority"],
    "lifecycle and settlement timing": ["inv-accounting", "inv-integrations"],
}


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
        ProtocolClaim(
            id="claim-lifecycle",
            statement="Timing, settlement, and queue transitions preserve value and liveness assumptions.",
            evidence=terrain["time_and_ordering"]["delayed_settlement"] + terrain["time_and_ordering"]["queue_processing"],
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
    if terrain["time_and_ordering"]["delayed_settlement"] or terrain["time_and_ordering"]["queue_processing"]:
        invariants.append(
            Invariant(
                id="inv-lifecycle",
                category="lifecycle",
                statement="Settlement, queues, and timing-sensitive transitions preserve value and liveness guarantees.",
                backing_claims=sorted(claim_ids & {"claim-lifecycle", "claim-solvency"}),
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
        if "settlement flow" in contract["value_responsibilities"] or "queue state" in contract["state_responsibilities"]:
            primitives.append(
                Primitive(
                    id=f"primitive-lifecycle-{contract['name'].lower()}",
                    source_location=contract_path,
                    condition="Timing-sensitive settlement or queue surface detected.",
                    why_it_matters="Lifecycle sequencing can unlock state or value transitions that look safe locally.",
                    chain_potential="lifecycle and settlement timing",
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
    if terrain["integration_surfaces"]["callback_surfaces"] and terrain["value_system"]["flows"]:
        contradictions.append(
            Contradiction(
                id="contr-callback-value-coupling",
                tension="Value-moving flows coexist with callback-capable external surfaces.",
                evidence=terrain["integration_surfaces"]["callback_surfaces"] + terrain["value_system"]["insolvency_surfaces"],
            )
        )
    if terrain["time_and_ordering"]["delayed_settlement"] and terrain["value_system"]["insolvency_surfaces"]:
        contradictions.append(
            Contradiction(
                id="contr-delayed-settlement-value-pressure",
                tension="Delayed settlement overlaps with insolvency-sensitive value flows.",
                evidence=terrain["time_and_ordering"]["delayed_settlement"] + terrain["value_system"]["insolvency_surfaces"],
            )
        )
    if terrain["authority_system"]["emergency_powers"] and not terrain["authority_system"]["governance_authorities"]:
        contradictions.append(
            Contradiction(
                id="contr-emergency-without-governance",
                tension="Emergency powers exist without a visible governance lane to constrain them.",
                evidence=terrain["authority_system"]["emergency_powers"],
            )
        )
    return contradictions


def build_fronts(primitives: list[Primitive]) -> list[AttackFront]:
    fronts = []
    for index, name in enumerate(FRONT_PRIORITY_ORDER, start=1):
        candidate_ids = [primitive.id for primitive in primitives if primitive.chain_potential == name]
        if not candidate_ids:
            continue
        fronts.append(
            AttackFront(
                id=f"front-{index}",
                name=name,
                priority=index,
                rationale="Ranked from doctrine-native Web3 fronts surfaced by terrain-derived primitives and contradiction pressure.",
                candidate_ids=candidate_ids,
            )
        )
    return fronts


def front_contracts(front_name: str, terrain: dict) -> list[str]:
    if front_name == "accounting and solvency":
        return sorted(set(terrain["value_system"]["insolvency_surfaces"] + terrain["value_system"]["accounting_units"]))
    if front_name == "authority and governance":
        return sorted(set(terrain["authority_system"]["admin_authorities"] + terrain["authority_system"]["upgrade_keys"]))
    if front_name == "composability and imported trust":
        contracts = []
        for key in terrain["integration_surfaces"]:
            contracts.extend(terrain["integration_surfaces"][key])
        return sorted(set(contracts))
    if front_name == "upgrade and initialization":
        return sorted(set(terrain["authority_system"]["upgrade_keys"]))
    if front_name == "lifecycle and settlement timing":
        return sorted(set(terrain["time_and_ordering"]["delayed_settlement"] + terrain["time_and_ordering"]["queue_processing"]))
    return []


def build_chain_candidates(fronts: list[AttackFront], terrain: dict, contradictions: list[Contradiction], invariants: list[Invariant]) -> list[ChainCandidate]:
    invariant_ids = {invariant.id for invariant in invariants}
    contradiction_text = {item["id"] if isinstance(item, dict) else item.id for item in contradictions}
    candidates = []
    for front in fronts:
        affected_invariants = [iid for iid in FRONT_INVARIANT_HINTS.get(front.name, []) if iid in invariant_ids]
        target_contracts = front_contracts(front.name, terrain)
        pressure_signals = sorted(set(front.candidate_ids + [cid for cid in contradiction_text if front.name.split()[0] in cid or front.name.split()[-1] in cid]))
        candidates.append(
            ChainCandidate(
                id=f"candidate-{front.id}",
                title=f"Exploit hypothesis: {front.name}",
                involved_primitives=front.candidate_ids,
                target_end_state=FRONT_END_STATES.get(front.name, f"Reach a credible {front.name} failure end-state."),
                blocker_assumptions=["Need source-level validation.", "Need target-specific state setup."],
                execution_medium="foundry",
                prerequisites=["Terrain-enriched review", "Board-guided target setup", "Trace the critical transition sequence"],
                maturity="plausible",
                affected_invariants=affected_invariants,
                target_contracts=target_contracts,
                exploit_hypothesis=FRONT_HYPOTHESES.get(front.name, f"Drive pressure through the {front.name} front until a broken protocol claim becomes reachable."),
                pressure_signals=pressure_signals,
            )
        )
    return candidates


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
    candidates = build_chain_candidates(fronts, terrain, contradictions, invariants)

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
