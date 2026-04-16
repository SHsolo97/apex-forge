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


SEQUENCE_HINTS = {
    "accounting and solvency": (("deposit", "mint", "borrow"), ("withdraw", "redeem", "settle")),
    "oracle and pricing": (("updateOracle", "setPrice", "poke", "swap"), ("borrow", "liquidate", "redeem", "withdraw")),
    "authority and governance": (("propose", "queue", "execute", "set"), ("upgrade", "pause", "emergency", "sweep")),
    "composability and imported trust": (("swap", "flash", "callback", "execute"), ("withdraw", "settle", "redeem", "liquidate")),
    "hostile token semantics": (("approve", "transfer", "transferFrom", "mint"), ("deposit", "withdraw", "redeem", "settle")),
    "mev and ordering": (("submit", "queue", "bid", "claim"), ("settle", "execute", "liquidate", "swap")),
    "griefing and liveness": (("queue", "claim", "settle", "request"), ("finalize", "withdraw", "complete", "process")),
    "upgrade and initialization": (("initialize", "reinitialize", "upgradeTo"), ("sweep", "set", "transferOwnership")),
    "lifecycle and settlement timing": (("queue", "request", "claim", "rebalance"), ("settle", "finalize", "withdraw", "process")),
    "cross-chain messaging": (("relay", "send", "receive", "deliver"), ("execute", "mint", "unlock", "withdraw")),
}

ASSERTION_HINTS = {
    "inv-accounting": [
        "Assert accounting storage no longer matches asset movement expectations.",
        "Assert total assets, shares, or liabilities move out of sync after the exploit path.",
    ],
    "inv-authority": [
        "Assert an unauthorized caller can reach a privileged state transition.",
        "Assert a role-protected action succeeds without the intended authority boundary.",
    ],
    "inv-integrations": [
        "Assert imported dependency behavior breaks a local safety assumption.",
        "Assert external trust or callback behavior changes protocol state beyond intended bounds.",
    ],
    "inv-lifecycle": [
        "Assert users cannot complete the intended lifecycle after the exploit sequence.",
        "Assert queue, settlement, or timing state becomes irrecoverably skewed.",
    ],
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


def select_candidates(board: dict, rankings: dict, limit: int, excluded_ids: set[str]) -> list[dict]:
    candidate_map = {candidate["id"]: candidate for candidate in board.get("chain_candidates", [])}
    selected = []
    for ranked in rankings.get("ranked_candidates", []):
        candidate = candidate_map.get(ranked["candidate_id"])
        if not candidate:
            continue
        if ranked["candidate_id"] in excluded_ids:
            continue
        if candidate.get("execution_medium") != "foundry":
            continue
        if candidate.get("maturity") == "verified":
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


def build_setup_steps(candidate: dict, resolved_contracts: list[dict]) -> list[str]:
    steps = []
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
    for prerequisite in candidate.get("prerequisites", []):
        steps.append(prerequisite)
    return steps[:8]


def pick_function(functions: list[dict], preferred_markers: tuple[str, ...], fallback_index: int = 0) -> dict | None:
    lowered_markers = tuple(marker.lower() for marker in preferred_markers)
    for fn in functions:
        name = fn["name"].lower()
        if any(marker in name for marker in lowered_markers):
            return fn
    if functions:
        return functions[min(fallback_index, len(functions) - 1)]
    return None


def build_transaction_sequence(candidate: dict, resolved_contracts: list[dict]) -> list[str]:
    fronts = candidate.get("fronts", []) or []
    primary_front = fronts[0] if fronts else None
    openers, closers = SEQUENCE_HINTS.get(primary_front or "", ((), ()))
    steps = ["Establish attacker-controlled baseline state and actor addresses."]

    for contract in resolved_contracts:
        if not contract.get("resolved"):
            steps.append(f"Resolve and bind {contract['name']} before attempting the chain.")
            continue
        functions = contract.get("callable_functions", [])
        opener = pick_function(functions, openers, 0)
        closer = pick_function(functions, closers, 1)
        if opener:
            steps.append(f"Invoke {contract['name']}.{opener['signature']} to open the exploit state transition.")
        else:
            steps.append(f"Construct an attacker-controlled entrypoint against {contract['name']}.")
        if closer and (not opener or closer["signature"] != opener["signature"]):
            steps.append(f"Follow with {contract['name']}.{closer['signature']} to crystallize the end-state.")

    for blocker in candidate.get("blocker_assumptions", [])[:2]:
        steps.append(f"Resolve blocker before final proof hardening: {blocker}")

    steps.append(f"Assert the protocol lands in the target end-state: {candidate.get('target_end_state', 'protocol failure')}")
    deduped = []
    seen = set()
    for step in steps:
        if step in seen:
            continue
        seen.add(step)
        deduped.append(step)
    return deduped[:8]


def build_attack_steps(candidate: dict, resolved_contracts: list[dict], transaction_sequence: list[str]) -> list[str]:
    steps = []
    for contract in resolved_contracts:
        functions = contract.get("callable_functions", [])
        if not functions:
            continue
        suggested = ", ".join(item["name"] for item in functions[:3])
        steps.append(f"Pressure {contract['name']} through callable surfaces such as {suggested}.")
    steps.append(candidate.get("exploit_hypothesis", "Drive the candidate toward its target end-state."))
    steps.extend(transaction_sequence[:4])
    return steps[:8]


def build_assertions(candidate: dict, transaction_sequence: list[str]) -> list[str]:
    end_state = candidate.get("target_end_state", "")
    assertions = [f"Assert the final state proves: {end_state}"] if end_state else []
    for invariant in candidate.get("affected_invariants", []):
        assertions.extend(ASSERTION_HINTS.get(invariant, [f"Break invariant {invariant} under adversarial execution."]))
    if transaction_sequence:
        assertions.append("Assert the exploit path succeeds only after the planned sequence, not from baseline setup alone.")
    deduped = []
    seen = set()
    for assertion in assertions:
        if assertion in seen:
            continue
        seen.add(assertion)
        deduped.append(assertion)
    return deduped[:6] or ["Replace the placeholder assertion with a measurable protocol failure condition."]


def build_manifest_entry(item: dict, test_file: Path, workspace: Path, project_root: Path, resolved_contracts: list[dict]) -> dict:
    candidate = item["candidate"]
    ranking = item["ranking"]
    transaction_sequence = build_transaction_sequence(ranking, resolved_contracts)
    success_assertions = build_assertions(candidate, transaction_sequence)
    return {
        "candidate_id": candidate["id"],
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
        "blocker_assumptions": candidate.get("blocker_assumptions", []),
        "prerequisites": candidate.get("prerequisites", []),
        "setup_steps": build_setup_steps(candidate, resolved_contracts),
        "attack_steps": build_attack_steps(candidate, resolved_contracts, transaction_sequence),
        "success_assertions": success_assertions,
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
        "proof_state": "sequenced-placeholder",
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
        "    address internal attacker;",
        "    address internal victim;",
    ])
    return "\n".join(declarations)


