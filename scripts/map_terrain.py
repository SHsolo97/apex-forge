#!/usr/bin/env python3
"""Inspect a Web3 workspace and emit a terrain JSON report.

This keeps the current apex-forge compatibility fields while adding the same
stronger terrain objects apex-auditor uses for Web3 terrain dissection.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from models import (
    AuthoritySystem,
    ContractSurface,
    IntegrationSurfaces,
    TimeAndOrdering,
    ValueSystem,
    WorkspaceProfile,
    write_json,
)


CONTRACT_RE = re.compile(r"\b(?:abstract\s+)?contract\s+([A-Za-z_][A-Za-z0-9_]*)")
FUNCTION_RE = re.compile(r"\bfunction\s+([A-Za-z_][A-Za-z0-9_]*)")
IMPORT_RE = re.compile(r'import\s+[^"\n]*"([^"]+)"')

FILE_GLOBS = {
    "solidity": "*.sol",
    "vyper": "*.vy",
    "typescript": "*.ts",
    "tsx": "*.tsx",
    "javascript": "*.js",
    "jsx": "*.jsx",
    "python": "*.py",
    "rust": "*.rs",
    "go": "*.go",
    "java": "*.java",
}

BUILD_MARKERS = {
    "foundry": "foundry.toml",
    "hardhat": "hardhat.config.ts",
    "hardhat-js": "hardhat.config.js",
    "brownie": "brownie-config.yaml",
    "truffle": "truffle-config.js",
    "npm": "package.json",
}

WEB3_KEYWORDS = [
    "oracle",
    "vault",
    "router",
    "pool",
    "swap",
    "rebalance",
    "auction",
    "treasury",
    "govern",
    "bridge",
    "stake",
    "reward",
    "token",
]

PRIVILEGE_PATTERNS = [
    "onlyowner",
    "onlygov",
    "governor",
    "admin",
    "pauser",
    "timelock",
    "initializer",
    "upgrade",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", help="Path to the target Web3 workspace.")
    parser.add_argument(
        "--output",
        help="Path to write terrain JSON. Defaults to <workspace>/.apex/terrain.json.",
    )
    return parser.parse_args()


def count_files(root: Path, pattern: str) -> int:
    return sum(1 for _ in root.rglob(pattern))


def language_counts(root: Path) -> dict[str, int]:
    return {name: count_files(root, pattern) for name, pattern in FILE_GLOBS.items()}


def detect_build_systems(root: Path) -> list[str]:
    return sorted(name for name, marker in BUILD_MARKERS.items() if (root / marker).exists())


def detect_build_system(workspace: Path) -> str:
    builds = detect_build_systems(workspace)
    if "foundry" in builds:
        return "foundry"
    if "hardhat" in builds or "hardhat-js" in builds:
        return "hardhat"
    if "npm" in builds:
        return "node"
    return "unknown"


def detect_repo_shape(root: Path) -> str:
    package_jsons = list(root.rglob("package.json"))
    foundry_files = list(root.rglob("foundry.toml"))
    build_markers = len(package_jsons) + len(foundry_files)
    if build_markers >= 3:
        return "multi-package"
    if any((root / name).exists() for name in ("apps", "packages", "services", "contracts")):
        return "monorepo"
    return "single-repo"


def keyword_hits(root: Path, keywords: list[str], suffixes: tuple[str, ...]) -> Counter:
    hits: Counter[str] = Counter()
    for path in root.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in suffixes:
            continue
        lowered = path.name.lower()
        for keyword in keywords:
            if keyword in lowered:
                hits[keyword] += 1
    return hits


def collect_runtime_surfaces(root: Path, builds: list[str]) -> list[str]:
    surfaces = set()
    if list(root.rglob("*.sol")):
        surfaces.add("evm-contracts")
    if list(root.rglob("script/*.sol")) or list(root.rglob("deploy/*.ts")):
        surfaces.add("deployment")
    if "npm" in builds:
        surfaces.add("sdk-or-frontend")
    if list(root.rglob("test/**/*.sol")):
        surfaces.add("forge-tests")
    return sorted(surfaces)


def derive_scores(counts: dict[str, int], keyword_hits_map: dict[str, int], builds: list[str]) -> dict[str, int]:
    integration_score = keyword_hits_map.get("oracle", 0) + keyword_hits_map.get("bridge", 0) + keyword_hits_map.get("router", 0) + keyword_hits_map.get("swap", 0)
    timing_score = keyword_hits_map.get("auction", 0) + keyword_hits_map.get("rebalance", 0) + keyword_hits_map.get("reward", 0)
    return {
        "width_score": counts.get("solidity", 0) + len(builds) + sum(keyword_hits_map.values()),
        "logic_score": counts.get("solidity", 0) * 2 + keyword_hits_map.get("vault", 0) + keyword_hits_map.get("router", 0),
        "integration_score": integration_score,
        "timing_score": timing_score,
        "economic_score": keyword_hits_map.get("vault", 0) + keyword_hits_map.get("pool", 0) + keyword_hits_map.get("swap", 0) + keyword_hits_map.get("treasury", 0),
        "proof_score": counts.get("solidity", 0) + integration_score + timing_score,
    }


def recommended_biases(counts: dict[str, int], scores: dict[str, int]) -> list[str]:
    biases = []
    if scores["economic_score"] >= 4:
        biases.append("economics-heavy")
    if scores["integration_score"] >= 4:
        biases.append("integration-heavy")
    if scores["timing_score"] >= 3:
        biases.append("lifecycle-heavy")
    if counts.get("solidity", 0) >= 12:
        biases.append("swarm-positive")
    return biases


def bucket(score: int, low: int, high: int) -> str:
    if score >= high:
        return "high"
    if score >= low:
        return "medium"
    return "low"


def build_runtime_signals(root: Path, builds: list[str]) -> dict:
    counts = language_counts(root)
    hits = keyword_hits(root, WEB3_KEYWORDS, (".sol", ".vy", ".ts", ".tsx", ".js", ".jsx", ".py"))
    scores = derive_scores(counts, dict(hits), builds)
    return {
        "complexity_width": bucket(scores["width_score"], 8, 20),
        "logic_density": bucket(scores["logic_score"], 4, 10),
        "economic_intensity": bucket(scores["economic_score"], 2, 6),
        "integration_intensity": bucket(scores["integration_score"], 2, 6),
        "timing_sensitivity": bucket(scores["timing_score"], 2, 5),
        "proof_difficulty": bucket(scores["proof_score"], 6, 14),
        "recommended_biases": recommended_biases(counts, scores),
        "raw_scores": scores,
    }


def read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except Exception:
        return {}


def extract_dependencies(root: Path) -> dict:
    dependencies: dict[str, list[str]] = {"package_managers": [], "dependencies": [], "dev_dependencies": []}
    package_json = root / "package.json"
    if package_json.exists():
        data = read_json(package_json)
        dependencies["package_managers"].append("npm")
        dependencies["dependencies"] = sorted((data.get("dependencies") or {}).keys())
        dependencies["dev_dependencies"] = sorted((data.get("devDependencies") or {}).keys())
    foundry = root / "foundry.toml"
    if foundry.exists():
        dependencies["package_managers"].append("foundry")
    return {
        "package_managers": sorted(dict.fromkeys(dependencies["package_managers"])),
        "dependencies": sorted(dict.fromkeys(dependencies["dependencies"]))[:200],
        "dev_dependencies": sorted(dict.fromkeys(dependencies["dev_dependencies"]))[:200],
    }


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
    dependencies = extract_dependencies(workspace)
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
        dependencies=dependencies["dependencies"],
    )


def extract_privilege_surface(root: Path) -> dict:
    hits = []
    suffixes = {".sol", ".vy", ".ts", ".tsx", ".js", ".jsx", ".py", ".go"}
    for path in root.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in suffixes:
            continue
        text = path.read_text(errors="ignore")[:20000]
        lowered = text.lower()
        matched = [pat for pat in PRIVILEGE_PATTERNS if pat in lowered]
        if matched:
            hits.append({"file": str(path.relative_to(root)), "matched_terms": matched[:12]})
    return {
        "domain": "web3",
        "files": hits[:200],
        "hot_terms": sorted(dict.fromkeys(term for item in hits for term in item["matched_terms"])),
    }


def extract_topology(root: Path) -> dict:
    contracts = []
    imports = Counter()
    public_functions = 0
    external_calls = 0
    for path in root.rglob("*.sol"):
        text = path.read_text(errors="ignore")[:20000]
        names = re.findall(r"\b(contract|library|interface)\s+([A-Za-z0-9_]+)", text)
        functions = re.findall(r"\bfunction\s+([A-Za-z0-9_]+)\s*\(", text)
        public_functions += sum(1 for line in re.findall(r"\bfunction\s+[A-Za-z0-9_]+\s*\([^)]*\)\s*([^{;]*)", text) if any(x in line for x in ("public", "external")))
        external_calls += text.count(".call(") + text.count(".delegatecall(") + text.count(".staticcall(")
        for imp in re.findall(r'import\s+["\']([^"\']+)["\']', text):
            imports[imp] += 1
        if names:
            contracts.append(
                {
                    "file": str(path.relative_to(root)),
                    "declared_types": [name for _, name in names],
                    "function_count": len(functions),
                }
            )
    return {
        "kind": "web3",
        "contracts": contracts[:200],
        "import_edges": [{"target": k, "count": v} for k, v in imports.most_common(50)],
        "public_function_count": public_functions,
        "low_level_call_count": external_calls,
    }


def build_domain_terrain(root: Path) -> dict[str, dict]:
    hits = keyword_hits(root, WEB3_KEYWORDS, (".sol", ".vy", ".ts", ".tsx", ".js", ".jsx", ".py"))
    stores = []
    if hits["vault"] or hits["treasury"] or hits["pool"]:
        stores.extend(["vault-balances", "pool-reserves"])
    if hits["token"] or hits["stake"] or hits["reward"]:
        stores.extend(["token-supply-accounting", "share-reward-state"])
    entry = []
    if hits["swap"] or hits["router"]:
        entry.append("swap-or-routing-entrypoints")
    if hits["vault"]:
        entry.append("deposit-mint-entrypoints")
    if hits["auction"] or hits["rebalance"]:
        entry.append("auction-or-rebalance-entrypoints")
    exit_points = []
    if hits["vault"]:
        exit_points.append("withdraw-redeem-paths")
    if hits["reward"]:
        exit_points.append("reward-claim-paths")
    value_flow = {
        "stores_of_value": stores,
        "value_entry_points": entry,
        "value_exit_points": exit_points,
        "critical_state_transitions": [
            "accounting-updates",
            "privileged-parameter-changes",
            "lifecycle-phase-transitions",
        ],
        "loss_modes": [
            "asset-drain",
            "insolvency",
            "unfair-mint-or-redemption",
            "permanent-liveness-loss",
        ],
    }
    return {
        "value_flow": value_flow,
        "trust_graph": {
            "trusted_actors": ["admin", "governance", "keepers"],
            "assumed_honest_components": ["oracle", "token", "router"],
            "external_dependencies": [k for k, v in hits.items() if v and k in {"oracle", "bridge", "router", "swap"}],
            "trust_boundaries": [
                "external-tokens",
                "oracles-and-price-sources",
                "governance-or-admin-control",
                "cross-contract-callbacks",
            ],
            "likely_trust_lies": [
                "tokens-behave-like-standard-erc20",
                "oracles-remain-fresh-and-honest",
                "privileged-actors-are-benign",
            ],
        },
        "authority_graph": {
            "privileged_roles": ["owner", "admin", "governor", "keeper"],
            "privileged_actions": [
                "parameter-updates",
                "pause-or-unpause",
                "upgrade-or-initialize",
                "auction-or-rebalance-control",
            ],
            "upgrade_or_admin_paths": ["proxy-admin", "initializers", "governance-execution"],
            "delegated_power_edges": ["keeper-execution", "external-router-calls", "oracle-dependency"],
        },
        "integration_graph": {
            "internal_components": ["contracts", "libraries", "deployment-scripts"],
            "external_components": [k for k, v in hits.items() if v and k in {"oracle", "bridge", "router", "swap", "token"}],
            "high_risk_edges": ["token-callbacks", "oracle-reads", "router-or-pool-calls", "governance-execution"],
            "callback_or_reentry_edges": ["token-transfer-hooks", "router-callbacks"],
            "ordering_sensitive_edges": ["auction-bids", "reward-claim-timing", "rebalance-steps"],
        },
        "lifecycle_map": {
            "phases": ["deploy", "initialize", "active", "privileged-maintenance"],
            "critical_transitions": value_flow["critical_state_transitions"],
            "initialization_risks": ["unprotected-initializer", "misconfigured-admin", "bad-deployment-params"],
            "timing_windows": ["auction-window", "reward-accrual-window", "oracle-update-window"],
            "async_or_delayed_paths": ["governance-timelock", "epoch-reward-processing"],
        },
        "state_hotspots": {
            "critical_state_objects": value_flow["stores_of_value"] + ["privileged-config", "lifecycle-state"],
            "fragile_invariants": [
                "assets-liabilities-align",
                "share-accounting-remains-fair",
                "privileged-actions-preserve-safety",
            ],
            "accounting_pressure_points": ["mint-burn-math", "reward-accrual", "oracle-priced-actions"],
            "mutation_hotspots": ["rebalance-logic", "governance-parameter-updates", "settlement-paths"],
        },
        "critical_end_states": {
            "end_states": ["asset-drain", "insolvency", "permanent-griefing", "governance-capture"],
            "required_preconditions": [
                "value-bearing-state-mutable",
                "timing-or-integration-lever",
                "insufficient-privilege-or-accounting-enforcement",
            ],
            "likely_attack_classes": [
                "accounting-exploit",
                "oracle-or-mev-manipulation",
                "privilege-abuse",
                "lifecycle-or-reentrancy-chain",
            ],
            "impact_notes": ["Focus on composition, economics, and proof-bearing exploitability."],
        },
    }


def build_target_profile(root: Path, builds: list[str]) -> dict:
    counts = language_counts(root)
    return {
        "target_name": root.name,
        "dominant_domain": "web3",
        "secondary_domains": [],
        "repo_shape": detect_repo_shape(root),
        "build_systems": builds,
        "runtime_surfaces": collect_runtime_surfaces(root, builds),
        "notes": [
            "Generated by terrain dissection.",
            f"Language counts: {counts}",
        ],
    }


def main() -> None:
    args = parse_args()
    workspace = Path(args.workspace).resolve()
    output = Path(args.output).resolve() if args.output else workspace / ".apex" / "terrain.json"
    builds = detect_build_systems(workspace)
    contracts = scan_contracts(workspace)

    report = {
        "workspace_profile": build_workspace_profile(workspace),
        "contracts": contracts,
        "value_system": build_value_system(contracts),
        "authority_system": build_authority_system(contracts),
        "integration_surfaces": build_integrations(contracts),
        "time_and_ordering": build_time_and_ordering(contracts),
        "target_profile": build_target_profile(workspace, builds),
        "runtime_signals": build_runtime_signals(workspace, builds),
        "dependency_inventory": extract_dependencies(workspace),
        "topology": extract_topology(workspace),
        "privilege_surface": extract_privilege_surface(workspace),
        "domain_terrain": build_domain_terrain(workspace),
        "notes": [
            "terrain dissection adapted directly from apex-auditor web3 terrain extraction",
            "tooling-first structural pass",
        ],
    }
    write_json(output, report)
    print(output)


if __name__ == "__main__":
    main()
