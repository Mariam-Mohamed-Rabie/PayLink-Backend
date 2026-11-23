# PayLink — Requirements Document

## 1. Problem Summary

PayLink is a bill-payment and digital wallet backend system designed to allow customers to pay their utility bills conveniently without having to visit utility company offices.

The system supports payments for electricity, water, mobile top-ups, and internet services through a digital wallet. Customers can register, manage their wallets, view their balances and transaction history, inquire about bills, and complete payments.

PayLink also integrates with multiple biller companies to process payments and handle different communication protocols. The system ensures secure and reliable financial transactions by managing wallet balances, recording every money movement, handling failed and delayed payments, and preventing duplicate payment requests.

The main goal of PayLink is to provide a reliable and efficient platform for bill payments while ensuring transaction accuracy, financial transparency, and system reliability.

## 2. Stakeholders

### 2.1 Primary Stakeholders

| Stakeholder | Description and Responsibilities |
|---|---|
| **Customer** | Registers an account, manages their digital wallet, views available and held balances and transaction history, tops up their wallet, inquires about bills, makes payments, and receives transaction notifications. |
| **Agent** | Performs bill payments on behalf of customers using a PayLink terminal and earns a commission for successful transactions. |
| **Admin** | Manages billers and their services, updates fee and limit configurations, and views daily transaction summaries and system statistics. |
| **Support Employee** | Searches for payments using their references, views complete payment histories, and blocks or unblocks customer accounts when necessary. |

### 2.2 External Stakeholders

| Stakeholder | Description and Responsibilities |
|---|---|
| **ElectroCo** | Electricity service provider that handles bill inquiries and payment requests through its integration with PayLink. |
| **AquaCo** | Water service provider that processes bill inquiries and payments using a SOAP-style XML interface. |
| **TopUpNet** | Mobile top-up provider that processes requests asynchronously and sends payment results through callbacks. |
| **NetCo** | Internet service provider that exchanges payment and settlement information with PayLink through daily CSV files. This integration is optional. |
| **Notification Providers** | External services responsible for delivering SMS, email, and push notifications to customers. |

## 3. Functional Requirements — User Stories

### US-FR-01 — Customer Registration

**Related requirement:** FR-1  
**As a** customer, **I want** to register for a PayLink account, **so that** I can use the wallet and bill-payment services.  
**Priority:** Must

**Acceptance Criteria**

1. **Given** a person who does not yet have a PayLink account, **when** they submit a valid registration request, **then** the system creates a customer account with the Basic verification level.
2. **Given** a registration request with missing or invalid required information, **when** the request is submitted, **then** the system rejects the request and reports that the registration information is invalid.
3. **Given** an existing customer account, **when** another registration request is submitted using the same account identifier, **then** the system does not create a duplicate account.

### US-FR-02 — Upgrade Customer Verification Level

**Related requirement:** FR-2  
**As a** customer, **I want** my account to be upgraded to Verified, **so that** I can use the higher payment limits.  
**Priority:** Should

**Acceptance Criteria**

1. **Given** a customer with Basic verification, **when** the account is successfully upgraded, **then** the customer's verification level becomes Verified.
2. **Given** a customer with Basic verification, **when** the account is upgraded to Verified, **then** the applicable daily payment limit changes from 5,000 EGP to 30,000 EGP.
3. **Given** a customer whose verification level is Verified, **when** the system checks the customer's daily payment limit, **then** it applies the Verified limit of 30,000 EGP.

### US-FR-03 — View Wallet Balance and Transaction History

**Related requirement:** FR-3  
**As a** customer, **I want** to view my wallet balance and transaction history, **so that** I can track my available funds and previous transactions.  
**Priority:** Must

**Acceptance Criteria**

1. **Given** an authenticated customer with a wallet, **when** they request their wallet details, **then** the system displays the available balance and held balance separately.
2. **Given** a customer with recorded wallet transactions, **when** they open their transaction history, **then** the system displays the transactions recorded for that customer's wallet.
3. **Given** a customer with no recorded transactions, **when** they request their transaction history, **then** the system displays an empty history rather than another customer's transactions.

### US-FR-04 — Top Up Wallet

**Related requirement:** FR-4  
**As a** customer, **I want** to add money to my wallet using a simulated card top-up or through an agent paying cash, **so that** I have funds available for bill payments.  
**Priority:** Must

**Acceptance Criteria**

