#!/usr/bin/env python3
"""Generate reviewer-facing submission bundles from a verification report."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from models import write_json


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("verification", help="Path to verification-report.json emitted by verify_poc.py.")
    parser.add_argument(
        "--manifest",
        help="Optional proof-manifest.json for richer proof titles and steps.",
    )
    parser.add_argument(
        "--output-dir",
        help="Directory to write submission bundles. Defaults to <verification-dir>/submission_bundle.",
    )
    return parser.parse_args()


def load_json(path: Path | None) -> dict:
    if path is None:
        return {}
    return json.loads(path.read_text())


def slugify(value: str) -> str:
    value = re.sub(r"[^A-Za-z0-9]+", "-", value).strip("-").lower()
    return value or "submission"


def manifest_map(manifest: dict) -> dict[str, dict]:
    return {proof.get("candidate_id"): proof for proof in manifest.get("proofs", [])}


def severity_hypothesis(fronts: list[str]) -> str:
    if any("accounting" in front or "solvency" in front for front in fronts):
        return "high"
    if any("authority" in front or "governance" in front for front in fronts):
        return "high"
    if any("upgrade" in front for front in fronts):
        return "high"
    if fronts:
        return "medium"
    return "unknown"


def remediation_direction(fronts: list[str]) -> str:
    if any("accounting" in front or "solvency" in front for front in fronts):
        return "Audit accounting invariants, value-flow synchronization, and settlement edge handling."
    if any("authority" in front or "governance" in front for front in fronts):
        return "Tighten privilege boundaries, lifecycle gating, and governance enforcement on sensitive transitions."
    if any("upgrade" in front for front in fronts):
        return "Review upgrade authority, initializer hygiene, and implementation activation paths."
    if any("trust" in front or "composability" in front for front in fronts):
        return "Harden imported trust assumptions and validate external dependency behavior under adversarial composition."
    return "Review the invariant implied by this proof and harden the transition that makes the end-state reachable."


def render_markdown_bundle(item: dict, proof: dict | None) -> str:
    fronts = item.get("affected_invariants", [])
    title = proof.get("title") if proof else item["verified_proof_id"]
    target_end_state = proof.get("target_end_state", item.get("impact_statement", "")) if proof else item.get("impact_statement", "")
    reproduction_steps = proof.get("transaction_sequence", []) if proof else []
    proof_summary = proof.get("success_assertions", []) if proof else []
    artifact_path = proof.get("test_file", "") if proof else ""
    severity = severity_hypothesis(fronts)
    affected_surface = ", ".join(fronts) or "unknown"
    exploit_path = " -> ".join(reproduction_steps) if reproduction_steps else item.get("reproduction_summary", "")
    success_condition = "; ".join(proof_summary) if proof_summary else item.get("impact_statement", "")
    remediation = remediation_direction(fronts)

    return f"""# {title}

## Title
{title}

## Severity Hypothesis
{severity}

## Affected Surface
{affected_surface}

## Broken Claims and Invariants
{affected_surface}

## Exploit Path
{exploit_path}

## Proof Summary
{target_end_state}

## Reproduction Steps
{item.get('reproduction_summary', '')}

## Impact
{item.get('impact_statement', '')}

## Explicit Success Condition
{success_condition}

## Artifact
{artifact_path or 'not recorded'}

## Remediation Direction
{remediation}
"""


def generate_bundle(verification: dict, manifest: dict, output_dir: Path) -> dict:
    proofs = manifest_map(manifest)
    output_dir.mkdir(parents=True, exist_ok=True)
    submissions_dir = output_dir / "submissions"
    submissions_dir.mkdir(parents=True, exist_ok=True)

    bundle_items = []
    combined_sections = []
    for item in verification.get("submission_queue", []):
        proof = proofs.get(item["verified_proof_id"], {})
        title = proof.get("title") or item["verified_proof_id"]
        slug = slugify(title)
        markdown = render_markdown_bundle(item, proof)
        file_path = submissions_dir / f"{slug}.md"
        file_path.write_text(markdown)
        bundle_items.append(
            {
                "verified_proof_id": item["verified_proof_id"],
                "title": title,
                "severity_hypothesis": severity_hypothesis(item.get("affected_invariants", [])),
                "output_file": str(file_path.relative_to(output_dir)),
                "affected_surface": item.get("affected_invariants", []),
                "impact": item.get("impact_statement", ""),
            }
        )
        combined_sections.append(markdown)

    combined_path = output_dir / "submission-bundle.md"
    combined_path.write_text("\n\n---\n\n".join(combined_sections) + ("\n" if combined_sections else ""))

    index = {
        "generated_from": verification.get("generated_from", {}),
        "bundle_count": len(bundle_items),
        "combined_markdown": str(combined_path.relative_to(output_dir)),
        "submissions": bundle_items,
    }
    write_json(output_dir / "bundle-index.json", index)
    return index


def main() -> None:
    args = parse_args()
    verification_path = Path(args.verification).resolve()
    manifest_path = Path(args.manifest).resolve() if args.manifest else None
    output_dir = Path(args.output_dir).resolve() if args.output_dir else verification_path.parent / "submission_bundle"

    verification = load_json(verification_path)
    manifest = load_json(manifest_path)
    generate_bundle(verification, manifest, output_dir)
    print(output_dir)


if __name__ == "__main__":
    main()
