# iOS Contract, Mock & Integration Patterns

Concrete Swift patterns for Step 1 (Contract), Step 2 (Mocks), and Step 3 (Mock → Real Swap). Always match the target repository's existing iOS architecture (`@Observable` / `ObservableObject` + Combine / Swift Concurrency `async/await` / UIKit or SwiftUI).

| Boundary | Idiomatic Swift Shape |
|---|---|
| ViewModel → View | `@MainActor` ViewModel with `enum Phase` (`@Observable` or `@Published private(set)`), one-shot events via `PassthroughSubject<Event, Never>` or callback/router |
| ViewModel → Data/Network | Protocol seam (`Servicing` / `Repository`) with 2 conformers: production implementation + fixture-only `Fake` |
| Models | `Codable` / domain structs & enums with explicit `.unknown` fallback for unrecognized server values |

---

## Contract — Model, Service Seam & ViewModel Outputs

```swift
import Combine
import Foundation

// CONTRACT §1 — Shared model with safe unknown enum fallback
enum DiscountStatus: String, Codable, Sendable {
    case active, expired, unknown

    init(from decoder: Decoder) throws {
        let raw = try decoder.singleValueContainer().decode(String.self)
        self = DiscountStatus(rawValue: raw.lowercased()) ?? .unknown
    }
}

struct CartItem: Codable, Equatable, Sendable {
    let id: String
    let name: String
    let priceCents: Int
}

// CONTRACT §2 — Service seam (real + fake conformers enable parallel slice development)
protocol CartServicing: Sendable {
    func fetchCart() async throws -> [CartItem]
}

// CONTRACT §3 — Finite state enum + one-shot UI events
enum CartLoadPhase: Equatable {
    case idle
    case loading
    case loaded([CartItem])
    case empty
    case failed(String)
}

enum CartEvent: Equatable {
    case showBanner(String)
}

@MainActor
final class CartViewModel: ObservableObject {
    @Published private(set) var phase: CartLoadPhase = .idle
    let events = PassthroughSubject<CartEvent, Never>()

    private let service: CartServicing
    private var loadTask: Task<Void, Never>?

    init(service: CartServicing = LiveCartService()) {
        self.service = service
    }

    func load() {
        if case .loading = phase { return } // IGNORE duplicate in-flight trigger
        loadTask?.cancel()
        phase = .loading
        loadTask = Task { [weak self] in
            guard let self else { return }
            do {
                let items = try await service.fetchCart()
                guard !Task.isCancelled else { return } // DROP cancelled callback
                phase = items.isEmpty ? .empty : .loaded(items)
            } catch is CancellationError {
                return
            } catch {
                phase = .failed("Unable to load cart")
                events.send(.showBanner("Unable to load cart"))
            }
        }
    }
}
```

### Key Rules
- Keep state `private(set)`; encode mutually exclusive states as an `enum` rather than separate `isLoading` / `error` booleans.
- When binding `@Published` in UIKit via `$phase.receive(on: DispatchQueue.main).sink { [weak self] newPhase in ... }`, always read the closure parameter `newPhase` — never `self?.viewModel.phase` (which still holds the old value during `willSet`).
- One-shot actions (toasts, banners, navigation triggers) belong in `PassthroughSubject` / router callbacks so they do not re-fire on view re-appearance.

---

## Mock — Fixture-Only Fake Conformer

```swift
// Slice B builds and tests against FakeCartService without waiting for Slice A's real API client.
struct FakeCartService: CartServicing {
    var shouldFail = false

    func fetchCart() async throws -> [CartItem] {
        if shouldFail {
            throw URLError(.badServerResponse)
        }
        return [
            CartItem(id: "item-1", name: "Starter Plan", priceCents: 1000),
            CartItem(id: "item-2", name: "Pro Add-on", priceCents: 2500),
        ]
    }
}
```

The fake returns deterministic fixtures only — never re-implement business rules inside a fake.

---

## Unit Test (Swift Testing)

```swift
import Combine
import Testing

@MainActor
@Test func emitsErrorBannerWhenFetchFails() async {
    let vm = CartViewModel(service: FakeCartService(shouldFail: true))
    var received: [CartEvent] = []
    let cancellable = vm.events.sink { received.append($0) }

    vm.load()
    try? await Task.sleep(for: .milliseconds(20))

    #expect(vm.phase == .failed("Unable to load cart"))
    #expect(received == [.showBanner("Unable to load cart")])
    cancellable.cancel()
}
```

---

## Swap — One Line at the Injection Point

```swift
// Parallel slice development / SwiftUI #Preview / Unit tests:
CartViewModel(service: FakeCartService())

// Production integration (once real service lands):
CartViewModel()
```

---

## Contract Hygiene

- Version every change with a named approver; enforce the freeze or mark it `DRAFT`.
- Number sections (`§1.1`) and cite them by number in slices and steps.
- Unknown backend values map to `.unknown` / neutral UI, never an optimistic state.
- Only shared fields belong in `CONTRACT.md` — story-private fields stay inside their slice.
- No force unwraps (`!`) or forced casts (`as!`) on runtime payloads.
