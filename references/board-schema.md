# Board Schema

The board is the operational memory of the runtime.
It should stay compact, ranked, and machine-usable.

## Required Lanes

### Protocol Claims

Claims the protocol implicitly asserts, such as:
- solvency holds
- redemption is fair
- governance cannot be cheaply captured
- privileged transitions stay within intended bounds
- external integrations cannot violate local assumptions

### Invariants

Track:
- economic invariants
- accounting invariants
- authority invariants
- lifecycle invariants
- cross-contract invariants
- integration invariants

### Primitives

Record small but composable attack facts, such as:
- stale read
- rounding asymmetry
- authority slippage
- trust import not truly enforced
- settlement skew
- hostile token behavior mismatch

Each primitive should store:
- source location
- condition
- why it matters
- what larger chain it may satisfy

### Contradictions

Track tensions between:
- code and claimed behavior
- mitigation and enforceability
- local safety and global composition
- theory and failed proof attempts

### Attack Fronts

Fronts are ranked search clusters, such as:
- accounting
- governance
- oracle
- lifecycle
- token semantics
- MEV

### Chain Candidates

Each chain candidate should include:
- involved primitives
- target end-state
- blocker assumptions
- likely execution medium
- capital or state prerequisites
- current maturity

### Proof Queue

For each proof target capture:
- candidate reference
- scaffold status
- environment setup
- success assertions
- blocking gaps

### Verified Proofs

Store only PoCs that have passed verification.

### Submission Queue

Each queued item should include:
- verified proof reference
- impact statement
- affected invariants
- reviewer-facing reproduction summary

## Board Rule

Do not let the board degrade into a file dump.
Every object should shape future search, prioritization, proof pressure, or submission conversion.
