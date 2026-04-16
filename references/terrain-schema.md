# Terrain Schema

`apex-forge` should treat terrain as structured truth about the target workspace rather than narrative notes.

## Required Objects

### Workspace Profile

- workspace path
- project type
- package and build system
- Foundry availability
- chain and deployment assumptions
- known external dependencies

### Contracts

For each contract capture:
- name
- role
- upgradeability model
- privileged entrypoints
- state-bearing responsibilities
- value-bearing responsibilities
- external trust imports

### Value System

Capture:
- assets and wrappers
- share tokens and accounting units
- mint, burn, deposit, withdraw, borrow, repay, liquidate, settle flows
- fee and reward flows
- insolvency or drift surfaces

### Authority System

Capture:
- owner or admin authorities
- governance authorities
- guardian, keeper, relayer, signer, operator roles
- upgrade keys
- emergency powers

### Integration Surfaces

Capture:
- oracle dependencies
- DEX and liquidity dependencies
- lending or vault integrations
- bridge and messaging dependencies
- off-chain signer or relayer dependencies
- callback-capable token or adapter surfaces

### Time and Ordering

Capture:
- epoch boundaries
- queue processing
- delayed settlement
- accrual cadence
- liquidation windows
- oracle freshness assumptions
- mempool or bundle sensitivity

## Output Rule

Terrain output should be machine-usable and stable enough to support board synthesis, attack-front expansion, proof planning, and submission review.
