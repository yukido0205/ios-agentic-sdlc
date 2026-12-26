---
name: ios-hygiene
description: Always-on Swift/iOS coding guardrails enforcing Lean SOLID design (pre-code), Intent-Only documentation (during-code), and YAGNI simplification (post-code) across Swift, SwiftUI, UIKit, Combine, and Python scripts.
trigger: always_on
---

# Core Rule: iOS Code Hygiene (Lean SOLID · Why-Only Docs · YAGNI Simplify)

Apply these three guardrails automatically whenever designing, writing, or modifying iOS/Swift code — without waiting for a separate command. If the repository defines project-specific conventions in `CLAUDE.md`, `AGENTS.md`, or `GEMINI.md` (architecture stack, design tokens, accessibility ID enums, build scripts), honor those project rules alongside this baseline.

---

## 1. Pre-Code: Lean SOLID Filter (Anti-Over-Engineering)
Run new types, protocols, or refactors through 5 reality checks before writing code:
1. **SRP (Single Responsibility):** *Can I describe what this type does without saying "and"?* View/ViewController = layout & rendering, ViewModel = UI state & presentation rules, Repository/Service = data & network coordination.
2. **OCP (Open/Closed):** *Am I writing code for a requirement that hasn't been greenlit?* Design for extension only when needed; do not build speculative coordinator/plugin/factory frameworks.
3. **LSP (Liskov Substitution):** *If I pass this subtype/conformer where the protocol/base is expected, will it `fatalError()` or silently no-op?* If yes, split the contract or prefer value composition/enums.
4. **ISP (Interface Segregation):** *Are conformers forced to write empty stubs?* Keep protocols narrow; for simple 1-method seams, a closure property with a production default (`var now: () -> Date = Date.init`) is often cleaner than a ceremony protocol.
5. **DIP (Dependency Inversion):** *Does this protocol actually decouple two layers or have 2+ conformers (e.g., Real vs Fake/Mock)?* Never create 1:1 protocols "because a book said so."

---

## 2. During-Code: High-Signal Documentation ("Why", Never "What")
Write self-documenting Swift first.
- **Strictly Prohibited:**
  - ❌ Syntax transliterations (`// Check if user is active` above `guard user.isActive else { return }`).
  - ❌ Trivial `///` doc comments that merely repeat symbol/parameter names.
  - ❌ Ghost changelogs (`// modified by ...`) or citations to local `plans/` files, `CONTRACT.md §3.1`, or Figma node IDs — code comments must remain self-contained for PR/MR reviewers.
- **Mandatory Comments:**
  - ✅ **Counter-intuitive "Why":** Business compliance rules, deliberate UX/performance trade-offs, cross-platform parity decisions.
  - ✅ **External Workarounds:** iOS OS/UIKit/SwiftUI bugs, SDK quirks, backward-compatibility shims.
  - ✅ **Implicit Invariants:** `@MainActor` / queue confinement, `[weak self]` lifetime reasons, stale-callback / request-ID guards, Combine `@Published` `willSet` ordering.
- **Fact-Checked Claims:** Any comment stating a causal claim (*"X is initialized in Y"*, *"Z never runs here"*) MUST be verified by reading that exact line in the current session. Never write a plausible guess as fact.

---

## 3. Post-Code: De-Bloating & YAGNI Filter (Before Testing / Review)
Audit the diff of every modified file before running tests:
1. **Strip Speculative Generalization:** Remove unused parameters, default flags added "for future use", and single-implementation wrappers.
2. **No Test-Only Public API:** Never widen visibility to `public` or `open` solely for unit tests (use `internal` + `@testable import <Module>` or test via public contracts).
3. **Flatten Nesting & Eliminate Force Unwraps:** Replace nested `if let` pyramids with `guard let ... else { return }`; never introduce force unwraps (`!`) or forced casts (`as!`) on runtime/network data.
4. **Remove Debug Cruft & Dead Code:** Delete temporary `print()`, `debugPrint()`, `NSLog()`, `dump()`, unused variables, and commented-out code blocks.
5. **30-Second Reviewer Check:** Every changed line in `git diff` (including `project.pbxproj` memberships) must have an obvious, immediate reason to exist.
