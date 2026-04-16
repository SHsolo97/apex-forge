#!/usr/bin/env python3
"""Inspect a Web3 workspace and emit a terrain JSON report."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from models import (
    AuthoritySystem,
    ContractSurface,
    IntegrationSurfaces,
    TerrainReport,
    TimeAndOrdering,
    ValueSystem,
    WorkspaceProfile,
    write_json,
)


CONTRACT_RE = re.compile(r"\b(?:abstract\s+)?contract\s+([A-Za-z_][A-Za-z0-9_]*)")
FUNCTION_RE = re.compile(r"\bfunction\s+([A-Za-z_][A-Za-z0-9_]*)")
IMPORT_RE = re.compile(r'import\s+[^"\n]*"([^"]+)"')


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", help="Path to the target Web3 workspace.")
    parser.add_argument(
        "--output",
        help="Path to write terrain JSON. Defaults to <workspace>/.apex/terrain.json.",
    )
    return parser.parse_args()


def detect_build_system(workspace: Path) -> str:
    if (workspace / "foundry.toml").exists():
        return "foundry"
    if (workspace / "hardhat.config.ts").exists() or (workspace / "hardhat.config.js").exists():
        return "hardhat"
    if (workspace / "package.json").exists():
        return "node"
    return "unknown"


def load_dependencies(workspace: Path) -> list[str]:
    package_json = workspace / "package.json"
    if not package_json.exists():
        return []
    try:
        data = json.loads(package_json.read_text())
    except json.JSONDecodeError:
        return ["package.json:unparseable"]
    deps: dict[str, str] = {}
    deps.update(data.get("dependencies", {}))
    deps.update(data.get("devDependencies", {}))
    return sorted(deps)


def classify_role(name: str) -> str:
    lowered = name.lower()
    if "vault" in lowered:
        return "vault"
    if "router" in lowered:
        return "router"
    if "oracle" in lowered:
        return "oracle"
    if "govern" in lowered or "timelock" in lowered:
        return "governance"
    if "token" in lowered or lowered.endswith("erc20"):
        return "token"
    if "bridge" in lowered:
        return "bridge"
    return "protocol"


def detect_upgradeability(source: str) -> str:
    lowered = source.lower()
    if "uups" in lowered:
        return "uups"
    if "transparentupgradeableproxy" in lowered or "erc1967" in lowered:
        return "transparent-or-erc1967"
    if "initializer" in lowered or "reinitializer" in lowered:
        return "proxy-initializable"
    return "direct-or-unknown"


def collect_privileged_entrypoints(source: str) -> list[str]:
    privileged = []
    matches = list(FUNCTION_RE.finditer(source))
    for index, match in enumerate(matches):
        fn = match.group(1)
        start = match.start()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(source)
        fn_window = source[start:end]
        if re.search(r"\bonly(?:Owner|Admin|Govern|Role)\b", fn_window):
            privileged.append(fn)
    return sorted(set(privileged))


def collect_trust_imports(source: str) -> list[str]:
    imports = IMPORT_RE.findall(source)
    lowered = source.lower()
    markers = []
    if "chainlink" in lowered:
        markers.append("chainlink")
    if "uniswap" in lowered:
        markers.append("uniswap")
    if "aave" in lowered:
        markers.append("aave")
    if "wormhole" in lowered or "layerzero" in lowered:
        markers.append("cross-chain-messaging")
    if "erc777" in lowered:
        markers.append("erc777")
    if "permit" in lowered or "signature" in lowered:
        markers.append("signature-based-trust")
    return sorted(set(imports + markers))


def summarize_responsibilities(source: str) -> tuple[list[str], list[str]]:
    lowered = source.lower()
    state = []
    value = []
    for marker, label in (
        ("mapping(", "mappings"),
        ("struct ", "structured state"),
        ("checkpoint", "checkpointing"),
        ("queue", "queue state"),
        ("oracle", "oracle-backed state"),
    ):
        if marker in lowered:
            state.append(label)
    for marker, label in (
        ("deposit", "deposit flow"),
        ("withdraw", "withdraw flow"),
        ("borrow", "borrow flow"),
        ("repay", "repay flow"),
        ("liquidat", "liquidation flow"),
        ("mint", "mint flow"),
        ("burn", "burn flow"),
        ("fee", "fee flow"),
        ("reward", "reward flow"),
        ("settle", "settlement flow"),
    ):
        if marker in lowered:
            value.append(label)
    return sorted(set(state)), sorted(set(value))


def scan_contracts(workspace: Path) -> list[ContractSurface]:
    contracts: list[ContractSurface] = []
    for path in sorted(workspace.rglob("*.sol")):
        if any(part in {".git", "node_modules", "lib", "cache", "out"} for part in path.parts):
            continue
        source = path.read_text(errors="ignore")
        names = CONTRACT_RE.findall(source)
        if not names:
            continue
        state_responsibilities, value_responsibilities = summarize_responsibilities(source)
        privileged_entrypoints = collect_privileged_entrypoints(source)
        trust_imports = collect_trust_imports(source)
        for name in names:
            contracts.append(
                ContractSurface(
                    name=name,
                    source_path=str(path.relative_to(workspace)),
                    role=classify_role(name),
                    upgradeability_model=detect_upgradeability(source),
                    privileged_entrypoints=privileged_entrypoints,
                    state_responsibilities=state_responsibilities,
                    value_responsibilities=value_responsibilities,
                    trust_imports=trust_imports,
                )
            )
    return contracts


def build_value_system(contracts: list[ContractSurface]) -> ValueSystem:
    return ValueSystem(
        assets=sorted({contract.name for contract in contracts if contract.role == "token"}),
        accounting_units=sorted({contract.name for contract in contracts if contract.role in {"vault", "token"}}),
        flows=sorted({flow for contract in contracts for flow in contract.value_responsibilities}),
        fee_surfaces=sorted({contract.name for contract in contracts if "fee flow" in contract.value_responsibilities}),
        insolvency_surfaces=sorted(
            {
                contract.name
                for contract in contracts
                if contract.role in {"vault", "protocol"} and any(
                    flow in contract.value_responsibilities
                    for flow in ("borrow flow", "withdraw flow", "settlement flow")
                )
            }
        ),
    )


def build_authority_system(contracts: list[ContractSurface]) -> AuthoritySystem:
    return AuthoritySystem(
        admin_authorities=sorted({contract.name for contract in contracts if contract.privileged_entrypoints}),
        governance_authorities=sorted({contract.name for contract in contracts if contract.role == "governance"}),
        operator_roles=sorted(
            {
                contract.name
                for contract in contracts
                if any(label in contract.value_responsibilities for label in ("liquidation flow", "reward flow", "settlement flow"))
            }
        ),
        upgrade_keys=sorted({contract.name for contract in contracts if contract.upgradeability_model != "direct-or-unknown"}),
        emergency_powers=sorted(
            {contract.name for contract in contracts if any(fn.lower().startswith(("pause", "unpause")) for fn in contract.privileged_entrypoints)}
        ),
    )


def build_integrations(contracts: list[ContractSurface]) -> IntegrationSurfaces:
    imports = {contract.name: contract.trust_imports for contract in contracts}
    return IntegrationSurfaces(
        oracle_dependencies=sorted(name for name, items in imports.items() if any("chainlink" in item.lower() or "oracle" in item.lower() for item in items)),
        dex_dependencies=sorted(name for name, items in imports.items() if any("uniswap" in item.lower() for item in items)),
        lending_dependencies=sorted(name for name, items in imports.items() if any("aave" in item.lower() for item in items)),
        bridge_dependencies=sorted(name for name, items in imports.items() if any("cross-chain" in item.lower() or "wormhole" in item.lower() or "layerzero" in item.lower() for item in items)),
        signer_dependencies=sorted(name for name, items in imports.items() if any("signature" in item.lower() or "permit" in item.lower() for item in items)),
        callback_surfaces=sorted(name for name, items in imports.items() if any("erc777" in item.lower() for item in items)),
    )


def build_time_and_ordering(contracts: list[ContractSurface]) -> TimeAndOrdering:
    def match(*terms: str) -> list[str]:
        hits = []
        for contract in contracts:
            blob = " ".join(contract.state_responsibilities + contract.value_responsibilities + contract.privileged_entrypoints).lower()
            if any(term in blob for term in terms):
                hits.append(contract.name)
        return sorted(set(hits))

    return TimeAndOrdering(
        epoch_boundaries=match("epoch", "round"),
        queue_processing=match("queue"),
        delayed_settlement=match("settlement"),
        accrual_cadence=match("reward"),
        liquidation_windows=match("liquidation"),
        oracle_freshness=match("oracle"),
        mempool_sensitivity=match("router", "liquidation", "settlement"),
    )


def build_workspace_profile(workspace: Path) -> WorkspaceProfile:
    build_system = detect_build_system(workspace)
    dependencies = load_dependencies(workspace)
    chain_assumptions = ["evm"]
    if build_system == "foundry":
        chain_assumptions.append("foundry-first")
    deployment_assumptions = []
    if (workspace / "script").exists() or (workspace / "broadcast").exists():
        deployment_assumptions.append("deployment-scripts-present")
    return WorkspaceProfile(
        workspace_path=str(workspace),
        project_type="web3",
        build_system=build_system,
        foundry_available=build_system == "foundry",
        chain_assumptions=chain_assumptions,
        deployment_assumptions=deployment_assumptions,
        dependencies=dependencies,
    )


def main() -> None:
    args = parse_args()
    workspace = Path(args.workspace).resolve()
    output = Path(args.output).resolve() if args.output else workspace / ".apex" / "terrain.json"
    contracts = scan_contracts(workspace)
    report = TerrainReport(
        workspace_profile=build_workspace_profile(workspace),
        contracts=contracts,
        value_system=build_value_system(contracts),
        authority_system=build_authority_system(contracts),
        integration_surfaces=build_integrations(contracts),
        time_and_ordering=build_time_and_ordering(contracts),
        notes=["heuristic terrain scan", "tooling-first structural pass"],
    )
    write_json(output, report)
    print(output)


if __name__ == "__main__":
    main()
