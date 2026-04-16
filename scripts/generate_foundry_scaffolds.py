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


def build_attack_steps(candidate: dict, resolved_contracts: list[dict]) -> list[str]:
    steps = []
    for contract in resolved_contracts:
        functions = contract.get("callable_functions", [])
        if not functions:
            continue
        suggested = ", ".join(item["name"] for item in functions[:3])
        steps.append(f"Pressure {contract['name']} through callable surfaces such as {suggested}.")
    steps.append(candidate.get("exploit_hypothesis", "Drive the candidate toward its target end-state."))
    steps.extend(candidate.get("blocker_assumptions", []))
    return steps[:8]


def build_assertions(candidate: dict) -> list[str]:
    end_state = candidate.get("target_end_state", "")
    assertions = [end_state] if end_state else []
    for invariant in candidate.get("affected_invariants", []):
        assertions.append(f"Break invariant {invariant} under adversarial execution.")
    if not assertions:
        assertions.append("Replace the placeholder assertion with a measurable protocol failure condition.")
    return assertions[:6]


def build_manifest_entry(item: dict, test_file: Path, workspace: Path, project_root: Path, resolved_contracts: list[dict]) -> dict:
    candidate = item["candidate"]
    ranking = item["ranking"]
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
        "attack_steps": build_attack_steps(candidate, resolved_contracts),
        "success_assertions": build_assertions(candidate),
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
        "transaction_sequence": [
            "set up protocol state",
            "construct attacker path",
            "execute exploit sequence",
            "assert protocol-failure end-state",
        ],
        "proof_state": "target-aware-placeholder",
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
    return "\n".join(declarations) or "    address internal target;"


def render_setup_body(manifest_entry: dict) -> str:
    lines = []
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
    return "\n".join(lines) or "        // TODO: populate target-aware setup."


def render_attack_comments(manifest_entry: dict) -> str:
    lines = []
    for step in manifest_entry.get("attack_steps", []):
        lines.append(f"        // - {step}")
    return "\n".join(lines) or "        // - build the exploit sequence from the candidate hypothesis"


def render_assertion_comments(manifest_entry: dict) -> str:
    lines = []
    for assertion in manifest_entry.get("success_assertions", []):
        lines.append(f"        // - {assertion}")
    return "\n".join(lines) or "        // - replace with a measurable failure condition"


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
{render_attack_comments(manifest_entry)}

        // Success assertions to replace the placeholder branch:
{render_assertion_comments(manifest_entry)}

        _placeholder();
    }}

    function _placeholder() internal pure {{
        revert AssertionFailed("proof scaffold placeholder: implement exploit sequence");
    }}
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
                "These tests are generated proof harnesses. They resolve real target contract files when possible, seed setup guidance from candidate structure, and fail with an explicit placeholder assertion until the exploit path is implemented.",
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
