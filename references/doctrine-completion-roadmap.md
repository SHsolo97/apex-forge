# Doctrine Completion Roadmap

Roadmap for turning `apex-forge` from a doctrine-shaped runtime into the living implementation of the doctrine.

This document is not about adding more pipeline stages for their own sake.
It is about closing the remaining proof-engine gap so the skill created by `apex-forge` can produce the strongest target-specific operator the doctrine can achieve in a workspace.

## Current State

`apex-forge` is already strong in these areas:

- terrain acquisition
- contradiction-native board memory
- wave-based survivor management
- evidence-native branch mutation
- target-specific compiled skill rendering
- pinned subagent routing and escalation packets
- evidence-grounded proof lanes for:
  - accounting and solvency
  - oracle and pricing
  - hostile token semantics
  - MEV and ordering
  - griefing and liveness
  - cross-chain messaging

The main remaining gap is not search shape or packaging.
It is proof substance and proof learning.

## North Star

The end state is this:

- the forge builds target-specific exploit programs, not mostly observation harnesses
- verification learns from real execution traces and state transitions, not mainly typed observation errors
- branch mutation is driven by trace-grounded contradiction deltas
- the compiled skill can either finish the proof directly or dispatch the exact right finisher with zero reconstruction cost

When that is true, the forge becomes the living implementation of the doctrine.

## Remaining Gaps

The remaining gaps are:

1. proof execution still leans on typed observation errors as the primary evidence channel
2. verification is not yet broadly trace-native
3. branch mutation is evidence-aware but still not deeply trace-aware
4. proof generation still stops short of stronger exploit finishing in many lanes
5. compiled skills still depend on escalation sooner than the final doctrine ideal

## Phase 1: Trace-Native Verification Core

Goal:
Teach `verify_poc.py` to learn from real Foundry traces and execution outcomes, not just custom errors.

Target files:

- `scripts/verify_poc.py`
- `references/proof-contract.md`

Changes:

- add a trace parser layer that can consume:
  - revert traces
  - emitted events
  - call stacks
  - custom errors
  - assertion failures
- normalize all runtime outputs into a shared execution schema:
  - `execution_evidence`
  - `state_reached`
  - `trace_nodes`
  - `state_deltas`
  - `proof_maturity`
  - `evidence_confidence`
  - `mutation_recommendation`
- distinguish:
  - setup reached
  - path executed
  - state transition observed
  - conversion observed
  - exploit condition observed
  - exploit condition proved
  - exploit condition falsified

Success condition:

- proof learning remains correct even when the harness does not emit a custom `Apex*Observation(...)` error
- trace-derived evidence can update maturity and state reach directly

## Phase 2: Shared Proof-Evidence Schema

Goal:
Replace lane-specific ad hoc evidence handling with a single doctrine-native evidence contract.

Target files:

- `scripts/models.py`
- `scripts/verify_poc.py`
- `scripts/update_board_from_verification.py`
- `references/proof-contract.md`

Changes:

- formalize a shared schema for:
  - `signal_category`
  - `state_reached`
  - `observed_deltas`
  - `trace_nodes`
  - `economic_observations`
  - `actor_observations`
  - `assertion_targets_reached`
  - `proof_maturity`
- make every lane use the same schema, with lane-specific keys only under nested evidence payloads

Success condition:

- board mutation code no longer needs to reason mostly from bespoke parser branches
- new proof lanes can plug into a shared evidence runtime cleanly

## Phase 3: Stronger Exploit Construction

Goal:
Move more lanes from observation harnesses toward direct exploit-finishing harnesses.

Target files:

- `scripts/generate_foundry_scaffolds.py`
- new modules under `scripts/proof_engines/`

Changes:

- split front-specific proving logic into dedicated proof engines:
  - `accounting.py`
  - `oracle.py`
  - `token_semantics.py`
  - `mev.py`
  - `liveness.py`
  - `cross_chain.py`
- each engine should define:
  - front detection
  - preferred setup strategy
  - action-path generation
  - success assertions
  - trace expectations
  - evidence interpretation hints
- upgrade harnesses from:
  - observe a signal
  to:
  - drive the signal into a concrete exploit condition
  - assert the exploit condition directly when feasible

Success condition:

- generated tests contain materially more real exploit logic and fewer observation-only end states

## Phase 4: Trace-Aware Board Mutation

Goal:
Make `update_board_from_verification.py` mutate from trace-grounded failure and success deltas, not mainly from stage buckets plus typed observations.

Target files:

