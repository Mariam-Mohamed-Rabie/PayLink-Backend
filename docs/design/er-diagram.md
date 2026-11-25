
# PayLink ER Diagram

## Core Entities

```mermaid
erDiagram
    USER {
        int user_id PK
        string name
        string mobile_number UK
        string password_hash
        string email
        string role
        string verification_level
        string account_status
        datetime created_at
    }

    WALLET{
        int wallet_id PK
        int user_id FK, UK
        string wallet_type
        string currency
        datetime created_at
    }

    LEDGER_ENTRY {
        int ledger_entry_id PK
        int wallet_id FK
        int payment_id FK
        string bucket
        decimal amount
        string entry_type
        datetime created_at
    }

    BILLER {
        int biller_id PK
        string name UK
        string status
    }

    SERVICE {
        int service_id PK
        int biller_id FK
        string name
        decimal min_amount
        decimal max_amount
        boolean is_active
    }

    SERVICE_INPUT_FIELD {
        int field_id PK
        int service_id FK
        string field_name
        string field_type
        boolean is_required
    }

    PAYMENT {
        int payment_id PK
        int customer_id FK
        int agent_id FK
        int service_id FK
        int inquiry_id FK
        string payment_reference UK
        string idempotency_key
        decimal amount
        decimal fee
        decimal total_amount
        string status
        int retry_count
        datetime next_retry_at
        datetime created_at
        datetime updated_at
    }

    INQUIRY_INPUT{
        int inquiry_input_id PK
        int inquiry_id FK
        int field_id FK
        string field_value
    }

    TOP_UP{
        int top_up_id PK
        int wallet_id FK
        int agent_id FK
        decimal amount
        string channel
        string status
        string card_last_four_digits
        datetime created_at
        datetime completed_at
    }

    PAYMENT_STATE_HISTORY {
        int history_id PK
        int payment_id FK
        string old_status
        string new_status
        datetime changed_at
    }

    REFUND_REQUEST {
        int refund_id PK
        int payment_id FK, UK
        int processed_by FK
        string status
        decimal refund_amount
        datetime requested_at
        datetime processed_at
    }

    COMMISSION {
        int commission_id PK
        int payment_id FK, UK
        int agent_id FK
        decimal amount
        datetime created_at
    }

    AUDIT_LOG{
        int audit_log_id PK
        int actor_id FK
        string action
        string affected_entity
        int affected_record_id
        string reason
        string old_values
        string new_values
        datetime created_at
    }

    NOTIFICATION{
        int notification_id PK
        int user_id FK
        int payment_id FK
        string notification_type
        string title
        string message
        string status
        datetime created_at
        datetime read_at
    }

    NOTIFICATION_ATTEMPT{
        int attempt_id PK
        int notification_id FK
        string channel
        string status
        int retry_count
        datetime attempted_at
        datetime sent_at
    }

    Promotion{
        int promotion_id PK
        int biller_id FK
        string code UK
        string description
        string discount_type
        decimal discount_value
        decimal max_discount
        datetime start_at
        datetime end_at
        boolean is_active
    }

    Configuration{
        int configuration_id PK
        string config_key UK
        string config_value
        string description
        datetime updated_at
    }

    RECONCILIATION_RUN{
        int run_id PK
        int biller_id FK
        datetime started_at
        datetime completed_at
        string status
        int total_items
        int matched_items
        int mismatched_items
    }

    RECONCILIATION_ITEM{
        int item_id PK
        int run_id FK
        int payment_id FK
        string external_reference
        string external_status
        decimal external_amount
        string result
        datetime checked_at
    }

    ACCOUNT_BLOCK{
        int block_id PK
        int user_id FK
        int performed_by FK
        string block_type
        string reason
        datetime started_at
        datetime expires_at
        datetime ended_at
    }

    INQUIRY{
        int inquiry_id PK
        int customer_id FK
        int service_id FK
        decimal bill_amount
        decimal service_fee
        decimal total_amount
        string status
        datetime created_at
        datetime expires_at
    }

    USER o|--o| WALLET : owns
    WALLET ||--o{ LEDGER_ENTRY : records
    BILLER ||--o{ SERVICE : provides
    SERVICE ||--o{ SERVICE_INPUT_FIELD : requires

    USER ||--o{ PAYMENT : makes
    USER o|--o{ PAYMENT : processes
    SERVICE ||--o{ PAYMENT : uses

    PAYMENT o|--o{ LEDGER_ENTRY : generates
    PAYMENT ||--o{ PAYMENT_STATE_HISTORY : tracks
    PAYMENT ||--o| REFUND_REQUEST : has
    PAYMENT ||--o| COMMISSION : generates

    USER ||--o{ COMMISSION : earns
    INQUIRY ||--o{ INQUIRY_INPUT : contains
    SERVICE_INPUT_FIELD ||--o{ INQUIRY_INPUT : defines
    WALLET ||--o{ TOP_UP : receives

    USER o|--o{ AUDIT_LOG : performs
    USER ||--o{ NOTIFICATION : receives
    NOTIFICATION ||--o{ NOTIFICATION_ATTEMPT : has
    BILLER ||--o{ RECONCILIATION_RUN : has

    RECONCILIATION_RUN ||--o{ RECONCILIATION_ITEM : contains
    PAYMENT o|--o{ RECONCILIATION_ITEM : checked_against
    USER ||--o{ ACCOUNT_BLOCK : has
    USER o|--o{ ACCOUNT_BLOCK : performs

    USER ||--o{ INQUIRY : makes
    SERVICE ||--o{ INQUIRY : receives
    INQUIRY ||--o| PAYMENT : leads_to
    PAYMENT o|--o{ NOTIFICATION : triggers

    BILLER ||--o{ PROMOTION : offers
    USER o|--o{ TOP_UP : processes
    USER o|--o{ REFUND_REQUEST : processes

```

## Database Constraints and Design Notes

### Unique Constraints
- USER.mobile_number must be unique.
- BILLER.name must be unique.
- PAYMENT.payment_reference must be unique.
- WALLET.user_id must be unique when it is not NULL (one wallet per user).
- REFUND_REQUEST.payment_id must be unique (at most one refund request per payment).
- COMMISSION.payment_id must be unique (at most one commission record per payment).
- PAYMENT.inquiry_id must be unique (at most one payment per inquiry).

### Composite Unique Constraints
- (PAYMENT.customer_id, PAYMENT.idempotency_key) must be unique to prevent duplicate payment requests from the same customer.
- (INQUIRY_INPUT.inquiry_id, INQUIRY_INPUT.field_id) must be unique.

### Other Notes
- Foreign keys must reference existing records.
- WALLET balances are derived from LEDGER_ENTRY records, not stored separately.
- A refund is tracked separately and does not change a Completed payment's status.
- Nullable foreign keys must allow NULL where applicable, including optional agent and system actor references.
- INQUIRY can be linked to at most one PAYMENT.