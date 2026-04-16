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


def load_json(path: Path) -> dict:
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


def render_skill_md(summary: dict, skill_name: str) -> str:
    workspace = summary['workspace']
    artifacts = summary['artifacts']
    return f'''---
name: {skill_name}
description: Target-specific Web3 audit runtime bound to {workspace}. Use when operating on this exact workspace and when the prepared .apex terrain, board, ranking, proof, verification, and submission artifacts should shape further proof work rather than rebuilding context from scratch.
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

## Operating Rule

Do not recreate the skill scaffold manually.
This compiled skill was initialized through the same `skill-creator` initializer path used for normal skill creation.

Do not move the runtime artifacts into this skill folder.
They belong in the target workspace and should continue to be updated there.

## Execution Posture

1. Load the target `.apex` artifacts first.
2. Use the board, rankings, and proof manifest as the current attack memory.
3. Deepen or repair proofs in the bound target workspace.
4. Update verification and submission artifacts in the target workspace rather than duplicating them here.

## Subagent Rule

Do not spawn subagents automatically.
Only use subagent workflows when the user explicitly asks for subagents or parallel agent work.
When subagents are used, follow `references/subagents.md` exactly.
'''


def render_runtime_reference(summary: dict) -> str:
    return json.dumps(summary, indent=2, sort_keys=True) + '\n'


def render_subagents_reference() -> str:
    return Path('/home/suhail/Projects/Personal/skills/apex-forge/references/subagents.md').read_text()


def render_helper_script(summary: dict) -> str:
    workspace = summary['workspace']
    return f'''#!/usr/bin/env python3
"""Print the bound target workspace and forge artifacts for this compiled skill."""

from __future__ import annotations

import json
from pathlib import Path


def main() -> None:
    summary_path = Path(__file__).resolve().parent.parent / 'references' / 'bound-runtime.json'
    payload = json.loads(summary_path.read_text())
    print(json.dumps({{
        'workspace': payload['workspace'],
        'artifacts': payload['artifacts'],
    }}, indent=2, sort_keys=True))


if __name__ == '__main__':
    main()
'''


def main() -> None:
    args = parse_args()
    summary_path = Path(args.summary).resolve()
    summary = load_json(summary_path)
    skill_path = Path(args.skill_path).resolve() if args.skill_path else default_skill_path()
    skill_dir = skill_path / args.skill_name

    if skill_dir.exists():
        shutil.rmtree(skill_dir)

    rendered_skill_dir = call_init_skill(args.skill_name, skill_path)
    (rendered_skill_dir / 'SKILL.md').write_text(render_skill_md(summary, args.skill_name))
    (rendered_skill_dir / 'references' / 'bound-runtime.json').write_text(render_runtime_reference(summary))
    (rendered_skill_dir / 'references' / 'subagents.md').write_text(render_subagents_reference())
    helper = rendered_skill_dir / 'scripts' / 'show_bound_runtime.py'
    helper.write_text(render_helper_script(summary))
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