- `scripts/update_board_from_verification.py`
- `references/board-schema.md`

Changes:

- mutate branches from:
  - failed trace node
  - last state reached
  - state delta magnitude
  - event or balance changes
  - actor/authority changes
  - assertion miss vs execution miss
- create new contradiction classes from trace evidence such as:
  - partial extraction reached
  - privileged path reached but blocked
  - accounting state changed without final solvency break
  - replay accepted without downstream asset impact
  - liveness stall proved but not yet hardened into durable loss
- promote sibling forks from:
  - generic stage deepening
  to:
  - exact conversion programs derived from trace evidence

Success condition:

- child branches are derived from actual execution truth, not mostly abstract proof stage categories

## Phase 5: Finish-Line-Oriented Proof Planning

Goal:
Make the proof planner explicitly target branch conversion contracts and exploit finish lines.

Target files:

- `scripts/generate_foundry_scaffolds.py`
- `references/proof-contract.md`
- `references/submission-contract.md`

Changes:

- every generated proof plan should carry:
  - observed state
  - desired end state
  - blocking gaps
  - conversion program
  - finish-line condition
- plan sequence nodes around:
  - what must change next
  - what state must be preserved
  - what exact assertion proves the branch finished

Success condition:

- later-wave sibling branches read like exploit-finishing programs, not just deeper observations of the same branch family

## Phase 6: Direct Exploit-Finishing Budget

Goal:
Make the forge spend more wave budget on branches that are closest to direct proof completion before escalating.

Target files:

- `scripts/run_forge.py`
- `scripts/rank_candidates.py`

Changes:

- add ranking pressure for:
  - exploit-finish proximity
  - trace-confirmed conversion readiness
  - branch families with verified partial end-state reach
- add wave-budget policies that prefer:
  - strongest direct-finishing branches
  - strongest trace-grounded sibling conversions
- reduce budget for:
  - observation-only loops with no stronger exploit finish signal

Success condition:

- the forge finishes more proofs directly and escalates fewer half-finished branches

## Phase 7: Escalation As A True Final Mile

Goal:
Keep escalation strong, but reserve it for branches that truly benefit from a finisher rather than branches the forge should have finished itself.

Target files:

- `scripts/render_compiled_skill.py`
- `references/proof-escalation.json`

Changes:

- enrich escalation packets with:
  - trace summary
  - state deltas
  - exact failed finish line
  - exact proof files to edit
  - strongest viable branch conversion contract
- mark escalation reason explicitly:
  - `proof-finishing`
  - `blocker-clearing`
  - `trace-interpretation`
  - `target-specific exploit synthesis`

Success condition:

- escalation becomes a high-quality final mile, not a routine substitute for direct runtime proof work

## Phase 8: Doctrine Evaluation Harness

Goal:
Measure whether the forge is actually becoming the living implementation of the doctrine.

Target files:

- new `references/doctrine-evaluation.md`
- new `scripts/evaluate_doctrine_alignment.py`

Test corpus should include:

- accounting-heavy vault
- oracle-fed lending surface
- hostile token integration
- MEV-sensitive ordering surface
- queue or epoch liveness system
- cross-chain receiver

Evaluate:

- terrain truth quality
- contradiction quality
- proof specificity
- trace-learning quality
- branch mutation quality
- direct proof completion rate
- escalation precision
- compiled skill usefulness

Success condition:

- the forge can be scored against doctrine embodiment, not just perceived sophistication

## Recommended Execution Order

The highest-leverage order is:

1. trace-native verification core
2. shared proof-evidence schema
3. stronger exploit construction via proof engines
4. trace-aware board mutation
5. finish-line-oriented proof planning
6. direct exploit-finishing budget in wave control
7. escalation as a true final mile
8. doctrine evaluation harness

This order keeps the epistemic center first:
real execution truth, better learning, stronger exploit completion.

## Definition Of Done

`apex-forge` should only be called the living implementation of the doctrine when all of this is true:

- major Web3 fronts have real exploit-finishing lanes, not mostly observation lanes
- verification learns from traces and state deltas, not mainly typed custom errors
- contradiction generation and branch mutation are trace-native
- wave budgets prioritize direct proof completion correctly
- compiled skills inherit live operator intelligence with minimal reconstruction cost
- escalation packets are final-mile contracts, not routine substitutes for missing runtime depth

Until then, `apex-forge` remains:

- strongly doctrine-shaped
- strongly doctrine-aligned in search and memory
- partially doctrine-complete in proof execution

That is good progress, but not the end state.
