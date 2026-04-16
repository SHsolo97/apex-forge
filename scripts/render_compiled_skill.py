#!/usr/bin/env python3
"""Render a target-specific skill via the skill-creator initializer."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from models import write_json


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("summary", help="Path to forge-run.json emitted by run_forge.py.")
    parser.add_argument("skill_name", help="Name of the compiled target-specific skill to create.")
    parser.add_argument(
        "--skill-path",
        help="Directory where the skill should be created. Defaults to ${CODEX_HOME:-$HOME/.codex}/skills.",
    )
    return parser.parse_args()


def default_skill_path() -> Path:
    codex_home = os.environ.get("CODEX_HOME")
    if codex_home:
        return Path(codex_home) / "skills"
    return Path.home() / ".codex" / "skills"


def load_json(path: Path | None) -> dict:
    if path is None or not path.exists():
        return {}
    return json.loads(path.read_text())


def call_init_skill(skill_name: str, skill_path: Path) -> Path:
    init_script = Path('/home/suhail/.codex/skills/.system/skill-creator/scripts/init_skill.py')
    command = [
        sys.executable,
        str(init_script),
        skill_name,
        '--path',
        str(skill_path),
        '--resources',
        'scripts,references',
        '--interface',
        'display_name=' + skill_name.replace('-', ' ').title(),
        '--interface',
        'short_description=Target-specific Web3 audit runtime',
        '--interface',
        'default_prompt=Use this skill on its bound target workspace and consume the prepared .apex artifacts before deepening proofs.',
    ]
    subprocess.run(command, check=True, capture_output=True, text=True)
    return skill_path / skill_name


def derive_strategic_state(summary: dict) -> dict:
    artifacts = summary.get("artifacts", {})
    board = load_json(Path(artifacts["board"])) if artifacts.get("board") else {}
    fronts_payload = load_json(Path(artifacts["fronts"])) if artifacts.get("fronts") else {}
    rankings = load_json(Path(artifacts["rankings"])) if artifacts.get("rankings") else {}
    verification = load_json(Path(artifacts["verification_report"])) if artifacts.get("verification_report") else {}

    front_map = {item["name"]: item for item in fronts_payload.get("fronts", [])}
    dominant_fronts = []
    for front in sorted(board.get("attack_fronts", []), key=lambda item: item.get("priority", 99))[:5]:
        expanded = front_map.get(front["name"], {})
        dominant_fronts.append(
            {
                "name": front["name"],
                "priority": front.get("priority"),
                "focus_areas": expanded.get("focus_areas", []),
                "supporting_contradictions": expanded.get("supporting_contradictions", []),
                "terrain_context": expanded.get("terrain_context", [])[:6],
            }
        )

    contradictions = [
        {
            "id": item.get("id"),
            "tension": item.get("tension"),
            "evidence": item.get("evidence", [])[:5],
        }
        for item in board.get("contradictions", [])[:8]
    ]

    proof_blockers = [
        {
            "candidate_id": item.get("candidate_id"),
            "status": item.get("status"),
            "failure_mode": item.get("failure_mode"),
            "blocking_gaps": item.get("blocking_gaps", [])[:5],
        }
        for item in verification.get("rejected_proofs", [])[:8]
    ]

    next_moves = []
    for ranked in rankings.get("ranked_candidates", [])[:5]:
        reasoning = ranked.get("reasoning", {})
        economic = reasoning.get("economic", {})
        next_moves.append(
            {
                "candidate_id": ranked.get("candidate_id"),
                "title": ranked.get("title"),
                "rank": ranked.get("rank"),
                "fronts": ranked.get("fronts", []),
                "why_now": ranked.get("why_now"),
                "blocking_pressure": reasoning.get("contradiction_pressure"),
                "economic_feasibility": economic.get("feasibility"),
            }
        )

    recent_wave = (summary.get("waves") or [])[-1] if summary.get("waves") else None
    branch_families = summary.get("branch_families", {})
    branch_families = summary.get("branch_families", {})

    return {
        "workspace": summary.get("workspace"),
        "stop_reason": summary.get("stop_reason"),
        "waves_completed": summary.get("waves_completed", 0),
        "dominant_fronts": dominant_fronts,
        "active_contradictions": contradictions,
        "proof_blockers": proof_blockers,
        "next_moves": next_moves,
        "attempted_candidates": summary.get("attempted_candidates", []),
        "attempted_attempts": summary.get("attempted_attempts", []),
        "branch_families": branch_families,
        "attempted_attempts": summary.get("attempted_attempts", []),
        "branch_families": branch_families,
        "recent_wave": recent_wave,
        "verified_count": verification.get("verified_count", 0),
        "submission_queue_size": len(verification.get("submission_queue", [])),
    }


def render_skill_md(summary: dict, skill_name: str, strategic_state: dict) -> str:
    workspace = summary["workspace"]
    artifacts = summary["artifacts"]

    dominant_front_lines = "\n".join(
        f"- {front['name']} (priority {front['priority']}): " + ", ".join(front.get("focus_areas", [])[:3])
        for front in strategic_state.get("dominant_fronts", [])
    ) or "- none recorded"
    contradiction_lines = "\n".join(
        f"- {item['id']}: {item['tension']}"
        for item in strategic_state.get("active_contradictions", [])[:5]
    ) or "- none recorded"
    blocker_lines = "\n".join(
        f"- {item['candidate_id']} ({item.get('failure_mode', 'unknown')}): " + ", ".join(item.get("blocking_gaps", [])[:2])
        for item in strategic_state.get("proof_blockers", [])[:5]
    ) or "- none recorded"
    next_move_lines = "\n".join(
        f"- {item['candidate_id']}: {item.get('why_now', 'Pressure next.')}"
        for item in strategic_state.get("next_moves", [])[:5]
    ) or "- none recorded"
    branch_lines = "\n".join(
        f"- {family['root_candidate']}: {family.get('branch_count', 0)} branches, {family.get('active_count', 0)} active, top {family.get('top_candidate')}"
        for family in strategic_state.get("branch_families", {}).get("families", [])[:5]
    ) or "- none recorded"

    branch_lines = "\n".join(
        f"- {family['root_candidate']}: {family.get('branch_count', 0)} branches, {family.get('active_count', 0)} active, top {family.get('top_candidate')}"
        for family in strategic_state.get("branch_families", {}).get("families", [])[:5]
    ) or "- none recorded"

    return f'''---
name: {skill_name}
description: Target-specific Web3 audit runtime bound to {workspace}. Use when operating on this exact workspace and when the prepared .apex artifacts should shape further proof work rather than rebuilding context from scratch.
---

# {skill_name.replace('-', ' ').title()}

This skill is bound to the target workspace at `{workspace}`.

Use it to continue operating on that workspace after `apex-forge` has already prepared runtime artifacts in the target `.apex` tree.

## Bound Workspace

- target workspace: `{workspace}`
- terrain: `{artifacts['terrain']}`
- board: `{artifacts['board']}`
- fronts: `{artifacts['fronts']}`
- rankings: `{artifacts['rankings']}`
- proof manifest: `{artifacts['proof_manifest']}`
- verification report: `{artifacts['verification_report']}`
- submission bundle dir: `{artifacts['submission_bundle_dir']}`
- strategic state: `references/strategic-state.json`

## Live Battle State

- stop reason: `{strategic_state.get('stop_reason')}`
- waves completed: `{strategic_state.get('waves_completed')}`
- verified proofs: `{strategic_state.get('verified_count')}`
- submission queue size: `{strategic_state.get('submission_queue_size')}`

### Dominant Fronts
{dominant_front_lines}

### Active Contradictions
{contradiction_lines}

### Proof Blockers
{blocker_lines}

### Branch Families
{branch_lines}

### Branch Families
{branch_lines}

### Next Moves
{next_move_lines}

## Operating Rule

Do not recreate the skill scaffold manually.
This compiled skill was initialized through the same `skill-creator` initializer path used for normal skill creation.

Do not move the runtime artifacts into this skill folder.
They belong in the target workspace and should continue to be updated there.

## Execution Posture

1. Load the target `.apex` artifacts first.
2. Read `references/strategic-state.json` before choosing the next pressure move.
3. Use the board, rankings, and proof manifest as the current attack memory.
4. Deepen or repair proofs in the bound target workspace.
5. Update verification and submission artifacts in the target workspace rather than duplicating them here.

## Subagent Rule

Do not spawn subagents automatically.
Only use subagent workflows when the user explicitly asks for subagents or parallel agent work.
When subagents are used, follow `references/subagents.md` exactly.
'''


def render_runtime_reference(summary: dict) -> str:
    return json.dumps(summary, indent=2, sort_keys=True) + '\n'


def render_strategic_state_reference(strategic_state: dict) -> str:
    return json.dumps(strategic_state, indent=2, sort_keys=True) + '\n'


def render_subagents_reference() -> str:
    return Path('/home/suhail/Projects/Personal/skills/apex-forge/references/subagents.md').read_text()


def render_helper_script() -> str:
    return '''#!/usr/bin/env python3
"""Print the bound target workspace, forge artifacts, and strategic state for this compiled skill."""

from __future__ import annotations

import json
from pathlib import Path


def main() -> None:
    root = Path(__file__).resolve().parent.parent / 'references'
    runtime = json.loads((root / 'bound-runtime.json').read_text())
    strategic_state = json.loads((root / 'strategic-state.json').read_text())
    print(json.dumps({
        'workspace': runtime['workspace'],
        'artifacts': runtime['artifacts'],
        'strategic_state': strategic_state,
    }, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
'''


def main() -> None:
    args = parse_args()
    summary_path = Path(args.summary).resolve()
    summary = load_json(summary_path)
    strategic_state = derive_strategic_state(summary)
    skill_path = Path(args.skill_path).resolve() if args.skill_path else default_skill_path()
    skill_dir = skill_path / args.skill_name

    if skill_dir.exists():
        shutil.rmtree(skill_dir)

    rendered_skill_dir = call_init_skill(args.skill_name, skill_path)
    (rendered_skill_dir / 'SKILL.md').write_text(render_skill_md(summary, args.skill_name, strategic_state))
    (rendered_skill_dir / 'references' / 'bound-runtime.json').write_text(render_runtime_reference(summary))
    (rendered_skill_dir / 'references' / 'strategic-state.json').write_text(render_strategic_state_reference(strategic_state))
    (rendered_skill_dir / 'references' / 'subagents.md').write_text(render_subagents_reference())
    helper = rendered_skill_dir / 'scripts' / 'show_bound_runtime.py'
    helper.write_text(render_helper_script())
    helper.chmod(0o755)

    metadata = {
        'rendered_skill': str(rendered_skill_dir),
        'target_workspace': summary['workspace'],
        'artifact_root': str(Path(summary['artifacts']['terrain']).resolve().parent),
    }
    write_json(rendered_skill_dir / 'references' / 'render-metadata.json', metadata)
    print(rendered_skill_dir)


if __name__ == '__main__':
    main()