1. **Given** a customer who chooses the simulated card option and submits a valid top-up request, **when** the simulated top-up succeeds, **then** the system adds the top-up amount to the customer's wallet.
2. **Given** a customer who gives cash to an agent for a wallet top-up, **when** the agent records the cash top-up successfully, **then** the system adds the recorded amount to the customer's wallet.
3. **Given** a top-up request that does not succeed, **when** the system processes the request, **then** the unsuccessful top-up amount is not added to the wallet.

### US-FR-05 — Record Wallet Balance Changes in the Ledger

**Related requirement:** FR-5  
**As a** system, **I want** every wallet balance change to be recorded as a ledger entry, **so that** wallet balances can be calculated from a complete record of money movements.  
**Priority:** Must

**Acceptance Criteria**

1. **Given** a successful operation that changes a wallet balance, **when** the operation is recorded, **then** the system creates a corresponding ledger entry.
2. **Given** a wallet with ledger entries, **when** the system calculates its balance, **then** the balance is calculated from those ledger entries rather than by directly overwriting a stored balance.
3. **Given** a wallet operation that does not change the balance, **when** the operation is processed, **then** the system does not create a ledger entry representing a money movement that did not occur.

### US-FR-06 — Manage Billers and Services

**Related requirement:** FR-6  
**As an** admin, **I want** to add, edit, and disable billers and their services, **so that** the biller catalog remains manageable and up to date.  
**Priority:** Must

**Acceptance Criteria**

1. **Given** an admin with permission to manage the catalog, **when** they submit the required information for a new biller or service, **then** the system adds it to the catalog.
2. **Given** an existing biller or service, **when** the admin saves valid changes, **then** the system updates the relevant catalog information.
3. **Given** an existing biller or service, **when** the admin disables it, **then** the system marks it as disabled in the catalog.
4. **Given** a user who is not an admin, **when** they attempt to add, edit, or disable a biller or service, **then** the system does not allow the management operation.

### US-FR-07 — View Available Billers and Required Input Fields

**Related requirement:** FR-7  
**As a** customer, **I want** to see the available billers and the information required by each one, **so that** I know what details to provide when making an inquiry or payment.  
**Priority:** Must

**Acceptance Criteria**

1. **Given** the biller catalog contains active billers, **when** a customer requests the biller list, **then** the system displays the available billers.
2. **Given** a customer selects a biller, **when** the system displays that biller's details, **then** it shows the input fields required by that biller.
3. **Given** a biller or service is disabled, **when** a customer requests the available biller list, **then** the disabled item is not presented as an available option.

### US-FR-08 — Inquire About a Bill Before Payment

**Related requirement:** FR-8  
**As a** customer, **I want** to inquire about my bill and see its amount, service fee, and total before paying, **so that** I can review the complete amount I will be charged.  
**Priority:** Must

**Acceptance Criteria**

1. **Given** a customer has selected a biller and supplied the required inquiry information, **when** the inquiry succeeds, **then** the system displays the bill amount returned by the biller.
2. **Given** a successful bill inquiry, **when** the system presents the inquiry result, **then** it displays the applicable service fee and the total amount before payment.
3. **Given** a bill inquiry fails, **when** the biller returns an error or does not provide a valid inquiry result, **then** the system does not present the inquiry as a successful bill result.

### US-FR-09 — Pay a Bill Using the Wallet

**Related requirement:** FR-9  
**As a** customer, **I want** to pay an inquired bill from my PayLink wallet, **so that** I can complete the payment without visiting the biller's office.  
**Priority:** Must

**Acceptance Criteria**

1. **Given** a customer has a valid bill inquiry and sufficient wallet funds, **when** they confirm the payment, **then** the system starts processing the bill payment from the wallet.
2. **Given** a customer confirms a bill payment, **when** the payment request is processed, **then** the system associates the payment with the relevant customer, biller, and payment reference.
3. **Given** a customer does not have sufficient wallet funds, **when** they attempt to pay the bill, **then** the payment is not sent to the biller.

### US-FR-10 — Handle Repeated Payment Requests Idempotently

**Related requirement:** FR-10  
**As a** customer, **I want** repeated submissions of the same payment request to return the original result, **so that** a retry does not charge me twice.  
**Priority:** Must

**Acceptance Criteria**

