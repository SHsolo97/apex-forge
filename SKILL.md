---
name: apex-forge
description: Pure Web3 assault-forge scaffold derived from the current apex doctrines. Use when the target is a Solidity or EVM workspace and the goal is to map terrain, build a board, deepen the strongest attack fronts, drive candidates to Foundry-grade proof, verify PoCs, and prepare submission-ready bundles.
---

# Apex Forge

`apex-forge` is the pure Web3 descendant of the apex doctrine set.

Use it when the goal is to:
- operate on Solidity and EVM workspaces only
- produce runtime artifacts inside the target workspace
- optionally compile a target-specific skill into the global skills folder
- move from terrain to attack fronts to proof to verified submission artifacts

Do not treat this skill as a generic multi-domain forge.
This scaffold assumes Web3 absolutely.

## Doctrine Load Order

Load the fixed doctrine set in this order:

1. Read `references/doctrine/core/apex-doctrine.md` for the universal apex worldview.
2. Read `references/doctrine/domain/apex-web3-doctrine.md` for Web3-native specialization.
3. Read `references/doctrine/leverage/model-allocation.md` when deciding model mix, subagent force, and context allocation.
4. Read `references/doctrine/operational/operational-doctrine.md` when deciding force application, pressure posture, and endgame operating mode.
5. Read `references/doctrine-classification.md` for the doctrine map.
6. Read `references/subagents.md` whenever the user explicitly asks for subagents or parallel agent work.
7. Read `references/doctrine-completion-roadmap.md` when the task is to deepen the forge itself toward doctrine completion rather than to run it on a target workspace.

## Fixed Operating Sequence

The runtime should operate in this order:

1. Map terrain with tooling first.
2. Build the board around claims, invariants, primitives, contradictions, and fronts.
3. Expand dominant Web3 attack fronts.
4. Rank and deepen only the strongest candidates.
5. Generate Foundry-first proof scaffolds.
6. Convert mature candidates into runnable PoCs.
7. Verify PoCs before treating them as real.
8. Render submission-ready bundles for verified survivors.
9. Optionally render a target-specific skill through the `skill-creator` initialization path into the global skills folder.

## Native Attack Fronts

Treat these as the default fronts unless terrain says otherwise:

- accounting and solvency
- share and asset conversion
- authority and governance
- composability and imported trust
- oracle and pricing
- lifecycle and settlement timing
- upgrade and initialization
- hostile token semantics
- MEV and ordering
- griefing and liveness
- cross-chain messaging when present

## Board Law

The board is the center of gravity.
Use the structures defined in:
- `references/terrain-schema.md`
- `references/board-schema.md`
- `references/proof-contract.md`
- `references/submission-contract.md`

Preserve machine-usable objects for:
- protocol claims
- invariants
- primitives
- contradictions
- attack fronts
- chain candidates
- proof queue
- verified proofs
- submission queue

## Tooling Posture

Prefer structural truth acquisition through tools before subagent approximation.
The default proving and execution posture is:
- Foundry first
- local fork or Anvil execution when needed
- Slither or equivalent structural tooling when available
- ABI, trace, and state helpers for semantic grounding
- deterministic PoC verification before submission rendering

## Purity Rule

If a component exists only to preserve cross-domain reuse, cut it.
If a component materially increases pressure toward true Web3 exploit proof, keep it.

This skill is not a generic auditor generator.
It is a Web3-native assault forge.


## Output Split

Keep `.apex` runtime artifacts in the target workspace.
If a target-specific skill is rendered, create it in `${CODEX_HOME:-$HOME/.codex}/skills` by default through the same initializer path used by `skill-creator`.

## Subagent Rule

Do not spawn subagents automatically.
Only use subagent workflows when the user explicitly asks for subagents or parallel agent work.
When subagents are used, follow the format and operating guidance in `references/subagents.md`.
