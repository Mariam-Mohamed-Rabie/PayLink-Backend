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
### US-FR-15 — Support Multiple Billers with Different Formats

**Related requirement:** FR-15  
**As a** customer, **I want** to pay bills to ElectroCo, AquaCo, and TopUpNet, **so that** I can pay electricity, water, and mobile top-up bills from one place.  
**Priority:** Must

**Acceptance Criteria**

1. **Given** a customer selects ElectroCo, AquaCo, or TopUpNet, **when** they run an inquiry or payment, **then** the system communicates with that biller using its own protocol and data format (REST/JSON, SOAP-style XML, or asynchronous REST/JSON) without the customer needing to know the difference.
2. **Given** a biller returns a response in its own field names and error codes, **when** the system receives it, **then** the system translates it into one common internal result before it is used by the rest of the system.
3. **Given** one biller is unavailable or failing, **when** a customer pays a bill for a different biller, **then** that payment is processed normally.
4. **Given** a new biller is added, **when** the system is updated, **then** only a new integration and configuration are added and the existing modules are unchanged.

### US-FR-16 — Calculate Service Fees

**Related requirement:** FR-16  
**As a** customer, **I want** the service fee to be calculated correctly according to the biller and amount, **so that** I know exactly what I will be charged.  
**Priority:** Must

**Acceptance Criteria**

1. **Given** a bill for electricity or water, **when** the fee is calculated, **then** the fee is a fixed 2.50 EGP.
2. **Given** a mobile top-up bill, **when** the fee is calculated, **then** the fee is 1.5% of the amount with a minimum of 1 EGP.
3. **Given** an internet bill, **when** the fee is calculated, **then** the fee is 2 EGP for amounts up to 200 EGP and 4 EGP for amounts above 200 EGP.
4. **Given** a promotion is configured for one biller with a start date and an end date, **when** a payment for that biller is made within the promotion period, **then** the service fee is 0.
5. **Given** a payment date outside the promotion period or a payment for another biller, **when** the fee is calculated, **then** the normal fee rule applies.
6. **Given** any fee calculation, **when** the result is produced, **then** all amounts are calculated with exact decimal types and not floating-point numbers.

### US-FR-17 — Agent Pays on Behalf of a Customer and Earns Commission

**Related requirement:** FR-17  
**As an** agent, **I want** to pay a bill on behalf of a customer and earn a commission, **so that** I am rewarded for serving customers at my PayLink terminal.  
**Priority:** Should

**Acceptance Criteria**

1. **Given** an authenticated agent and a customer who wants to pay a bill, **when** the agent submits the payment through their terminal, **then** the system processes the payment and records the agent as the one who made it.
2. **Given** an agent payment reaches the Completed state, **when** the payment is completed, **then** the system credits the agent's wallet with a commission of 40% of the service fee.
3. **Given** an agent payment that does not reach the Completed state, **when** the payment is Rejected, Failed, or Refunded, **then** no commission is credited to the agent.
4. **Given** a payment made directly by a customer without an agent, **when** the payment completes, **then** no agent commission is created.
5. **Given** a commission is credited, **when** it is recorded, **then** the system creates a ledger entry for the agent's wallet.

### US-FR-18 — Reject Payments Above Single-Payment and Daily Limits

**Related requirement:** FR-18  
**As a** customer, **I want** payments that exceed the allowed limits to be rejected with a clear reason, **so that** I understand why a payment did not proceed.  
**Priority:** Must

**Acceptance Criteria**

1. **Given** a payment amount below 5 EGP or above 10,000 EGP, **when** the customer submits the payment, **then** the system rejects the payment and states that the single-payment limit was not respected.
2. **Given** a Basic customer whose payments for the day plus the new payment would exceed 5,000 EGP, **when** the customer submits the payment, **then** the system rejects the payment and states that the daily limit was exceeded.
3. **Given** a Verified customer whose payments for the day plus the new payment would exceed 30,000 EGP, **when** the customer submits the payment, **then** the system rejects the payment and states that the daily limit was exceeded.
4. **Given** a payment is rejected because of a limit, **when** the rejection is recorded, **then** the payment state is Rejected, no funds are held, and the biller is not called.
5. **Given** the limit values are stored in configuration, **when** the limits are checked, **then** the system uses the configured values and not values written in the code.

### US-FR-19 — Block Accounts That Exceed the Payment Velocity Rule

**Related requirement:** FR-19  
**As a** system, **I want** to block an account that makes more than 5 payments in 60 seconds, **so that** suspicious or automated activity is stopped.  
**Priority:** Should

**Acceptance Criteria**

