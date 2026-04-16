#!/usr/bin/env python3
"""Run the apex-forge Web3 pipeline end to end on a target workspace."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from models import write_json


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", help="Path to the target Web3 workspace.")
    parser.add_argument(
        "--results",
        help="Optional runtime results JSON for verify_poc.py.",
    )
    parser.add_argument(
        "--top",
        type=int,
        default=3,
        help="Maximum number of proof scaffolds to generate. Defaults to 3.",
    )
    parser.add_argument(
        "--output-root",
        help="Directory for emitted forge artifacts. Defaults to <workspace>/.apex.",
    )
    parser.add_argument(
        "--render-skill-name",
        help="Optional name for a compiled target-specific skill to create in the global skills directory.",
    )
    parser.add_argument(
        "--render-skill-path",
        help="Optional directory for the compiled skill. Defaults to ${CODEX_HOME:-$HOME/.codex}/skills.",
    )
    return parser.parse_args()


def run_script(script: Path, *args: str) -> Path:
    command = [sys.executable, str(script), *args]
    completed = subprocess.run(command, capture_output=True, text=True, check=True)
    output = completed.stdout.strip().splitlines()
    if not output:
        raise RuntimeError(f"{script.name} did not emit an output path")
    return Path(output[-1]).resolve()


def main() -> None:
    args = parse_args()
    workspace = Path(args.workspace).resolve()
    output_root = Path(args.output_root).resolve() if args.output_root else workspace / ".apex"
    scripts_dir = Path(__file__).resolve().parent
    results_path = Path(args.results).resolve() if args.results else None

    terrain_path = output_root / "terrain.json"
    board_path = output_root / "board.json"
    fronts_path = output_root / "fronts.json"
    rankings_path = output_root / "candidate-rankings.json"
    proof_dir = output_root / "proof_scaffolds" / "foundry"

    emitted_terrain = run_script(scripts_dir / "map_terrain.py", str(workspace), "--output", str(terrain_path))
    emitted_board = run_script(scripts_dir / "build_board.py", str(emitted_terrain), "--output", str(board_path))
    emitted_fronts = run_script(
        scripts_dir / "expand_fronts.py",
        str(emitted_board),
        "--terrain",
        str(emitted_terrain),
        "--output",
        str(fronts_path),
    )
    emitted_rankings = run_script(
        scripts_dir / "rank_candidates.py",
        str(emitted_board),
        "--fronts",
        str(emitted_fronts),
        "--output",
        str(rankings_path),
    )
    emitted_proof_dir = run_script(
        scripts_dir / "generate_foundry_scaffolds.py",
        str(emitted_board),
        str(emitted_rankings),
        "--top",
        str(args.top),
        "--output-dir",
        str(proof_dir),
    )

    manifest_path = emitted_proof_dir / "proof-manifest.json"
    verification_args = [str(manifest_path), "--output", str(emitted_proof_dir / "verification-report.json")]
    if results_path:
        verification_args.extend(["--results", str(results_path)])
    else:
        verification_args.append("--execute-foundry")
    emitted_verification = run_script(scripts_dir / "verify_poc.py", *verification_args)
    emitted_board = run_script(
        scripts_dir / "update_board_from_verification.py",
        str(emitted_board),
        str(emitted_verification),
        "--output",
        str(board_path),
    )
    emitted_submission_dir = run_script(
        scripts_dir / "generate_submission_bundle.py",
        str(emitted_verification),
        "--manifest",
        str(manifest_path),
        "--output-dir",
        str(emitted_proof_dir / "submission_bundle"),
    )

    summary = {
        "workspace": str(workspace),
        "results_input": str(results_path) if results_path else None,
        "artifacts": {
            "terrain": str(emitted_terrain),
            "board": str(emitted_board),
            "fronts": str(emitted_fronts),
            "rankings": str(emitted_rankings),
            "proof_manifest": str(manifest_path),
            "verification_report": str(emitted_verification),
            "submission_bundle_dir": str(emitted_submission_dir),
        },
        "compiled_skill": None,
    }
    summary_path = output_root / "forge-run.json"
    write_json(summary_path, summary)

    if args.render_skill_name:
        compiled_skill_path = run_script(
            scripts_dir / "render_compiled_skill.py",
            str(summary_path),
            args.render_skill_name,
            *( ["--skill-path", args.render_skill_path] if args.render_skill_path else [] ),
        )
        summary["compiled_skill"] = str(compiled_skill_path)
        write_json(summary_path, summary)

    print(summary_path)


if __name__ == "__main__":
    main()
