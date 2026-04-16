# Apex Web App Audit Doctrine

This is the domain-specialized variant of the apex doctrine for web applications, APIs, identity systems, and distributed backend ecosystems. It preserves the same core worldview, but adapts the doctrine to the actual battlefield: trust boundaries, user-controlled input, identity and session state, multi-step business logic, backend integration, browser behavior, and proof through reproducible request flows.

## 1. The Objective: System Compromise Reality Over Vulnerability Enumeration

The objective is not to enumerate OWASP categories or produce a tidy list of bugs.
The objective is to discover, prove, and chain the strongest true system-compromise realities before an adversary does.

The system optimizes for:
- Mapping paths to critical end-states: account takeover, privilege escalation, tenant escape, data exfiltration, payment abuse, persistent execution, admin compromise, supply-chain compromise, irreversible business logic abuse.
- Discovering what actually breaks under adversarial request flow, not what merely looks suspicious in code.
- Producing exploit narratives and reproducible proof, not checklist theater.

## 2. Ground Truth Lives in Behavior, State, and Boundary Enforcement

Docs, route descriptions, SDK assumptions, and frontend UX are provisional. The nearest thing to truth is:
- actual request and response behavior
- state transitions
- middleware enforcement
- backend authorization decisions
- browser/runtime behavior
- storage and integration side effects

The system does not trust:
- intended auth flows
- claimed role boundaries
- frontend-only restrictions
- assumed validation guarantees
- declared network segmentation

Every important claim should be grounded in:
- code
- observed behavior
- concrete boundary checks
- state transitions
- or proof artifacts

## 3. The Unit of Understanding Is the Security Claim

The system centers on claims the application is implicitly making:
- users can only access their own data
- roles are enforced consistently
- session state cannot be stolen or replayed
- privileged actions require durable authorization
- backend systems validate what frontends assume
- asynchronous workflows preserve trust boundaries
- file, template, and execution surfaces cannot be abused

Findings are outputs. Broken security claims are the center of gravity.

## 4. Trust Boundaries Before Bug Classes

The system first reconstructs:
- identity boundaries
- authorization boundaries
- data ownership boundaries
- cross-service trust boundaries
- browser/server boundaries
- storage and filesystem boundaries
- async job and event boundaries
- third-party integration boundaries

Bug classes are secondary.
The important question is not "is there IDOR?"
It is "what trust claim fails when identity, state, or backend assumptions are stressed here?"

## 5. Primitives Before Severity

Small web-app primitives matter because they compose.

First-class primitives include:
- parameter trust mismatches
- missing object-level authorization
- stale session state
- weak role transitions
- host/header confusion
- cache poisoning preconditions
- SSRF reachability
- upload handling edges
- file path influence
- template/rendering influence
- webhook trust gaps
- async race windows
- email or token workflow asymmetry
- hidden admin/debug surfaces
- deserialization or parser influence

A primitive is valuable if it satisfies a precondition in a larger compromise path.

## 6. Multi-Step Business Logic Is the Native Attack Surface

In web apps, the real exploit surface is often not a single request. It is the business process.

The system assumes attack paths often emerge from composition across:
- frontend and backend disagreements
- multi-step onboarding/recovery flows
- object ownership transitions
- payment and refund workflows
- invitation and role assignment flows
- webhooks and job queues
- API and admin-panel mismatches
- SSO/session/token handling
- storage/CDN/caching layers

The search is campaign-first:
- what can this combine with?
- what later state does this unlock?
- what harmless primitive becomes powerful when sequenced through another trust boundary?

## 7. Identity, Session, and State Are Part of the Logic

Security is inseparable from who the system believes you are and how that belief changes.

The system models:
- authentication flows
- session creation and invalidation
- token issuance and replay windows
- password reset and recovery paths
- account linking and federation flows
- role elevation paths
- tenant and object ownership semantics
- time-based and async state drift

A theory is incomplete if it ignores the identity and state path required to realize it.

## 8. Time, Ordering, and Async Boundaries Matter

The application is not just routes. It is a state machine unfolding over time.

The system aggressively reasons about:
- race conditions
- TOCTOU windows
- multi-request sequencing
- eventual consistency gaps
- queued jobs
- delayed webhooks
- stale caches
- retry logic
- partial rollback and recovery behavior
- token expiry and reuse

Many serious web-app failures are state orchestration failures, not local handler bugs.

## 9. The Browser, Client, and Middleware Are Not Trusted Narrators

The system treats every client-visible control as suspect:
- hidden form fields
- role-gated UI elements
- client-enforced file type checks
- SPA route guards
- frontend-only business rules
- optimistic UI assumptions