1. **Given** an account has made 5 payments in the last 60 seconds, **when** it submits a sixth payment within the same 60 seconds, **then** the system rejects the payment and blocks the account for 10 minutes.
2. **Given** an account is blocked by the velocity rule, **when** it submits a payment during the 10-minute block, **then** the system rejects the payment.
3. **Given** the 10-minute block period has ended, **when** the account submits a new payment, **then** the velocity block no longer prevents the payment.
4. **Given** an account has made 5 or fewer payments in 60 seconds, **when** it submits a payment, **then** the velocity rule does not block it.

### US-FR-20 — Search Payments by Reference and View Full History

**Related requirement:** FR-20  
**As a** support employee, **I want** to search for a payment by its reference and see its full history, **so that** I can answer customer questions and investigate problems.  
**Priority:** Must

**Acceptance Criteria**

1. **Given** a support employee enters a valid payment reference, **when** they search, **then** the system displays the matching payment.
2. **Given** a payment is found, **when** the support employee opens it, **then** the system displays its full history, including each state change with its time.
3. **Given** a payment is found, **when** the support employee opens it, **then** the system also displays the related biller, amount, fee, and any notification results for that payment.
4. **Given** a reference that does not match any payment, **when** the support employee searches, **then** the system reports that no payment was found.
5. **Given** a user who is not a support employee, **when** they try to search payments by reference, **then** the system denies access.

### US-FR-21 — Block and Unblock an Account

**Related requirement:** FR-21  
**As a** support employee, **I want** to block and unblock a customer account, **so that** I can stop misuse and restore access when it is safe.  
**Priority:** Should

**Acceptance Criteria**

1. **Given** an active customer account, **when** a support employee blocks it, **then** the account is marked as blocked.
2. **Given** an account is blocked, **when** the customer submits a payment, **then** the system rejects the payment because the account is blocked.
3. **Given** a blocked customer account, **when** a support employee unblocks it, **then** the account becomes active and can submit payments again.
4. **Given** a block or unblock action is performed, **when** it is completed, **then** the system records who performed it and when.

### US-FR-22 — Notify Customers on Payment Completion and Failure

**Related requirement:** FR-22  
**As a** customer, **I want** to receive an SMS and a push message when my payment completes or fails, **so that** I know the result without checking the app.  
**Priority:** Must

**Acceptance Criteria**

1. **Given** a payment reaches the Completed state, **when** the completion is recorded, **then** the system sends the customer an SMS and a push message using the completion template.
2. **Given** a payment reaches the Failed state, **when** the failure is recorded, **then** the system sends the customer an SMS and a push message that includes a clear reason for the failure.
3. **Given** the notification provider is down when a payment completes, **when** the notification cannot be sent, **then** the payment still stays Completed.
4. **Given** a payment is in the Unknown state, **when** the customer is notified, **then** the message states that the payment is being processed and does not state success or failure.

### US-FR-23 — Retry Failed Notifications

**Related requirement:** FR-23  
**As a** system, **I want** to retry a failed SMS or email 3 times and then mark it as undelivered, **so that** temporary provider problems do not cause lost messages.  
**Priority:** Should

**Acceptance Criteria**

1. **Given** an SMS or email fails to send, **when** the failure is detected, **then** the system retries sending it.
2. **Given** a notification continues to fail, **when** 3 retries have been made, **then** the system stops retrying and marks the notification as undelivered.
3. **Given** a retry succeeds, **when** the message is sent, **then** the notification is marked as delivered and no more retries are made.
4. **Given** each send attempt, **when** it succeeds or fails, **then** the system records the attempt and its result.

### US-FR-24 — Edit Fee and Limit Values Without Redeploying

**Related requirement:** FR-24  
**As an** admin, **I want** to edit fee and limit values without redeploying the system, **so that** business rules can change quickly without a new release.  
**Priority:** Should

**Acceptance Criteria**

1. **Given** an admin with permission to manage configuration, **when** they save a valid new fee or limit value, **then** the system stores it without restarting or redeploying.
2. **Given** a configuration value has been changed, **when** a new payment is calculated or checked, **then** the system uses the new value.
3. **Given** a payment was created before a configuration change, **when** the change is saved, **then** the fee already shown for that payment is not changed.
4. **Given** an admin enters an invalid value, such as a negative fee or a minimum above the maximum, **when** they try to save it, **then** the system rejects the change and keeps the previous value.
5. **Given** a user who is not an admin, **when** they try to edit a fee or limit, **then** the system denies access.

### US-FR-25 — Write an Audit Log for Money Movements and Admin Actions

**Related requirement:** FR-25  
**As a** system, **I want** every money movement and admin action to be written to an audit log, **so that** all financial and administrative activity can be reviewed later.  
**Priority:** Must

**Acceptance Criteria**

