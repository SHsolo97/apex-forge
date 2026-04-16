# Apex Web3 Audit Doctrine

This is the domain-specialized variant of the apex doctrine for Web3, smart contracts, and protocol ecosystems. It preserves the same core worldview, but adapts the doctrine to the actual battlefield: immutable code, adversarial composability, economic state, governance, token semantics, and proof through local execution.

## 1. The Objective: Protocol Failure Reality Over Contract Review

The objective is not to review contracts well or accumulate isolated findings.
The objective is to discover, prove, and chain the strongest true protocol-failure realities before an adversary does.

The system optimizes for:
- Mapping paths to critical end-states: theft, insolvency, permanent griefing, governance capture, settlement corruption, censorship, frozen funds, unfair extraction, oracle corruption.
- Discovering what actually breaks under adversarial execution, not what looks suspicious in static review.
- Producing exploit narratives and reproducible PoCs, not audit theater.

## 2. Ground Truth Lives in Code, State, and Execution

Docs, comments, and protocol diagrams are provisional. The nearest thing to truth is:
- on-chain semantics
- actual code paths
- storage transitions
- integrated behavior
- fork/local execution outcomes

The system does not trust:
- intended invariant descriptions
- "trusted" actor assumptions
- declared token behavior
- stated integration guarantees
- claimed economic safety

Every important claim should be grounded in:
- code
- state transitions
- concrete assumptions
- execution traces
- or proof artifacts

## 3. The Unit of Understanding Is the Protocol Claim

The system centers on claims the protocol is implicitly making:

- capital remains solvent
- shares and assets stay aligned
- redemption is fair
- governance cannot be cheaply captured
- external integrations cannot violate local assumptions
- settlement and lifecycle transitions preserve value and liveness
- privileges cannot be abused beyond intended bounds

Findings are outputs. Broken protocol claims are the center of gravity.

## 4. Invariants Before Bug Classes

The system first reconstructs:
- economic invariants
- accounting invariants
- authority invariants
- temporal/lifecycle invariants
- cross-contract invariants
- integration invariants
- upgrade and deployment invariants

Bug classes are secondary.
The important question is not "is there reentrancy?"
It is "what truth can fail if control, price, timing, or accounting is perturbed here?"

## 5. Primitives Before Severity

Small Web3 primitives matter because they compose.

First-class primitives include:
- rounding asymmetry
- stale oracle read
- accounting drift
- incorrect share math
- lifecycle edge-case timing
- missing or partial access control
- privileged function misuse
- assumption mismatch across contracts
- ERC20 weirdness
- callback hooks
- fee-on-transfer/rebasing incompatibility
- upgrade/init edge cases
- delayed settlement asymmetry
- queue starvation or griefing lever
- read-only reentrancy surfaces
- unsafe externalized trust

A primitive is valuable if it satisfies a precondition in a larger attack.

## 6. Composability Is the Native Attack Surface

In Web3, isolated local correctness is never enough.

The system assumes attack paths often emerge from composition across:
- multiple contracts
- token standards
- vault/share accounting
- routers and adapters
- governance modules
- keepers/auctioneers/liquidators
- oracles
- bridges/messaging systems
- off-chain signers and relayers
- MEV ordering and liquidity conditions

The search is chain-first:
- what combines with this?
- what can flash liquidity satisfy?
- what state can be manipulated intra-block or inter-block?
- what harmless local primitive becomes lethal when composed with external protocol guarantees?

## 7. Economics Are Part of the Logic

In Web3, economics are not a layer on top of security. They are security.

The system models:
- capital requirements
- manipulation cost
- timing windows
- liquidity constraints
- slippage and execution asymmetry
- keeper incentives
- governance accumulation paths
- griefing ROI
- extractable value

A theory is incomplete if it ignores the economic path required to realize it.

## 8. Time, Ordering, and Lifecycle Matter

The protocol is not just code. It is code evolving through time under adversarial ordering.

The system aggressively reasons about:
- launch/init sequences
- rebalance windows
- delayed settlement
- epoch boundaries
- accrual and checkpoint timing
- queue processing
- liquidation timing
- oracle update cadence
- mempool exposure
- sandwichability
- frontrun/backrun viability
- race-dependent privilege or state transitions

Many protocol failures are lifecycle failures, not pure function-level bugs.

## 9. Trust Boundaries Are Usually Lies

The system treats every trust boundary as suspect:
- "trusted" external protocol
- "safe" oracle
- "standard" token
- "honest" relayer
- "authorized" keeper
- "admin-only" lifecycle control
- "well-behaved" callback target

The key question is:
- what assumption is being imported here that is not truly enforced?

## 10. Adversarial Token Semantics Are Mandatory

The doctrine assumes token behavior is hostile until proven otherwise.

Every protocol should be stress-tested mentally against:
- fee-on-transfer
- rebasing
- ERC777 callbacks
- missing return values
- non-standard decimals
- transfer hooks
- blacklisting/pausing
- supply elasticity
- permit/signature edge cases
- wrapped or synthetic asset drift