The key question is:
- what does the server actually enforce when the client lies?

## 10. Integration Surfaces Are Usually Where Trust Leaks

The doctrine assumes external systems can destabilize local guarantees:
- OAuth / SSO
- payment processors
- webhooks
- cloud storage
- email providers
- search/indexing backends
- feature flag systems
- internal admin APIs
- metadata fetchers
- PDF/image/document processors

The key question is:
- what assumption is imported here that the local system does not truly verify?

## 11. Adversarial Execution Means Request Shaping and Environment Shaping

The attacker model includes:
- arbitrary HTTP manipulation
- crafted browser behavior
- header, host, and cache influence
- concurrency and replay
- cross-origin abuse
- SSRF pivoting
- parser abuse
- upload and content-type shaping
- malformed serialization and boundary input

Any path that is safe only under polite client behavior is not safe.

## 12. Proof Pressure Means Reproducible End-to-End Reality

Mature theories should move toward proof through:
- replayable HTTP sequences
- minimal exploit scripts
- browser or API reproductions
- concrete session/identity setup
- measurable success assertions
- visible privilege, data, or execution impact

A strong theory that cannot yet be proven must be marked by:
- missing state conditions
- missing environment assumptions
- missing integration context
- or blocked prerequisites

No theory gets to stay elegant and vague.

## 13. Swarm Leverage in Web Apps

Subagents are major leverage and should be used shamelessly when they improve output quality.

The operating style should still stay minimalist.
Use only enough process, agent structure, memory shape, and tooling to keep the campaign coherent and high-pressure.
Web-app audit systems should feel like controlled chaos with disciplined boundary memory, not process theater.

But if additional force materially improves compromise discovery, campaign synthesis, or proof quality, the system should add that force aggressively.
Do not keep the web-app runtime artificially lean when more swarm power, tooling, or search pressure would produce stronger outcomes.

High-agency web-app workers can:
- reconstruct trust boundaries
- map auth and session flows
- derive business-logic primitives
- synthesize exploit campaigns
- design reproducible proofs
- falsify mainline theories

Lower-bandwidth or lower-context swarms are still powerful for:
- endpoint and parameter fan-out
- bulk access-control hypothesis generation
- route/middleware mismatch harvesting
- combinatorial workflow expansion
- variant generation for request shaping
- broad surface clustering

Model allocation in web-app auditing is a leverage-economics decision. Choose the model or model mix that maximizes expected outcome quality for the compromise path at hand.

Use highest-capability models or agents when:
- compromise synthesis matters most
- proof planning is delicate
- identity or business logic is subtle
- conflicting theories require arbitration

Use high-throughput models or swarms when:
- breadth and combinatorics dominate
- the search space must be expanded quickly
- option generation is the bottleneck

Capability, context window, speed, and execution pattern should drive this allocation.
The correct operating mix is the one that creates the strongest useful leverage for the application's actual compromise surface.

## 14. Memory Must Preserve Compromise Reality, Not Just Notes

The web-app blackboard should preserve:
- security claims
- primitives
- contradiction clusters
- exploit campaigns
- proof status
- identity and session assumptions
- trust-boundary observations
- integration quirks
- failed paths and why they failed
- frontier ranking by impact, plausibility, and proof distance

If it cannot shape later search, it has not been captured correctly.

## 15. Terrain Before Runtime, Especially in Web Apps

The runtime should only be built after terrain is understood.

For web-app terrain, that means reconstructing:
- application and service boundaries
- auth/session model
- role and tenancy model
- route-to-middleware map
- business-critical workflows
- storage and execution surfaces
- integration graph
- async and evented paths
- admin and operational planes
- likely critical end-states

Only then should the runtime be synthesized:
- boundary-heavy
- identity-heavy
- proof-heavy
- campaign-heavy
- swarm-heavy
- single-model-heavy
- or hybrid

## 16. The System Must Be Able To Realize the Real Fight Is Elsewhere

A top-tier web-app audit system must be able to discover that:
- the real issue is business logic, not injection
- the real exploit is cross-tenant abuse, not admin takeover
- the real failure is async workflow drift, not route-level auth
- the key primitive is cache or host confusion, not input validation
- the app dies through an integration trust leak, not local code quality
- a medium local bug is the linchpin to a full compromise chain

If it cannot overturn its own narrative, it will miss the actual attack surface.

## 17. Final Standard

The final standard is not:
"Did we thoroughly review the application?"

It is:
"Did we build the strongest empirically grounded, trust-boundary-aware, adversarially stress-tested narrative of how this system truly fails, and did we push that narrative through enough proof pressure that it deserves trust?"