1. **Given** a money movement such as a top-up, hold, release, charge, refund, or commission, **when** it occurs, **then** the system writes an audit record showing who performed it, when it happened, and why.
2. **Given** an admin action such as adding, editing, or disabling a biller or changing a fee or limit, **when** it is performed, **then** the system writes an audit record with who, when, and what changed.
3. **Given** an audit record exists, **when** any user or module tries to edit or delete it, **then** the system does not allow the change.
4. **Given** an operation fails and no money moves, **when** it ends, **then** the system does not write an audit record for a money movement that did not happen.

### US-FR-26 — Produce a Daily Reconciliation Report

**Related requirement:** FR-26  
**As a** support employee, **I want** the system to compare PayLink's payments with the biller's settlement file each night and produce a report, **so that** I can review any difference.  
**Priority:** Should

**Acceptance Criteria**

1. **Given** a biller's settlement file is received, **when** the nightly reconciliation runs, **then** the system compares each payment in the file with PayLink's own payment records.
2. **Given** the settlement file lists a payment that PayLink has as Failed, **when** the comparison finds the difference, **then** the difference is flagged in the reconciliation report for support to review.
3. **Given** a payment in the Unknown state is listed in the settlement file, **when** reconciliation runs, **then** the payment changes to Completed; **given** it is not listed, **then** the payment changes to Failed.
4. **Given** the reconciliation finishes, **when** the report is created, **then** it lists matched payments, unmatched payments, and differences, with a date.
5. **Given** a settlement file is missing or invalid, **when** reconciliation runs, **then** the system reports the problem and does not change any payment.

### US-FR-27 — Request and Approve a Refund of a Completed Payment

**Related requirement:** FR-27  
**As a** customer, **I want** to request a refund of a completed payment, **so that** I can recover my money when a payment was made by mistake or was wrong.  
**Priority:** Could

**Acceptance Criteria**

1. **Given** a customer has a Completed payment, **when** they submit a refund request, **then** the system records the request as pending support approval.
2. **Given** a pending refund request, **when** a support employee approves it, **then** the system returns the payment amount to the customer's wallet and creates the matching ledger entries.
3. **Given** a pending refund request, **when** a support employee rejects it, **then** no money is returned and the customer is informed of the decision.
4. **Given** a payment that is not Completed, **when** the customer requests a refund of it, **then** the system does not accept the request.
5. **Given** a refund has already been approved for a payment, **when** another refund request is made for the same payment, **then** the system does not refund it a second time.

### US-FR-28 — View Daily Totals

**Related requirement:** FR-28  
**As an** admin, **I want** to view daily totals for payments, fees earned, commissions paid, and failures per biller, **so that** I can monitor the business and detect problems.  
**Priority:** Could

**Acceptance Criteria**

1. **Given** an admin selects a date, **when** they open the daily summary, **then** the system displays the total number and amount of payments for that day.
2. **Given** payments completed on the selected date, **when** the summary is shown, **then** it displays the total fees earned and total commissions paid.
3. **Given** failed payments on the selected date, **when** the summary is shown, **then** it displays the number of failures for each biller.
4. **Given** no payments were made on the selected date, **when** the summary is requested, **then** the system displays zero totals.
5. **Given** a user who is not an admin, **when** they request the daily summary, **then** the system denies access.

---

## 4. Non-Functional Requirements

| ID | Quality | Requirement | Measurable Target | How It Is Verified | Priority |
|---|---|---|---|---|---|
| NFR-1 | Correctness | The system must never charge a customer twice for one payment and must never let a wallet balance become negative. | **0** double charges and **0** negative balances in all duplicate-request and concurrency tests. | Automated tests for hard cases 1 and 4, plus a concurrency test with many parallel payments from one wallet. | Must |
| NFR-2 | Performance | The system must process a high payment volume without slowing down or failing. | **100 payments per second** sustained for **1 minute** against the mock billers, with **0** lost or duplicated payments. | Load test run against the mock billers; the report shows the throughput number. | Must |
| NFR-3 | Resilience | An outage or failure of one biller must not stop payments to other billers. | With one biller completely failing, payments to the other **2** billers continue with a success rate of **100%**. | Automated test where one mock biller is set to fail or time out while payments to the others are sent. | Must |
| NFR-4 | Modifiability | Adding a new biller must require changes only to the Biller Integration module and configuration. | **0** changed files in the other modules (Accounts and Wallet, Payment Processing, Fees, Notifications, and so on) when a new biller is added. | Review of the file list of the commit or pull request that adds a new biller; the same check is used for the ElectroCo v2 change. | Must |
| NFR-5 | Auditability | Every money movement must have an audit record. | **100%** of money movements have an audit record containing who, when, and why. | Automated test that compares the number of ledger entries with the number of audit records, and checks that no field is empty. | Must |
| NFR-6 | Testability | The domain logic must be well covered by automated tests. | At least **70%** line coverage on domain logic, reported on every pipeline run. | Coverage report produced by the GitHub Actions pipeline; the pipeline fails if coverage falls below the target. | Must |
