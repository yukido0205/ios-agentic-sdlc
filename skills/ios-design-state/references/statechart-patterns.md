# iOS Statechart Patterns

Reference patterns for `/ios-design-state`. Each pattern prevents a classic iOS production bug: double-submit, stale callback, boolean flag explosion, or state lost when the app is killed in background.

---

## Pattern 1: Async Submit with Double-Tap & Retry Guard

**Prevents:** Duplicate API mutations on rapid taps; getting stuck in `Submitting` on timeout; losing form input on error.

```mermaid
stateDiagram-v2
    [*] --> Editing
    Editing --> Submitting: Submit [isValid]
    Submitting --> Submitted: ApiSuccess
    Submitting --> Error: ApiFailure
    Error --> Submitting: Retry
    Error --> Editing: EditField
    Submitted --> [*]
```

| State | Event / Intent | Guard | Next State | Effect / Event |
|---|---|---|---|---|
| `Editing` | `Submit` | `isValid` | `Submitting` | `submitOrder()` |
| `Editing` | `Submit` | `!isValid` | `IGNORE` | `ShowValidationErrors` |
| `Submitting` | `Submit` | `—` | `IGNORE` | `—` *(blocks double-tap)* |
| `Submitting` | `ApiSuccess` | `—` | `Submitted` | `NavigateSuccess` |
| `Submitting` | `ApiFailure` | `—` | `Error` | `ShowRetryBanner` |
| `Error` | `Retry` | `—` | `Submitting` | `submitOrder()` |
| `Error` | `EditField` | `—` | `Editing` | `updateDraft()` |

**Lifecycle Recovery:** `App kill in background loses in-memory state: [Editing]/[Error] reopen empty unless the PRD keeps a UserDefaults draft; [Submitting] never auto-resubmits on relaunch. Background -> foreground keeps the state.`

---

## Pattern 2: Debounced Search with Stale Response Drop

**Prevents:** Older slow network response overwriting newer search query results; stale callback firing after user closes search.

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Debouncing: QueryChanged [nonBlank]
    Debouncing --> Debouncing: QueryChanged [nonBlank]
    Debouncing --> Idle: QueryCleared
    Debouncing --> Fetching: DebounceElapsed
    Fetching --> Debouncing: QueryChanged [nonBlank]
    Fetching --> Results: ApiSuccess [matchesLatestQuery]
    Fetching --> SearchError: ApiFailure
    Results --> Debouncing: QueryChanged [nonBlank]
    Results --> Idle: QueryCleared
    SearchError --> Fetching: Retry
    SearchError --> Idle: QueryCleared
    Idle --> [*]
```

| State | Event / Intent | Guard | Next State | Effect / Event |
|---|---|---|---|---|
| `Idle` | `QueryChanged` | `nonBlank` | `Debouncing` | `scheduleDebounce(reqId)` |
| `Debouncing` | `QueryChanged` | `nonBlank` | `Debouncing` | `cancelPrev & scheduleDebounce(reqId)` |
| `Debouncing` | `QueryCleared` | `—` | `Idle` | `cancelDebounce()` |
| `Debouncing` | `DebounceElapsed` | `—` | `Fetching` | `searchApi(query, reqId)` |
| `Fetching` | `QueryChanged` | `nonBlank` | `Debouncing` | `cancelJob & scheduleDebounce(reqId)` |
| `Fetching` | `ApiSuccess` | `matchesLatestQuery` | `Results` | `renderItems()` |
| `Fetching` | `ApiSuccess` | `!matchesLatestQuery` | `DROP` | `—` *(discard stale response)* |
| `Fetching` | `ApiFailure` | `—` | `SearchError` | `showErrorInline()` |
| `Idle` | `ApiSuccess` | `—` | `DROP` | `—` *(user cleared before response)* |
| `Results` | `QueryChanged` | `nonBlank` | `Debouncing` | `scheduleDebounce(reqId)` |
| `Results` | `QueryCleared` | `—` | `Idle` | `clearItems()` |
| `SearchError` | `Retry` | `—` | `Fetching` | `searchApi(query, reqId)` |
| `SearchError` | `QueryCleared` | `—` | `Idle` | `clearError()` |

**Lifecycle Recovery:** `Pop and push again starts at [Idle] (new ViewModel); the in-flight request is disposed with the DisposeBag / AnyCancellable, so its late response is a DROP. Background -> foreground keeps query and results.`

---

## Pattern 3: Composite State + Orthogonal (Parallel) Regions

**Prevents:** Combinatorial state explosion (e.g., 3 network states × 3 form states = 9 states) in multi-region screens like Checkout.

```mermaid
stateDiagram-v2
    [*] --> Active
    state Active {
        [*] --> FormReady
        FormReady --> Submitting: PlaceOrder [valid]
        Submitting --> OrderPlaced: ApiSuccess
        Submitting --> FormError: ApiFailure
        FormError --> Submitting: Retry
        FormError --> FormReady: Edit
        --
        [*] --> Online
        Online --> Offline: NetworkLost
        Offline --> Online: NetworkRestored
    }
    Active --> [*]