1. **Given** a payment request has been processed with an idempotency key, **when** the same request is submitted again with the same key, **then** the system returns the original payment result.
2. **Given** a payment request has already been processed with a particular idempotency key, **when** that key is received again, **then** the system does not create another payment or apply another wallet charge.
3. **Given** two requests have different idempotency keys, **when** they are submitted, **then** the system treats them as separate requests and processes them according to the payment rules.

### US-FR-11 — Enforce the Payment Life Cycle

**Related requirement:** FR-11  
**As a** system, **I want** every payment to follow only the defined payment-state transitions, **so that** payment processing remains consistent and invalid state changes cannot occur.  
**Priority:** Must

**Acceptance Criteria**

1. **Given** a payment is Initiated and fraud checks pass and the wallet has sufficient funds, **when** the system processes the payment, **then** its state changes to FundsHeld.
2. **Given** a payment is Initiated and fraud checks fail or funds are insufficient, **when** the system evaluates the payment, **then** its state changes to Rejected.
3. **Given** a payment is FundsHeld, **when** the payment request is sent to the biller, **then** its state changes to SentToBiller.
4. **Given** a payment is SentToBiller, **when** the biller confirms it, **then** its state changes to Completed; **when** the biller refuses it, **then** its state changes to Failed; and **when** no answer is received within the timeout, **then** its state changes to Unknown.
5. **Given** a payment is Unknown, **when** the biller later confirms the payment, **then** its state changes to Completed; **when** the biller later refuses it or reconciliation finds no payment, **then** its state changes to Failed.
6. **Given** a payment is Failed, **when** its hold is released to the wallet, **then** its state changes to Refunded.
7. **Given** a payment is Completed, Rejected, or Refunded, **when** another state transition is requested, **then** the system rejects the transition because these states are final.

### US-FR-12 — Hold Funds Before Calling the Biller and Release Them on Failure

**Related requirement:** FR-12  
**As a** customer, **I want** the payment amount to be held before PayLink contacts the biller and released if the payment fails, **so that** my wallet is protected from incorrect or incomplete charges.  
**Priority:** Must

**Acceptance Criteria**

1. **Given** a payment passes the required checks and the wallet has sufficient funds, **when** PayLink begins the biller payment request, **then** the payment amount is moved from the available balance to the held balance before the biller is called.
2. **Given** a payment is held and the biller refuses the payment, **when** the system records the payment as Failed, **then** the held amount is released back to the customer's wallet.
3. **Given** a payment times out and its result is Unknown, **when** the system is still waiting to establish whether the biller received the payment, **then** the held funds remain held and are not automatically refunded.

### US-FR-13 — Handle Timed-Out Payments and Retry Inquiries

**Related requirement:** FR-13  
**As a** system, **I want** a payment that times out to become Unknown and be re-queried according to the retry rules, **so that** PayLink can determine the final result without prematurely returning the customer's money.  
**Priority:** Must

**Acceptance Criteria**

1. **Given** a live biller has not responded within the 10-second timeout, **when** the timeout is reached, **then** the payment changes to Unknown.
2. **Given** a payment is Unknown, **when** the first retry time is reached, **then** the system re-queries the biller after 1 minute.
3. **Given** the payment remains Unknown after the first retry, **when** the next retry times are reached, **then** the system re-queries after 5 minutes and then after 15 minutes.
4. **Given** the payment remains Unknown after the maximum of 3 retries, **when** all retry attempts have been used, **then** the payment waits for reconciliation.
5. **Given** a payment is Unknown, **when** no confirmed failure has been established, **then** the system keeps the funds held rather than refunding them automatically.

### US-FR-14 — Process Asynchronous TopUpNet Callbacks and Ignore Duplicates

**Related requirement:** FR-14  
**As a** system, **I want** to accept asynchronous payment callbacks from TopUpNet and ignore duplicate callbacks, **so that** delayed payment results are processed correctly without completing or failing a payment more than once.  
**Priority:** Must

**Acceptance Criteria**

1. **Given** a payment request has been sent to TopUpNet, **when** TopUpNet sends an asynchronous callback with a valid success result, **then** the system processes the callback and updates the payment according to the defined payment life cycle.
2. **Given** a payment request has been sent to TopUpNet, **when** TopUpNet sends an asynchronous callback with a valid failed result, **then** the system processes the callback and updates the payment according to the defined payment life cycle.
3. **Given** the system has already processed a callback for a payment, **when** the same callback is received again, **then** the system ignores the duplicate and does not process the payment result a second time.
4. **Given** a duplicate callback is received, **when** the system ignores it, **then** the duplicate callback is logged.

---