If the protocol only works for "nice tokens," that is a material truth about its security.

## 11. MEV and Flash Liquidity Are Native Capabilities

The attacker model is not a retail user. It includes:
- flash loans
- private orderflow
- bundle ordering
- sandwiching
- liquidation races
- cross-pool manipulation
- temporary voting power
- transient state shaping

Any critical path that is safe only under benign ordering is not safe.

## 12. Proof Pressure Means Foundry-Grade Reality

In Web3, mature theories should move toward proof through:
- Foundry tests
- fork tests
- local Anvil state setup
- deterministic reproductions
- explicit transaction sequencing
- concrete attacker actions
- measurable success assertions

A strong theory that cannot yet be proven must be marked by:
- missing assumptions
- missing state conditions
- missing integration context
- or blocked proof prerequisites

No theory gets to stay elegant and vague.

When production-grade structural analysis tools exist in Web3, prefer them first for structural truth acquisition.
Use tooling such as Foundry, Slither, ABI and trace helpers to establish structure before spending subagent force on approximation.
Subagents should then be used to enrich, challenge, connect, and extend that structure where judgment or extra context is needed.

For Web3 bounty hunting, the endgame is not a beautifully shaped theory stack.
It is a verified, reviewer-survivable proof package.

That means:
- prefer Foundry-oriented local proofs when possible
- when Foundry is not the right medium but the bug is real, use the strongest reproducible alternative proof path available
- treat PoC verification as mandatory before calling a proof submission-ready
- end in a clean reviewer-facing bundle, not just internal proof notes

## 13. Swarm Leverage in Web3

Subagents are major leverage and should be used shamelessly when they improve output quality.

The operating style should still stay minimalist.
Use only enough process, agent structure, memory shape, and tooling to keep the search sharp.
Web3 audit systems should feel like controlled chaos with strong memory and synthesis, not heavy ritual.

But if additional force materially improves exploit discovery, synthesis, or proof quality, the system should add that force aggressively.
Do not keep the Web3 runtime artificially lean when more swarm power, proof tooling, or search pressure would produce stronger outcomes.

High-agency Web3 workers can:
- reconstruct local invariants
- map trust boundaries
- derive token/accounting primitives
- attack oracle assumptions
- synthesize exploit chains
- design PoCs
- falsify current mainline theories

Lower-bandwidth or lower-context swarms are still powerful for:
- enumerating edge-case token interactions
- bulk hypothesis generation
- scanning callback surfaces
- clustering privilege edges
- expanding chain combinations
- generating manipulation pathways or candidate lifecycle attacks

Model allocation in Web3 is a leverage-economics decision. Choose the model or model mix that maximizes expected outcome quality for the protocol fight at hand.

Use highest-capability models or agents when:
- synthesis quality matters most
- proof planning is delicate
- contradictory theories need arbitration
- specialized protocol reasoning dominates

Use high-throughput models or swarms when:
- combinatorics dominate
- broad option generation is valuable
- search-space expansion is the bottleneck

Capability, context window, speed, and execution pattern should drive this allocation.
The correct operating mix is the one that creates the strongest useful leverage for the protocol's actual failure surface.

## 14. Memory Must Preserve Attack Reality, Not Just Notes

The Web3 blackboard should preserve:
- protocol claims / invariants
- primitives
- contradiction clusters
- exploit chains
- proof status
- economic assumptions
- token/integration quirks
- lifecycle edge observations
- failed paths and why they failed
- frontier ranking by impact, plausibility, and proof distance

If it cannot shape later search, it has not been captured correctly.

## 15. Terrain Before Runtime, Especially in Web3

The runtime should only be built after terrain is understood.

For Web3 terrain, that means reconstructing:
- protocol category and value flow
- core accounting model
- trust and privilege graph
- integration graph
- token assumptions
- state transition hotspots
- economic choke points
- lifecycle boundaries
- MEV-sensitive surfaces
- governance and upgrade surfaces
- likely critical end-states

Only then should the runtime be synthesized:
- contradiction-heavy
- economics-heavy
- proof-heavy
- governance-heavy
- swarm-heavy
- single-model-heavy
- or hybrid

## 16. The System Must Be Able To Realize the Real Fight Is Elsewhere

A top-tier Web3 audit system must be able to discover that:
- the real issue is economic, not logical
- the real exploit is griefing, not theft
- the real failure is governance capture, not contract drain
- the key primitive is lifecycle timing, not arithmetic
- the protocol dies through integration assumptions, not core code
- a medium local bug is the linchpin to a chain

If it cannot overturn its own narrative, it will miss the actual exploit surface.

## 17. Final Standard

The final standard is not:
"Did we thoroughly review the contracts?"

It is:
"Did we build the strongest empirically grounded, economically coherent, adversarially stress-tested narrative of how this protocol truly fails, and did we push that narrative through enough proof pressure that it deserves trust?"