def render_setup_body(manifest_entry: dict) -> str:
    lines = [
        "        attacker = address(0xA11CE);",
        "        victim = address(0xB0B);",
    ]
    for contract in manifest_entry.get("resolved_target_contracts", []):
        if not contract.get("resolved"):
            lines.append(f"        // TODO: locate and bind {contract['name']} from the target workspace.")
            continue
        if contract.get("deployable"):
            lines.append(f"        {camel_case(contract['name'])} = new {contract['name']}();")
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


def render_sequence_functions(manifest_entry: dict) -> str:
    steps = manifest_entry.get("transaction_sequence", [])
    functions = []
    for index, step in enumerate(steps, start=1):
        fn_name = f"_step{index}"
        functions.append(
            f'''    function {fn_name}() internal {{
        // {escape_solidity_string(step)}
        revert AssertionFailed("sequence placeholder: implement {fn_name}");
    }}'''
        )
    return "\n\n".join(functions)


def render_test_contract(item: dict, manifest_entry: dict) -> str:
    candidate = item["candidate"]
    ranking = item["ranking"]
    contract_name = pascal_case(candidate["id"]) + "Test"
    fronts = ", ".join(ranking.get("fronts", [])) or "unclassified"
    targets = ", ".join(candidate.get("target_contracts", [])) or "unknown"
    invariants = ", ".join(candidate.get("affected_invariants", [])) or "unknown"
    candidate_id = escape_solidity_string(candidate["id"])
    target_end_state = escape_solidity_string(candidate.get("target_end_state", ""))
    title = escape_solidity_string(candidate["title"])
    hypothesis = escape_solidity_string(candidate.get("exploit_hypothesis", ""))
    imports = render_imports(manifest_entry.get("resolved_target_contracts", []))
    import_block = f"{imports}\n\n" if imports else ""
    sequence_invocations = "\n".join(
        f"        _step{index}();" for index, _ in enumerate(manifest_entry.get("transaction_sequence", []), start=1)
    ) or "        revert AssertionFailed(\"sequence placeholder: no transaction sequence generated\");"
    assertion_lines = "\n".join(
        f"        // ASSERT: {assertion}" for assertion in manifest_entry.get("success_assertions", [])
    ) or "        // ASSERT: replace with a measurable failure condition"
    return f'''// SPDX-License-Identifier: UNLICENSED
pragma solidity ^0.8.20;

{import_block}error AssertionFailed(string reason);

contract {contract_name} {{
    string internal constant CANDIDATE_ID = "{candidate_id}";
    string internal constant TARGET_END_STATE = "{target_end_state}";

{render_declarations(manifest_entry.get("resolved_target_contracts", []))}

    function setUp() public {{
        // Target candidate: {candidate_id}
        // Title: {title}
        // Ranked fronts: {fronts}
        // Target contracts: {targets}
        // Affected invariants: {invariants}
        // Expected end-state: {target_end_state}
        // Exploit hypothesis: {hypothesis}
{render_setup_body(manifest_entry)}
    }}

    function test_ExploitPath() public {{
        // Attack pressure plan:
{render_comment_block(manifest_entry.get("attack_steps", []))}

        // Transaction sequence:
{render_comment_block(manifest_entry.get("transaction_sequence", []))}

{sequence_invocations}

        // Success assertions to replace placeholder logic:
{assertion_lines}
        revert AssertionFailed("assertion placeholder: implement protocol end-state checks");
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
                "These tests are generated proof harnesses. They resolve real target contract files when possible, seed setup guidance from candidate structure, synthesize a contradiction-shaped transaction sequence, and fail with explicit step/assertion placeholders until the exploit path is implemented.",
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
    selected = select_candidates(board, rankings, args.top, set(args.exclude_candidate))
    discovered = discover_contracts(workspace)

    tests_dir = output_dir / "test"
    tests_dir.mkdir(parents=True, exist_ok=True)
    write_foundry_project(output_dir, workspace)

    manifest_entries = []
    for item in selected:
        resolved_contracts = resolve_target_contracts(item["candidate"], workspace, output_dir, discovered)
        contract_name = pascal_case(item["candidate"]["id"]) + "Test"
        test_file = tests_dir / f"{contract_name}.t.sol"
        manifest_entry = build_manifest_entry(item, test_file.relative_to(output_dir), workspace, output_dir, resolved_contracts)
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
