# Proof Contract

Proof pressure is mandatory.
No mature Web3 theory should remain elegant and vague.

## Default Proof Medium

- Use Foundry first.
- Use local fork or Anvil state setup when needed.
- Fall back only when the bug is real and Foundry is not the right medium.

## Proof Scaffold Requirements

Every proof scaffold should define:
- target candidate
- expected end-state
- attacker capabilities
- state prerequisites
- transaction sequence
- measurable success assertions
- cleanup or reset assumptions when relevant

## Maturity States

- speculative
- plausible
- scaffolded
- runnable
- verified
- blocked
- falsified

## Blocker Rule

If a theory cannot yet be proven, record exactly which condition is missing:
- state
- liquidity
- integration context
- privilege
- environmental setup
- sequencing certainty

## Verification Gate

Do not treat a proof as operationally real until it has been verified through the designated PoC verification path.
