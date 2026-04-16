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
    "oracle and pricing",
    "authority and governance",
    "composability and imported trust",
    "hostile token semantics",
    "mev and ordering",
    "griefing and liveness",
    "upgrade and initialization",
    "lifecycle and settlement timing",
    "cross-chain messaging",
]

FRONT_END_STATES = {
    "accounting and solvency": "Reach insolvency, unfair extraction, or redemption breakage through accounting drift.",
    "oracle and pricing": "Break protocol safety through stale, manipulable, or dishonest pricing assumptions.",
    "authority and governance": "Reach unauthorized control, treasury loss, or governance capture.",
    "composability and imported trust": "Break a local invariant through imported trust or adversarial composition.",
    "hostile token semantics": "Break accounting or control assumptions by using non-standard or adversarial token behavior.",
    "mev and ordering": "Extract value or force failure by exploiting ordering, mempool visibility, or keeper races.",
    "griefing and liveness": "Force permanent user harm, frozen flows, or denial of service without necessarily profiting directly.",
    "upgrade and initialization": "Take over upgrade or initialization paths to gain durable protocol control.",
    "lifecycle and settlement timing": "Abuse timing, settlement, or queue sequencing to break value or liveness guarantees.",
    "cross-chain messaging": "Break safety through replayed, forged, or mis-validated cross-chain messages.",
}

FRONT_HYPOTHESES = {
    "accounting and solvency": "Combine value-moving flows with accounting-sensitive surfaces until share, asset, or settlement assumptions break.",
    "oracle and pricing": "Drive the protocol through stale, manipulable, or one-sided price assumptions until a protected value path clears.",
    "authority and governance": "Use privileged transitions, emergency powers, or weak governance routing to cross a trust boundary that should hold.",
    "composability and imported trust": "Import an external assumption the protocol does not truly enforce, then shape execution around that gap.",
    "hostile token semantics": "Introduce a token whose transfer, callback, fee, or return semantics violate the protocol's implicit ERC20 assumptions.",
    "mev and ordering": "Exploit mempool visibility, keeper competition, or transaction ordering to seize value or force a user-loss state.",
    "griefing and liveness": "Reach a state where users cannot exit, settle, or progress without necessarily needing profitable extraction.",
    "upgrade and initialization": "Use upgradeable or initializable surfaces to bypass intended lifecycle or authority constraints.",
    "lifecycle and settlement timing": "Exploit delayed settlement, queue timing, or lifecycle sequencing to reach an otherwise blocked end-state.",
    "cross-chain messaging": "Abuse message origin, replay, or bridge trust assumptions to inject unauthorized state transitions across domains.",
}