```

| State | Event / Intent | Guard | Next State | Effect / Event |
|---|---|---|---|---|
| `FormReady` | `PlaceOrder` | `valid && isOnline` | `Submitting` | `placeOrder()` |
| `FormReady` | `PlaceOrder` | `!isOnline` | `IGNORE` | `ShowOfflineBanner` |
| `Submitting` | `PlaceOrder` | `—` | `IGNORE` | `—` |
| `Submitting` | `ApiSuccess` | `—` | `OrderPlaced` | `NavigateReceipt` |
| `Submitting` | `ApiFailure` | `—` | `FormError` | `ShowErrorSnackbar` |
| `FormError` | `Retry` | `isOnline` | `Submitting` | `placeOrder()` |
| `FormError` | `Edit` | `—` | `FormReady` | `clearError()` |
| `Online` | `NetworkLost` | `—` | `Offline` | `showOfflineIndicator()` |
| `Offline` | `NetworkRestored` | `—` | `Online` | `hideOfflineIndicator()` |
| `OrderPlaced` | `Done` | `—` | `[*]` | `finishFlow()` |

**Lifecycle Recovery:** `Network region re-reads reachability on willEnterForeground; Form region keeps inputs while the controller lives; app kill resets both.`

---

## Pattern 4: Swift ViewModel Mapping Reference

The Transition Table maps 1-to-1 onto one `switch` over `(phase, event)`. No boolean flag soup.

```swift
enum CheckoutPhase: Equatable {
    case editing
    case submitting(requestId: UUID)
    case error(message: String)
    case submitted(orderId: String)
}

enum CheckoutEvent {
    case submit
    case retry
    case editField
    case apiSuccess(requestId: UUID, orderId: String)
    case apiFailure(requestId: UUID, message: String)
}

final class CheckoutViewModel: ObservableObject {
    @Published private(set) var phase: CheckoutPhase = .editing

    func send(_ event: CheckoutEvent) {
        switch (phase, event) {
        case (.editing, .submit):
            guard isValid else { showValidationErrors(); return } // IGNORE (guard false)
            startSubmit()
        case (.submitting, .submit):
            return // IGNORE: blocks double-tap
        case let (.submitting(current), .apiSuccess(id, orderId)):
            guard id == current else { return } // DROP: stale callback
            phase = .submitted(orderId: orderId)
        case let (.submitting(current), .apiFailure(id, message)):
            guard id == current else { return } // DROP: stale callback
            phase = .error(message: message)
        case (.error, .retry):
            startSubmit()
        case (.error, .editField):
            phase = .editing
        default:
            return // DROP: every other pair is not in the table
        }
    }

    private func startSubmit() {
        let id = UUID()
        phase = .submitting(requestId: id)
        // Perform async network call (async/await or Combine); deliver result on @MainActor as
        // send(.apiSuccess(requestId: id, ...)) or send(.apiFailure(requestId: id, ...)).
    }
}
```

Tests (Swift Testing): one case per `IGNORE`, `DROP`, guard-false and error row, e.g. send `.submit` twice and assert one network call; deliver `.apiSuccess` with an old id and assert `phase` is unchanged.
