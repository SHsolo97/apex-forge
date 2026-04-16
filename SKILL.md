---
name: apex-forge
description: Doctrine-only scaffold for rebuilding the apex-auditor as a new forge skill. Use when you want the apex doctrine set, domain doctrine variants, leverage doctrine, and operational posture without copying the old execution scripts, modules, or runtime machinery.
---

# Apex Forge

`apex-forge` is the stripped doctrine base for a rebuilt version of `apex-auditor`.

Use it when the goal is to:
- rebuild or evolve the forge around the apex doctrine set
- load the core philosophy before designing new scripts, modules, or runtime shape
- keep only the doctrine corpus from `apex-auditor` and discard the old implementation scaffolding

Do not treat this skill as an audit runner or a ready-made forge implementation.
This scaffold intentionally contains doctrine references only.

## Doctrine Load Order

Load only the doctrine files relevant to the current design task:

1. Read `references/doctrine/core/apex-doctrine.md` for the universal apex worldview.
2. Read `references/doctrine/domain/apex-web3-doctrine.md` when shaping a Web3 auditor runtime.
3. Read `references/doctrine/domain/apex-webapp-doctrine.md` when shaping a web-app auditor runtime.
4. Read `references/doctrine/leverage/model-allocation.md` when deciding model mix, subagent force, and context allocation.
5. Read `references/doctrine/operational/operational-doctrine.md` when deciding force application, pressure posture, and endgame operating mode.
6. Read `references/doctrine-classification.md` for the doctrine map.

## Scope

This scaffold preserves:
- core doctrine
- domain doctrine variants
- leverage doctrine
- operational doctrine
- doctrine classification

This scaffold does not preserve:
- scripts
- modules
- terrain schemas
- compiler contracts
- runtime specs
- board machinery
- proof or submission pipelines

## Rebuild Rule

When extending `apex-forge`, keep doctrine separate from implementation.
Add new scripts, modules, schemas, or runtime artifacts only as fresh design work around this doctrine base rather than by pulling the old `apex-auditor` machinery back in wholesale.
