# Payment State Diagram

```mermaid
stateDiagram-v2
    [*] --> Initiated

    Initiated --> FundsHeld : Checks pass and balance is sufficient
    Initiated --> Rejected : Checks fail or balance is insufficient

    FundsHeld --> SentToBiller : Submit payment

    SentToBiller --> Completed : Biller confirms
    SentToBiller --> Failed : Biller refuses
    SentToBiller --> Unknown : Timeout

    Unknown --> Completed : Later confirmation
    Unknown --> Failed : Refusal or reconciliation finds no payment

    Failed --> Refunded : Release held funds

    Completed --> [*]
    Rejected --> [*]
    Refunded --> [*]

    note right of Unknown
        Held funds remain reserved.
        Retry after 1, 5, and 15 minutes.
        Maximum 3 retries, then reconciliation.
    end note

    note right of Completed
        Refund requests for completed payments
        are separate and do not change this state.
    end note

    note right of SentToBiller
        For TopUpNet, if no callback arrives
        within 15 minutes, transition to Unknown.
    end note
```

