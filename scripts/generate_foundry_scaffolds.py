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


FALLBACK_FUNCTION_MARKERS = {
    "setup": ("init", "configure", "seed", "set", "create"),
    "trigger": ("deposit", "mint", "borrow", "queue", "request", "update", "swap", "relay"),
    "transition": ("withdraw", "redeem", "settle", "execute", "liquidate", "claim", "finalize", "unlock"),
    "assertion": (),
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


def unique(items: list[str]) -> list[str]:
    seen = set()
    result = []
    for item in items:
        if not item or item in seen:
            continue
        seen.add(item)
        result.append(item)
    return result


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
    steps.extend(candidate.get("setup_requirements", []))
    steps.extend(candidate.get("prerequisites", []))
    return unique(steps)[:12]


def pick_function(functions: list[dict], preferred_markers: tuple[str, ...], fallback_index: int = 0) -> dict | None:
    lowered_markers = tuple(marker.lower() for marker in preferred_markers)
    for fn in functions:
        name = fn["name"].lower()
        if any(marker in name for marker in lowered_markers):
            return fn
    if functions:
        return functions[min(fallback_index, len(functions) - 1)]
    return None


def stage_from_text(text: str) -> str:
    lowered = text.lower()
    if any(term in lowered for term in ("setup", "bind", "deploy", "fixture", "precondition", "baseline")):
        return "setup"
    if any(term in lowered for term in ("assert", "prove", "final state", "break ", "resolve tension")):
        return "assertion"
    if any(term in lowered for term in ("transition", "settle", "withdraw", "redeem", "execute", "liquidate", "claim", "unlock")):
        return "transition"
    return "trigger"


def sequence_step_from_state_target(target: str, resolved_contracts: list[dict]) -> str:
    lowered_target = target.lower()
    for contract in resolved_contracts:
        contract_name = contract.get("name", "")
        functions = contract.get("callable_functions", [])
        if contract_name and contract_name.lower() in lowered_target:
            fn = pick_function(functions, FALLBACK_FUNCTION_MARKERS["trigger"], 0)
            if fn:
                return f"Use {contract_name}.{fn['signature']} to begin driving the state target `{target}`."
            return f"Drive the `{target}` state target through {contract_name}."
        for fn in functions:
            if fn["name"].lower() in lowered_target:
                return f"Invoke {contract_name}.{fn['signature']} to satisfy state target `{target}`."
    return f"Construct a transition that satisfies state target `{target}`."


def sequence_step_from_contradiction(contradiction_id: str, evidence: list[str], resolved_contracts: list[dict]) -> str:
    evidence_text = " ".join(evidence).lower()
    for contract in resolved_contracts:
        for fn in contract.get("callable_functions", []):
            if fn["name"].lower() in evidence_text:
                return f"Pressure contradiction `{contradiction_id}` through {contract['name']}.{fn['signature']} using evidence-backed state shaping."
    if evidence:
        return f"Pressure contradiction `{contradiction_id}` using evidence surfaces: {', '.join(evidence[:3])}."
    return f"Pressure contradiction `{contradiction_id}` directly in the exploit sequence."


def build_transaction_sequence(candidate: dict, resolved_contracts: list[dict]) -> list[str]:
    steps = []
    steps.append("Establish attacker-controlled baseline state and actor addresses.")
    for requirement in candidate.get("setup_requirements", [])[:4]:
        steps.append(f"Satisfy setup requirement: {requirement}")
    for contradiction_id in candidate.get("supporting_contradictions", [])[:3]:
        evidence = candidate.get("supporting_contradiction_evidence", {}).get(contradiction_id, [])
        steps.append(sequence_step_from_contradiction(contradiction_id, evidence, resolved_contracts))
    for target in candidate.get("state_transition_targets", [])[:4]:
        steps.append(sequence_step_from_state_target(target, resolved_contracts))
    if not candidate.get("supporting_contradictions") and not candidate.get("state_transition_targets"):
        for contract in resolved_contracts[:2]:
            fn = pick_function(contract.get("callable_functions", []), FALLBACK_FUNCTION_MARKERS["trigger"], 0)
            if fn:
                steps.append(f"Invoke {contract['name']}.{fn['signature']} to open the exploit state transition.")
    steps.append(f"Assert the protocol lands in the target end-state: {candidate.get('target_end_state', 'protocol failure')}")
    return unique(steps)[:10]


def build_attack_steps(candidate: dict, resolved_contracts: list[dict], transaction_sequence: list[str]) -> list[str]:
    steps = []
    steps.append(candidate.get("attacker_objective") or candidate.get("exploit_hypothesis", "Drive the candidate toward its target end-state."))
    for primitive_id in candidate.get("supporting_primitives", [])[:4]:
        steps.append(f"Use primitive `{primitive_id}` as part of the exploit chain.")
    for contradiction_id in candidate.get("supporting_contradictions", [])[:3]:
        steps.append(f"Collapse contradiction `{contradiction_id}` before attempting end-state extraction.")
    steps.extend(transaction_sequence[:4])
    return unique(steps)[:10]


def build_assertions(candidate: dict, transaction_sequence: list[str]) -> list[str]:
    assertions = []
    assertions.extend(candidate.get("assertion_targets", []))
    assertions.extend(candidate.get("falsification_conditions", [])[:2])
    if transaction_sequence:
        assertions.append("Assert the exploit path succeeds only after the planned sequence, not from baseline setup alone.")
    if not assertions:
        assertions.append("Replace the placeholder assertion with a measurable protocol failure condition.")
    return unique(assertions)[:8]


def proof_plan_state(candidate: dict, transaction_sequence: list[str], success_assertions: list[str]) -> dict:
    existing = dict(candidate.get("proof_plan_state", {}))
    existing["plan_nodes"] = existing.get("plan_nodes", ["setup", "trigger", "transition", "assertion"])
    existing["sequence_nodes"] = unique(existing.get("sequence_nodes", []) + transaction_sequence)
    existing["assertion_nodes"] = unique(existing.get("assertion_nodes", []) + success_assertions)
    return existing


def build_manifest_entry(item: dict, test_file: Path, workspace: Path, project_root: Path, resolved_contracts: list[dict]) -> dict:
    candidate = item["candidate"]
    ranking = item["ranking"]
    transaction_sequence = build_transaction_sequence(candidate, resolved_contracts)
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
        "attacker_objective": candidate.get("attacker_objective", ""),
        "supporting_contradictions": candidate.get("supporting_contradictions", []),
        "supporting_contradiction_evidence": candidate.get("supporting_contradiction_evidence", {}),
        "supporting_primitives": candidate.get("supporting_primitives", []),
        "blocker_assumptions": candidate.get("blocker_assumptions", []),
        "open_blockers": candidate.get("open_blockers", []),
        "resolved_blockers": candidate.get("resolved_blockers", []),
        "prerequisites": candidate.get("prerequisites", []),
        "setup_steps": build_setup_steps(candidate, resolved_contracts),
        "state_transition_targets": candidate.get("state_transition_targets", []),
        "attack_steps": build_attack_steps(candidate, resolved_contracts, transaction_sequence),
        "success_assertions": success_assertions,
        "falsification_conditions": candidate.get("falsification_conditions", []),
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
        "proof_state": "contradiction-planned",
        "proof_plan_state": proof_plan_state(candidate, transaction_sequence, success_assertions),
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
    objective = escape_solidity_string(candidate.get("attacker_objective", ""))
    imports = render_imports(manifest_entry.get("resolved_target_contracts", []))
    import_block = f"{imports}\n\n" if imports else ""
    sequence_invocations = "\n".join(
        f"        _step{index}();" for index, _ in enumerate(manifest_entry.get("transaction_sequence", []), start=1)
    ) or "        revert AssertionFailed(\"sequence placeholder: no transaction sequence generated\");"
    assertion_lines = "\n".join(
        f"        // ASSERT: {assertion}" for assertion in manifest_entry.get("success_assertions", [])
    ) or "        // ASSERT: replace with a measurable failure condition"
    contradiction_lines = render_comment_block(manifest_entry.get("supporting_contradictions", []))
    primitive_lines = render_comment_block(manifest_entry.get("supporting_primitives", []))
    falsification_lines = render_comment_block(manifest_entry.get("falsification_conditions", []))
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
        // Attacker objective: {objective}
{render_setup_body(manifest_entry)}
    }}

    function test_ExploitPath() public {{
        // Supporting contradictions:
{contradiction_lines}

        // Supporting primitives:
{primitive_lines}

        // Attack pressure plan:
{render_comment_block(manifest_entry.get("attack_steps", []))}

        // Transaction sequence:
{render_comment_block(manifest_entry.get("transaction_sequence", []))}

{sequence_invocations}

        // Success assertions to replace placeholder logic:
{assertion_lines}

        // Falsification conditions to keep in mind while hardening:
{falsification_lines}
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
                "These tests are generated proof harnesses. They resolve real target contract files when possible and derive setup, sequence, and assertion planning from contradiction-native board state, falling back to function matching only for target binding.",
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