FRONT_INVARIANT_HINTS = {
    "accounting and solvency": ["inv-accounting"],
    "oracle and pricing": ["inv-accounting", "inv-integrations"],
    "authority and governance": ["inv-authority"],
    "composability and imported trust": ["inv-integrations"],
    "hostile token semantics": ["inv-accounting", "inv-integrations"],
    "mev and ordering": ["inv-accounting", "inv-lifecycle"],
    "griefing and liveness": ["inv-lifecycle"],
    "upgrade and initialization": ["inv-authority"],
    "lifecycle and settlement timing": ["inv-accounting", "inv-lifecycle"],
    "cross-chain messaging": ["inv-authority", "inv-integrations"],
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("terrain", help="Path to terrain.json emitted by map_terrain.py.")
    parser.add_argument(
        "--output",
        help="Path to write board JSON. Defaults to <terrain-dir>/board.json.",
    )
    return parser.parse_args()


def terrain_domain(terrain: dict) -> dict:
    return terrain.get("domain_terrain", {})


def terrain_signals(terrain: dict) -> dict:
    return terrain.get("runtime_signals", {})


def terrain_target_profile(terrain: dict) -> dict:
    return terrain.get("target_profile", {})


def terrain_topology(terrain: dict) -> dict:
    return terrain.get("topology", {})


def terrain_privilege_surface(terrain: dict) -> dict:
    return terrain.get("privilege_surface", {})


def unique(items: list[str]) -> list[str]:
    return sorted(set(item for item in items if item))


def build_claims(terrain: dict) -> list[ProtocolClaim]:
    domain = terrain_domain(terrain)
    critical_end_states = domain.get("critical_end_states", {})
    trust_graph = domain.get("trust_graph", {})
    lifecycle_map = domain.get("lifecycle_map", {})
    target_profile = terrain_target_profile(terrain)
    runtime_signals = terrain_signals(terrain)

    claims = [
        ProtocolClaim(
            id="claim-solvency",
            statement="Value-bearing flows remain solvent under expected execution.",
            evidence=terrain["value_system"].get("insolvency_surfaces", []) + critical_end_states.get("end_states", []),
        ),
        ProtocolClaim(
            id="claim-privilege",
            statement="Privileged transitions remain within intended authority bounds.",
            evidence=terrain["authority_system"].get("admin_authorities", []) + terrain["authority_system"].get("upgrade_keys", []),
        ),
        ProtocolClaim(
            id="claim-integrations",
            statement="Imported trust from integrations does not violate local assumptions.",
            evidence=trust_graph.get("trust_boundaries", []) + trust_graph.get("external_dependencies", []),
        ),
        ProtocolClaim(
            id="claim-lifecycle",
            statement="Timing, settlement, and queue transitions preserve value and liveness assumptions.",
            evidence=terrain["time_and_ordering"].get("delayed_settlement", []) + lifecycle_map.get("timing_windows", []),
        ),
        ProtocolClaim(
            id="claim-operating-posture",
            statement="The current workspace shape and runtime signals describe the real attack surface better than documentation does.",
            evidence=target_profile.get("runtime_surfaces", []) + runtime_signals.get("recommended_biases", []),
        ),
    ]
    return [claim for claim in claims if claim.evidence]


def build_invariants(claims: list[ProtocolClaim], terrain: dict) -> list[Invariant]:
    claim_ids = {claim.id for claim in claims}
    domain = terrain_domain(terrain)
    fragile = domain.get("state_hotspots", {}).get("fragile_invariants", [])
    invariants = []
    if terrain["value_system"].get("flows") or "assets-liabilities-align" in fragile:
        invariants.append(
            Invariant(
                id="inv-accounting",
                category="accounting",
                statement="Accounting units stay aligned with asset-moving flows and liabilities.",
                backing_claims=sorted(claim_ids & {"claim-solvency", "claim-operating-posture"}),
            )
        )
    if terrain["authority_system"].get("admin_authorities") or terrain["authority_system"].get("upgrade_keys"):
        invariants.append(
            Invariant(
                id="inv-authority",
                category="authority",
                statement="Privileged transitions require intended callers, governance, and lifecycle constraints.",
                backing_claims=sorted(claim_ids & {"claim-privilege"}),
            )
        )
    if sum(terrain["integration_surfaces"].values(), []) or domain.get("trust_graph", {}).get("trust_boundaries"):
        invariants.append(
            Invariant(
                id="inv-integrations",
                category="integration",
                statement="External dependencies cannot invalidate local safety assumptions or accounting truth.",
                backing_claims=sorted(claim_ids & {"claim-integrations", "claim-operating-posture"}),
            )
        )
    if terrain["time_and_ordering"].get("delayed_settlement") or terrain["time_and_ordering"].get("queue_processing"):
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
    domain = terrain_domain(terrain)
    privilege_surface = terrain_privilege_surface(terrain)
    topology = terrain_topology(terrain)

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
        if contract["privileged_entrypoints"] or contract["name"] in terrain["authority_system"].get("emergency_powers", []):
            primitives.append(
                Primitive(
                    id=f"primitive-privilege-{contract['name'].lower()}",
                    source_location=contract_path,
                    condition="Privileged entrypoints or emergency powers detected.",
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
        if contract["role"] == "oracle" or any("oracle" in item.lower() for item in contract["trust_imports"]):
            primitives.append(
                Primitive(
                    id=f"primitive-oracle-{contract['name'].lower()}",
                    source_location=contract_path,
                    condition="Oracle or pricing-sensitive surface detected.",
                    why_it_matters="Pricing assumptions can often be manipulated faster than local protocol checks assume.",
                    chain_potential="oracle and pricing",
                )
            )
        if contract["role"] == "token" or any("erc777" in item.lower() or "token" in item.lower() for item in contract["trust_imports"]):
            primitives.append(
                Primitive(
                    id=f"primitive-token-semantics-{contract['name'].lower()}",
                    source_location=contract_path,
                    condition="Token behavior or token trust surface detected.",
                    why_it_matters="Non-standard token semantics can break accounting, callback, or return-value assumptions.",
                    chain_potential="hostile token semantics",
                )
            )
        if contract["role"] == "bridge" or any("cross-chain" in item.lower() or "wormhole" in item.lower() or "layerzero" in item.lower() for item in contract["trust_imports"]):
            primitives.append(
                Primitive(
                    id=f"primitive-cross-chain-{contract['name'].lower()}",
                    source_location=contract_path,
                    condition="Cross-chain message or bridge surface detected.",
                    why_it_matters="Cross-domain trust and replay assumptions fail differently from local call assumptions.",
                    chain_potential="cross-chain messaging",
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
        if "queue state" in contract["state_responsibilities"] or "reward flow" in contract["value_responsibilities"]:
            primitives.append(
                Primitive(
                    id=f"primitive-griefing-{contract['name'].lower()}",
                    source_location=contract_path,
                    condition="Potential griefing or liveness-sensitive state detected.",
                    why_it_matters="User harm may arise from blocked exits, clogged queues, or unfinishable lifecycle flows.",
                    chain_potential="griefing and liveness",
                )
            )

    if terrain["integration_surfaces"].get("oracle_dependencies"):
        primitives.append(
            Primitive(
                id="primitive-oracle-dependencies",
                source_location="integration_surfaces",
                condition="Oracle dependencies detected in the terrain.",
                why_it_matters="Oracle freshness and manipulation cost should be treated as primary exploit surfaces.",
                chain_potential="oracle and pricing",
            )
        )
    if terrain["integration_surfaces"].get("callback_surfaces"):
        primitives.append(
            Primitive(
                id="primitive-callback-token-semantics",
                source_location="integration_surfaces",
                condition="Callback-capable token or integration surfaces detected.",
                why_it_matters="Callbacks and hostile transfer semantics can violate otherwise safe local accounting assumptions.",
                chain_potential="hostile token semantics",
            )
        )
    if terrain["time_and_ordering"].get("mempool_sensitivity"):
        primitives.append(
            Primitive(
                id="primitive-mempool-ordering",
                source_location="time_and_ordering",
                condition="Mempool-sensitive execution surfaces present.",
                why_it_matters="Public ordering visibility creates sandwich, keeper race, and reorderability pressure.",
                chain_potential="mev and ordering",
            )
        )
    if terrain["integration_surfaces"].get("bridge_dependencies"):
        primitives.append(
            Primitive(
                id="primitive-bridge-dependencies",
                source_location="integration_surfaces",
                condition="Bridge or cross-chain messaging dependencies detected.",
                why_it_matters="Message validation and replay resistance become first-class attack surfaces.",
                chain_potential="cross-chain messaging",
            )
        )
    if topology.get("low_level_call_count", 0) > 0:
        primitives.append(
            Primitive(
                id="primitive-low-level-calls",
                source_location="topology",
                condition="Low-level call surfaces present.",
                why_it_matters="Low-level calls can collapse local assumptions about control flow and settlement sequencing.",
                chain_potential="composability and imported trust",
            )
        )
    if privilege_surface.get("hot_terms"):
        primitives.append(
            Primitive(
                id="primitive-privilege-surface-hotspots",
                source_location="privilege_surface",
                condition="Privilege-heavy file set detected from terrain dissection.",
                why_it_matters="Concentrated privilege hotspots often anchor the best authority and upgrade chains.",
                chain_potential="authority and governance",
            )
        )
    if domain.get("value_flow", {}).get("critical_state_transitions"):
        primitives.append(
            Primitive(
                id="primitive-critical-state-transitions",
                source_location="domain_terrain.value_flow",
                condition="Critical value and lifecycle transitions identified by terrain dissection.",
                why_it_matters="Attack chains form around critical transitions more reliably than around isolated functions.",
                chain_potential="accounting and solvency",
            )
        )
    return primitives


def build_contradictions(terrain: dict) -> list[Contradiction]:
    contradictions = []
    signals = terrain_signals(terrain)
    domain = terrain_domain(terrain)
    trust_graph = domain.get("trust_graph", {})
    lifecycle_map = domain.get("lifecycle_map", {})
    topology = terrain_topology(terrain)

    if terrain["authority_system"].get("upgrade_keys") and not terrain["authority_system"].get("governance_authorities"):
        contradictions.append(
            Contradiction(
                id="contr-upgrade-without-governance",
                tension="Upgradeable surfaces exist without an obvious governance lane.",
                evidence=terrain["authority_system"].get("upgrade_keys", []),
            )
        )
    if terrain["value_system"].get("insolvency_surfaces") and terrain["integration_surfaces"].get("oracle_dependencies"):
        contradictions.append(
            Contradiction(
                id="contr-solvency-oracle-coupling",
                tension="Solvency-sensitive flows appear coupled to oracle-dependent surfaces.",
                evidence=terrain["value_system"].get("insolvency_surfaces", []) + terrain["integration_surfaces"].get("oracle_dependencies", []),
            )
        )
    if terrain["integration_surfaces"].get("callback_surfaces") and terrain["value_system"].get("flows"):
        contradictions.append(
            Contradiction(
                id="contr-callback-value-coupling",
                tension="Value-moving flows coexist with callback-capable external surfaces.",
                evidence=terrain["integration_surfaces"].get("callback_surfaces", []) + terrain["value_system"].get("insolvency_surfaces", []),
            )
        )
    if terrain["time_and_ordering"].get("delayed_settlement") and terrain["value_system"].get("insolvency_surfaces"):
        contradictions.append(
            Contradiction(
                id="contr-delayed-settlement-value-pressure",
                tension="Delayed settlement overlaps with insolvency-sensitive value flows.",
                evidence=terrain["time_and_ordering"].get("delayed_settlement", []) + terrain["value_system"].get("insolvency_surfaces", []),
            )
        )
    if terrain["authority_system"].get("emergency_powers") and not terrain["authority_system"].get("governance_authorities"):
        contradictions.append(
            Contradiction(
                id="contr-emergency-without-governance",
                tension="Emergency powers exist without a visible governance lane to constrain them.",
                evidence=terrain["authority_system"].get("emergency_powers", []),
            )
        )
    if trust_graph.get("likely_trust_lies") and signals.get("integration_intensity") in {"medium", "high"}:
        contradictions.append(
            Contradiction(
                id="contr-imported-trust-pressure",
                tension="The workspace imports trust assumptions that the runtime signals classify as integration-heavy.",
                evidence=trust_graph.get("likely_trust_lies", []) + signals.get("recommended_biases", []),
            )
        )
    if topology.get("low_level_call_count", 0) > 0 and terrain["value_system"].get("insolvency_surfaces"):
        contradictions.append(
            Contradiction(
                id="contr-low-level-call-value-coupling",
                tension="Low-level call surfaces exist alongside insolvency-sensitive state transitions.",
                evidence=[str(topology.get("low_level_call_count", 0))] + terrain["value_system"].get("insolvency_surfaces", []),
            )
        )
    if lifecycle_map.get("timing_windows") and signals.get("timing_sensitivity") in {"medium", "high"}:
        contradictions.append(
            Contradiction(
                id="contr-timing-window-pressure",
                tension="The terrain exposes timing windows and the runtime signals classify the workspace as timing-sensitive.",
                evidence=lifecycle_map.get("timing_windows", []) + signals.get("recommended_biases", []),
            )
        )
    if terrain["integration_surfaces"].get("oracle_dependencies") and terrain["time_and_ordering"].get("oracle_freshness"):
        contradictions.append(
            Contradiction(
                id="contr-oracle-freshness-pressure",
                tension="Oracle-dependent execution overlaps with freshness-sensitive timing windows.",
                evidence=terrain["integration_surfaces"].get("oracle_dependencies", []) + terrain["time_and_ordering"].get("oracle_freshness", []),
            )
        )
    if terrain["value_system"].get("assets") and terrain["integration_surfaces"].get("callback_surfaces"):
        contradictions.append(
            Contradiction(
                id="contr-hostile-token-semantics",
                tension="Asset-bearing flows rely on token behavior that may be callback-capable or non-standard.",
                evidence=terrain["value_system"].get("assets", []) + terrain["integration_surfaces"].get("callback_surfaces", []),
            )
        )
    if terrain["time_and_ordering"].get("mempool_sensitivity") and lifecycle_map.get("ordering_sensitive_edges"):
        contradictions.append(
            Contradiction(
                id="contr-mev-ordering-pressure",
                tension="The workspace exposes ordering-sensitive actions under mempool-visible execution conditions.",
                evidence=terrain["time_and_ordering"].get("mempool_sensitivity", []) + lifecycle_map.get("ordering_sensitive_edges", []),
            )
        )
    if domain.get("critical_end_states", {}).get("end_states") and any("grief" in item for item in domain.get("critical_end_states", {}).get("end_states", [])):
        contradictions.append(
            Contradiction(
                id="contr-griefing-liveness-pressure",
                tension="Critical end-states already include permanent griefing or liveness loss pressure.",
                evidence=domain.get("critical_end_states", {}).get("end_states", []) + lifecycle_map.get("critical_transitions", []),
            )
        )
    if terrain["integration_surfaces"].get("bridge_dependencies"):
        contradictions.append(
            Contradiction(
                id="contr-cross-chain-trust-pressure",
                tension="Cross-chain dependencies import message-origin and replay assumptions that local execution cannot guarantee.",
                evidence=terrain["integration_surfaces"].get("bridge_dependencies", []) + trust_graph.get("trust_boundaries", []),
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
    topology_contracts = []
    for item in terrain_topology(terrain).get("contracts", []):
        topology_contracts.extend(item.get("declared_types", []))
    if front_name == "accounting and solvency":
        return unique(terrain["value_system"].get("insolvency_surfaces", []) + terrain["value_system"].get("accounting_units", []) + topology_contracts)
    if front_name == "oracle and pricing":
        return unique(terrain["integration_surfaces"].get("oracle_dependencies", []) + terrain["time_and_ordering"].get("oracle_freshness", []) + topology_contracts)
    if front_name == "authority and governance":
        return unique(terrain["authority_system"].get("admin_authorities", []) + terrain["authority_system"].get("upgrade_keys", []) + terrain["authority_system"].get("emergency_powers", []))
    if front_name == "composability and imported trust":
        contracts = []
        for key in terrain["integration_surfaces"]:
            contracts.extend(terrain["integration_surfaces"][key])
        return unique(contracts + topology_contracts)
    if front_name == "hostile token semantics":
        return unique(terrain["value_system"].get("assets", []) + terrain["integration_surfaces"].get("callback_surfaces", []) + topology_contracts)
    if front_name == "mev and ordering":
        return unique(terrain["time_and_ordering"].get("mempool_sensitivity", []) + terrain_domain(terrain).get("lifecycle_map", {}).get("ordering_sensitive_edges", []) + topology_contracts)
    if front_name == "griefing and liveness":
        return unique(terrain_domain(terrain).get("critical_end_states", {}).get("end_states", []) + terrain["time_and_ordering"].get("queue_processing", []) + topology_contracts)
    if front_name == "upgrade and initialization":
        return unique(terrain["authority_system"].get("upgrade_keys", []))
    if front_name == "lifecycle and settlement timing":
        return unique(terrain["time_and_ordering"].get("delayed_settlement", []) + terrain["time_and_ordering"].get("queue_processing", []) + topology_contracts)
    if front_name == "cross-chain messaging":
        return unique(terrain["integration_surfaces"].get("bridge_dependencies", []) + topology_contracts)
    return []


def contradiction_matches(front_name: str, contradictions: list[Contradiction]) -> list[str]:
    keywords = {
        "accounting and solvency": ["solvency", "value", "accounting"],
        "oracle and pricing": ["oracle", "pricing", "freshness"],
        "authority and governance": ["governance", "emergency", "upgrade"],
        "composability and imported trust": ["trust", "integration", "call", "oracle", "callback"],
        "hostile token semantics": ["token", "callback", "non-standard", "asset-bearing"],
        "mev and ordering": ["mempool", "ordering", "keeper", "window", "race"],
        "griefing and liveness": ["grief", "liveness", "frozen", "queue"],
        "upgrade and initialization": ["upgrade", "initializer"],
        "lifecycle and settlement timing": ["settlement", "timing", "window", "queue", "lifecycle"],
        "cross-chain messaging": ["cross-chain", "message", "replay", "bridge"],
    }
    matched = []
    for contradiction in contradictions:
        tension = contradiction.tension.lower()
        if any(term in tension for term in keywords.get(front_name, [])):
            matched.append(contradiction.id)
    return unique(matched)


def contradiction_evidence_map(contradictions: list[Contradiction]) -> dict[str, list[str]]:
    return {item.id: item.evidence[:6] for item in contradictions}


def primitive_details(primitives: list[Primitive]) -> dict[str, Primitive]:
    return {item.id: item for item in primitives}


def candidate_objective(front_name: str, target_end_state: str) -> str:
    return {
        "accounting and solvency": "Force a value/accounting divergence that survives final state checks.",
        "oracle and pricing": "Move the protocol onto a dishonest or stale pricing branch before extraction.",
        "authority and governance": "Cross an authority boundary and land a privileged state transition.",
        "composability and imported trust": "Exploit an imported assumption the protocol does not truly enforce.",
        "hostile token semantics": "Inject adversarial token behavior until protocol assumptions fail.",
        "mev and ordering": "Use public ordering to capture value or force a user-loss branch.",
        "griefing and liveness": "Reach a user-harming state where normal progress no longer works.",
        "upgrade and initialization": "Capture durable control through lifecycle or upgrade misuse.",
        "lifecycle and settlement timing": "Abuse lifecycle timing so a guarded transition becomes unsafe.",
        "cross-chain messaging": "Inject or replay a cross-domain message that local checks should reject.",
    }.get(front_name, target_end_state)


def state_transition_targets(front_name: str, terrain: dict, target_contracts: list[str]) -> list[str]:
    domain = terrain_domain(terrain)
    lifecycle_map = domain.get("lifecycle_map", {})
    value_flow = domain.get("value_flow", {})
    targets = []
    if front_name in {"accounting and solvency", "oracle and pricing", "hostile token semantics"}:
        targets.extend(value_flow.get("critical_state_transitions", []))
        targets.extend(terrain["value_system"].get("flows", []))
    if front_name in {"mev and ordering", "lifecycle and settlement timing", "griefing and liveness"}:
        targets.extend(lifecycle_map.get("critical_transitions", []))
        targets.extend(lifecycle_map.get("timing_windows", []))
    if front_name in {"authority and governance", "upgrade and initialization"}:
        targets.extend(terrain["authority_system"].get("admin_authorities", []))
        targets.extend(terrain["authority_system"].get("upgrade_keys", []))
    if front_name in {"composability and imported trust", "cross-chain messaging"}:
        targets.extend(domain.get("trust_graph", {}).get("trust_boundaries", []))
        targets.extend(terrain["integration_surfaces"].get("bridge_dependencies", []))
    targets.extend(target_contracts)
    return unique(targets)[:10]


def candidate_assertion_targets(target_end_state: str, affected_invariants: list[str], contradiction_ids: list[str]) -> list[str]:
    assertions = [target_end_state]
    assertions.extend(f"break {iid}" for iid in affected_invariants)
    assertions.extend(f"resolve tension from {cid}" for cid in contradiction_ids[:3])
    return unique(assertions)


def candidate_falsification_conditions(front_name: str, contradiction_ids: list[str], prerequisites: list[str]) -> list[str]:
    conditions = [
        f"Front {front_name} cannot reach its target end-state after satisfying setup requirements.",
        "The exploit path requires assumptions that cannot be realized in the target workspace.",
    ]
    conditions.extend(f"Contradiction {cid} does not produce an actionable exploit step." for cid in contradiction_ids[:2])
    conditions.extend(f"Prerequisite remains impossible: {item}" for item in prerequisites[:2])
    return unique(conditions)


def proof_plan_state(front_name: str, contradiction_ids: list[str], target_contracts: list[str], target_end_state: str, prerequisites: list[str], affected_invariants: list[str]) -> dict:
    return {
        "variant": "primary",
        "plan_nodes": ["setup", "trigger", "transition", "assertion"],
        "sequence_nodes": unique(target_contracts + contradiction_ids)[:8],
        "assertion_nodes": unique([target_end_state] + affected_invariants)[:6],
        "falsification_nodes": candidate_falsification_conditions(front_name, contradiction_ids, prerequisites)[:4],
    }


def economic_profile(front_name: str, terrain: dict, contradiction_ids: list[str], target_contracts: list[str]) -> dict:
    signals = terrain_signals(terrain)
    domain = terrain_domain(terrain)
    value_flow = domain.get("value_flow", {})
    lifecycle_map = domain.get("lifecycle_map", {})
    trust_graph = domain.get("trust_graph", {})
    capital_terms = 0
    liquidity_terms = 0
    manipulation_terms = 0
    timing_terms = 0

    if front_name == "accounting and solvency":
        capital_terms += len(terrain["value_system"].get("flows", []))
        capital_terms += len(value_flow.get("stores_of_value", []))
        liquidity_terms += len(terrain["value_system"].get("insolvency_surfaces", []))
        liquidity_terms += len(value_flow.get("accounting_pressure_points", []))
    if front_name == "composability and imported trust":
        manipulation_terms += len(terrain["integration_surfaces"].get("oracle_dependencies", []))
        manipulation_terms += len(terrain["integration_surfaces"].get("dex_dependencies", []))
        liquidity_terms += len(trust_graph.get("external_dependencies", []))
    if front_name == "lifecycle and settlement timing":
        timing_terms += len(lifecycle_map.get("timing_windows", []))
        timing_terms += len(terrain["time_and_ordering"].get("queue_processing", []))
        timing_terms += len(terrain["time_and_ordering"].get("delayed_settlement", []))
    if front_name == "authority and governance":
        capital_terms = max(capital_terms - 1, 0)
    if front_name == "upgrade and initialization":
        capital_terms = max(capital_terms - 1, 0)

    contradictions_bonus = len(contradiction_ids)
    target_bonus = min(len(target_contracts), 3)

    capital_score = capital_terms + contradictions_bonus
    liquidity_score = liquidity_terms + contradictions_bonus
    manipulation_score = manipulation_terms + contradictions_bonus
    timing_score = timing_terms + contradictions_bonus

    runtime_economic = signals.get("economic_intensity", "low")
    runtime_timing = signals.get("timing_sensitivity", "low")
    integration_intensity = signals.get("integration_intensity", "low")

    feasibility = 6
    if runtime_economic == "high" and front_name in {"accounting and solvency", "composability and imported trust"}:
        feasibility -= 2
    elif runtime_economic == "medium" and front_name in {"accounting and solvency", "composability and imported trust"}:
        feasibility -= 1
    if runtime_timing == "high" and front_name == "lifecycle and settlement timing":
        feasibility -= 2
    elif runtime_timing == "medium" and front_name == "lifecycle and settlement timing":
        feasibility -= 1
    if integration_intensity == "high" and front_name == "composability and imported trust":
        feasibility -= 1
    feasibility += target_bonus
    feasibility = max(1, min(feasibility, 9))

    def band(score: int) -> str:
        if score >= 6:
            return "high"
        if score >= 3:
            return "medium"
        return "low"

    return {
        "capital_intensity": band(capital_score),
        "liquidity_dependency": band(liquidity_score),
        "manipulation_surface": band(manipulation_score),
        "timing_dependency": band(timing_score),
        "feasibility": feasibility,
        "evidence": unique(
            terrain["value_system"].get("flows", [])
            + terrain["value_system"].get("insolvency_surfaces", [])
            + terrain["integration_surfaces"].get("oracle_dependencies", [])
            + lifecycle_map.get("timing_windows", [])
            + target_contracts
        )[:10],
    }


def build_chain_candidates(fronts: list[AttackFront], terrain: dict, contradictions: list[Contradiction], invariants: list[Invariant], primitives: list[Primitive]) -> list[ChainCandidate]:
    invariant_ids = {invariant.id for invariant in invariants}
    signals = terrain_signals(terrain)
    domain = terrain_domain(terrain)
    contradiction_evidence = contradiction_evidence_map(contradictions)
    primitive_map = primitive_details(primitives)
    candidates = []
    for front in fronts:
        affected_invariants = [iid for iid in FRONT_INVARIANT_HINTS.get(front.name, []) if iid in invariant_ids]
        target_contracts = front_contracts(front.name, terrain)
        contradiction_ids = contradiction_matches(front.name, contradictions)
        supporting_primitives = [pid for pid in front.candidate_ids if pid in primitive_map]
        pressure_signals = unique(front.candidate_ids + contradiction_ids + signals.get("recommended_biases", []))
        prerequisites = [
            "Terrain-enriched review",
            "Board-guided target setup",
            "Trace the critical transition sequence",
        ]
        if signals.get("integration_intensity") in {"medium", "high"} and front.name == "composability and imported trust":
            prerequisites.append("Validate imported trust assumptions against integration graph")
        if signals.get("timing_sensitivity") in {"medium", "high"} and front.name in {"lifecycle and settlement timing", "mev and ordering", "griefing and liveness"}:
            prerequisites.append("Reconstruct ordering-sensitive lifecycle window")
        if signals.get("economic_intensity") in {"medium", "high"} and front.name in {"accounting and solvency", "oracle and pricing"}:
            prerequisites.append("Estimate capital and accounting pressure requirements")
        if front.name == "cross-chain messaging":
            prerequisites.append("Validate message origin and replay assumptions against bridge context")
        target_end_state = FRONT_END_STATES.get(front.name, f"Reach a credible {front.name} failure end-state.")
        hypotheses_tail = domain.get("critical_end_states", {}).get("impact_notes", [])
        exploit_hypothesis = FRONT_HYPOTHESES.get(front.name, f"Drive pressure through the {front.name} front until a broken protocol claim becomes reachable.")
        if hypotheses_tail:
            exploit_hypothesis = exploit_hypothesis + " " + hypotheses_tail[0]
        setup_requirements = unique(prerequisites + [f"Clear blocker: {item}" for item in ["Need source-level validation.", "Need target-specific state setup."]])
        state_targets = state_transition_targets(front.name, terrain, target_contracts)
        assertion_targets = candidate_assertion_targets(target_end_state, affected_invariants, contradiction_ids)
        falsification = candidate_falsification_conditions(front.name, contradiction_ids, prerequisites)
        candidates.append(
            ChainCandidate(
                id=f"candidate-{front.id}",
                title=f"Exploit hypothesis: {front.name}",
                involved_primitives=front.candidate_ids,
                target_end_state=target_end_state,
                blocker_assumptions=["Need source-level validation.", "Need target-specific state setup."],
                execution_medium="foundry",
                prerequisites=prerequisites,
                maturity="plausible",
                affected_invariants=affected_invariants,
                target_contracts=target_contracts,
                exploit_hypothesis=exploit_hypothesis,
                pressure_signals=pressure_signals,
                economic_profile=economic_profile(front.name, terrain, contradiction_ids, target_contracts),
                supporting_contradictions=contradiction_ids,
                supporting_contradiction_evidence={cid: contradiction_evidence.get(cid, []) for cid in contradiction_ids},
                supporting_primitives=supporting_primitives,
                attacker_objective=candidate_objective(front.name, target_end_state),
                setup_requirements=setup_requirements,
                state_transition_targets=state_targets,
                assertion_targets=assertion_targets,
                falsification_conditions=falsification,
                candidate_lineage={"root_front": front.name, "variant": "primary", "parent_candidate": None},
                attempt_history=[],
                open_blockers=["Need source-level validation.", "Need target-specific state setup."],
                resolved_blockers=[],
                proof_plan_state=proof_plan_state(front.name, contradiction_ids, target_contracts, target_end_state, prerequisites, affected_invariants),
            )
        )
    return candidates


def build_proof_queue(candidates: list[ChainCandidate]) -> list[ProofTarget]:
    return [
        ProofTarget(
            candidate_id=candidate.id,
            scaffold_status="pending",
            environment_setup=unique(["Foundry harness", "State preconditions captured from target workspace"] + candidate.setup_requirements),
            success_assertions=unique([candidate.target_end_state] + candidate.assertion_targets),
            blocking_gaps=candidate.open_blockers or candidate.blocker_assumptions,
            plan_nodes=candidate.proof_plan_state.get("plan_nodes", []),
            sequence_nodes=candidate.proof_plan_state.get("sequence_nodes", []),
            assertion_nodes=candidate.proof_plan_state.get("assertion_nodes", []),
            failure_history=candidate.attempt_history,
            current_variant=candidate.candidate_lineage.get("variant", "primary"),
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
    candidates = build_chain_candidates(fronts, terrain, contradictions, invariants, primitives)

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
