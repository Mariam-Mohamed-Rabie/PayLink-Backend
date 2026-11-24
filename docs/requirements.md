# PayLink — Requirements Document

## 1. Problem Summary

PayLink is a bill-payment and digital wallet backend system designed to allow customers to pay their utility bills conveniently without having to visit utility company offices.

The system supports payments for electricity, water, mobile top-ups, and internet services through a digital wallet. Customers can register, manage their wallets, view their balances and transaction history, inquire about bills, and complete payments.

PayLink also integrates with multiple biller companies to process payments and handle different communication protocols. The system ensures secure and reliable financial transactions by managing wallet balances, recording every money movement, handling failed and delayed payments, and preventing duplicate payment requests.

The main goal of PayLink is to provide a reliable and efficient platform for bill payments while ensuring transaction accuracy, financial transparency, and system reliability.

---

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

---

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

1. **Given** a customer has selected ElectroCo or AquaCo and supplied the required inquiry information, **when** the inquiry succeeds, **then** the system displays the bill amount returned by the biller.
2. **Given** a customer has selected TopUpNet and entered a phone number and an amount, **when** the inputs are valid, **then** the system confirms the phone number and amount (no bill is requested from the biller) and displays the entered amount.
3. **Given** a successful inquiry for any biller, **when** the system presents the inquiry result, **then** it displays the applicable service fee and the total amount (bill amount plus service fee) before payment.
4. **Given** a bill inquiry fails, **when** the biller returns an error or does not provide a valid inquiry result, or the TopUpNet inputs are invalid, **then** the system does not present the inquiry as a successful result.

**Note:** NetCo has no live inquiry and is out of scope for this project (see A-29).

### US-FR-09 — Pay a Bill Using the Wallet

**Related requirement:** FR-9  
**As a** customer, **I want** to pay an inquired bill from my PayLink wallet, **so that** I can complete the payment without visiting the biller's office.  
**Priority:** Must

**Acceptance Criteria**

1. **Given** a customer has a valid bill inquiry and an available balance that covers the total (bill amount plus service fee), **when** they confirm the payment, **then** the system starts processing the bill payment from the wallet.
2. **Given** a customer confirms a bill payment, **when** the payment request is processed, **then** the system associates the payment with the relevant customer, biller, and payment reference.
3. **Given** a customer whose available balance does not cover the total (bill amount plus service fee), **when** they attempt to pay the bill, **then** the payment is not sent to the biller.

### US-FR-10 — Handle Repeated Payment Requests Idempotently

**Related requirement:** FR-10  
**As a** customer, **I want** repeated submissions of the same payment request to return the original result, **so that** a retry does not charge me twice.  
**Priority:** Must

**Acceptance Criteria**

1. **Given** a payment request has been processed with an idempotency key, **when** the same request is submitted again with the same key, **then** the system returns the original payment result.
2. **Given** a payment request has already been processed with a particular idempotency key, **when** that key is received again, **then** the system does not create another payment or apply another wallet charge.
3. **Given** two requests have different idempotency keys, **when** they are submitted, **then** the system treats them as separate requests and processes them according to the payment rules.
4. **Given** a payment request has been processed with an idempotency key, **when** a request with the same key but different request data is submitted, **then** the system rejects it with a conflict error and does not create a payment or apply any wallet charge.

### US-FR-11 — Enforce the Payment Life Cycle

**Related requirement:** FR-11  
**As a** system, **I want** every payment to follow only the defined payment-state transitions, **so that** payment processing remains consistent and invalid state changes cannot occur.  
**Priority:** Must

**Acceptance Criteria**

1. **Given** a payment is Initiated and fraud checks pass and the wallet has sufficient funds, **when** the system processes the payment, **then** its state changes to FundsHeld.
2. **Given** a payment is Initiated and fraud checks fail or funds are insufficient, **when** the system evaluates the payment, **then** its state changes to Rejected.
3. **Given** a payment is FundsHeld, **when** the payment request is sent to the biller, **then** its state changes to SentToBiller.
4. **Given** a payment is SentToBiller, **when** the biller confirms it, **then** its state changes to Completed.
5. **Given** a payment is SentToBiller, **when** the biller refuses it, **then** its state changes to Failed.
6. **Given** a payment is SentToBiller, **when** no answer is received within the timeout, **then** its state changes to Unknown.
7. **Given** a payment is Unknown, **when** the biller later confirms the payment (by callback, retry, or settlement file), **then** its state changes to Completed.
8. **Given** a payment is Unknown, **when** the biller later refuses the payment, **then** its state changes to Failed.
9. **Given** a payment is Unknown, **when** reconciliation finds no payment at the biller, **then** its state changes to Failed.
10. **Given** a payment is Failed, **when** its hold is released to the wallet, **then** its state changes to Refunded.
11. **Given** a payment is Completed, Rejected, or Refunded, **when** another state transition is requested, **then** the system rejects the transition because these states are final.

### US-FR-12 — Hold Funds Before Calling the Biller and Release Them on Failure

**Related requirement:** FR-12  
**As a** customer, **I want** the total amount (bill amount plus service fee) to be held before PayLink contacts the biller and released if the payment fails, **so that** my wallet is protected from incorrect or incomplete charges.  
**Priority:** Must

**Acceptance Criteria**

1. **Given** a payment passes the required checks and the wallet has sufficient funds, **when** PayLink begins the biller payment request, **then** the total amount to be held (bill amount plus service fee) is moved from the available balance to the held balance before the biller is called.
2. **Given** a payment is held and the biller refuses the payment, **when** the system records the payment as Failed, **then** the held amount is released back to the customer's wallet.
3. **Given** a payment times out and its result is Unknown, **when** the system is still waiting to establish whether the biller received the payment, **then** the held funds remain held and are not automatically refunded.
4. **Given** two payments from the same wallet arrive at the same moment and the available balance covers only one of them, **when** both are processed, **then** one payment is held and the other is Rejected, and the wallet balance never becomes negative.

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
6. **Given** a TopUpNet payment has been accepted by TopUpNet and is SentToBiller, **when** no callback is received within the configured wait time (15 minutes), **then** the payment changes to Unknown and follows the retry and reconciliation rules.

### US-FR-14 — Process Asynchronous TopUpNet Callbacks and Ignore Duplicates

**Related requirement:** FR-14  
**As a** system, **I want** to accept asynchronous payment callbacks from TopUpNet and ignore duplicate callbacks, **so that** delayed payment results are processed correctly without completing or failing a payment more than once.  
**Priority:** Must

**Acceptance Criteria**

1. **Given** a payment request has been sent to TopUpNet, **when** TopUpNet sends an asynchronous callback with a valid success result, **then** the system processes the callback and updates the payment according to the defined payment life cycle.
2. **Given** a payment request has been sent to TopUpNet, **when** TopUpNet sends an asynchronous callback with a valid failed result, **then** the system processes the callback and updates the payment according to the defined payment life cycle.
3. **Given** the system has already processed a callback for a payment, **when** the same callback is received again, **then** the system ignores the duplicate and does not process the payment result a second time.
4. **Given** a duplicate callback is received, **when** the system ignores it, **then** the duplicate callback is logged.
5. **Given** a callback with a missing or invalid shared secret, **when** it is received, **then** the system rejects it and does not change any payment.
6. **Given** a payment is already in a final state, **when** a further callback arrives, even one carrying a different result, **then** the system ignores it, leaves the payment unchanged, and logs it.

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
3. **Given** an internet bill, **when** the fee is calculated, **then** the fee is 2 EGP for amounts up to and including 200 EGP and 4 EGP for amounts above 200 EGP.
4. **Given** a promotion is configured for one biller with a start date and an end date, **when** a payment for that biller is made within the promotion period, **then** the service fee is 0.
5. **Given** a payment date outside the promotion period or a payment for another biller, **when** the fee is calculated, **then** the normal fee rule applies.
6. **Given** any fee calculation, **when** the result is produced, **then** all amounts are calculated with exact decimal types and not floating-point numbers.
7. **Given** a percentage fee that has more than 2 decimal places, **when** the fee is calculated, **then** the minimum rule is applied and the result is rounded half-up to 2 decimal places.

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

1. **Given** a bill amount below 5 EGP or above 10,000 EGP, **when** the customer submits the payment, **then** the system rejects the payment and states that the single-payment limit was not respected.
2. **Given** a Basic customer whose payments for the day plus the new payment would exceed 5,000 EGP, **when** the customer submits the payment, **then** the system rejects the payment and states that the daily limit was exceeded.
3. **Given** a Verified customer whose payments for the day plus the new payment would exceed 30,000 EGP, **when** the customer submits the payment, **then** the system rejects the payment and states that the daily limit was exceeded.
4. **Given** a payment is rejected because of a limit, **when** the rejection is recorded, **then** the payment state is Rejected, no funds are held, and the biller is not called.
5. **Given** the limit values are stored in configuration, **when** the limits are checked, **then** the system uses the configured values and not values written in the code.
6. **Given** a service has its own minimum or maximum amount in the biller catalog, **when** a payment amount is checked, **then** both the catalog limits and the global limits apply and the stricter limit wins.
7. **Given** a customer has payments in the FundsHeld, SentToBiller, Unknown, or Completed state today, **when** the daily limit is checked, **then** those payments count toward the daily total.
8. **Given** a customer has payments in the Rejected, Failed, or Refunded state today, **when** the daily limit is checked, **then** those payments do not count toward the daily total.
9. **Given** a payment is checked against the limits, **when** the amounts are compared, **then** the bill amount is used and the service fee is not counted.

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
**As a** system, **I want** to retry a failed notification (SMS, push, or email where available) 3 times and then mark it as undelivered, **so that** temporary provider problems do not cause lost messages.  
**Priority:** Should

**Acceptance Criteria**

1. **Given** a notification on any channel (SMS, push, or email where the customer has an email) fails to send, **when** the failure is detected, **then** the system retries sending it.
2. **Given** a notification continues to fail, **when** the initial attempt and 3 retries (4 attempts in total) have failed, **then** the system stops retrying and marks the notification as undelivered.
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
3. **Given** a payment in the Unknown state is listed in the settlement file, **when** reconciliation runs, **then** the payment changes to Completed.
4. **Given** a payment in the Unknown state is not listed in the settlement file, **when** reconciliation runs, **then** the payment changes to Failed.
5. **Given** the reconciliation finishes, **when** the report is created, **then** it lists matched payments, unmatched payments, and differences, with a date.
6. **Given** a settlement file is missing or invalid, **when** reconciliation runs, **then** the system reports the problem and does not change any payment.

### US-FR-27 — Request and Approve a Refund of a Completed Payment

**Related requirement:** FR-27  
**As a** customer, **I want** to request a refund of a completed payment, **so that** I can recover my money when a payment was made by mistake or was wrong.  
**Priority:** Could

**Acceptance Criteria**

1. **Given** a customer has a Completed payment, **when** they submit a refund request, **then** the system records the request as pending support approval.
2. **Given** a pending refund request, **when** a support employee approves it, **then** the system returns only the bill amount to the customer's wallet (not the service fee or the agent commission), creates the matching reversing ledger entries, and the payment remains Completed.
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

### US-FR-29 — Authenticate Users and Authorize by Role

**Related requirement:** FR-1, FR-3 (cross-cutting; see A-01 and A-02)  
**As a** user (customer, agent, support employee, or admin), **I want** to log in and only access the operations allowed for my role, **so that** my account and the system's data are protected.  
**Priority:** Must

**Acceptance Criteria**

1. **Given** a registered user with valid credentials, **when** they log in, **then** the system issues an access token that carries the user's role.
2. **Given** a login request with an unknown phone number or a wrong password, **when** it is submitted, **then** the system rejects it and does not issue a token.
3. **Given** a request to a protected operation, **when** it has no token, or the token is invalid or expired, **then** the system rejects the request.
4. **Given** an authenticated user, **when** they call an operation that their role does not allow, **then** the system denies access and the operation is not performed.
5. **Given** a customer can only access their own data, **when** a customer requests another customer's wallet or history, **then** the system denies access.
6. **Given** an account is blocked, **when** the user logs in, **then** login succeeds but payments are rejected as defined in US-FR-21.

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

---

## 5. Ambiguities, Questions, and Decisions

The project brief leaves some points open. Each one below is listed with the question it raises, the decision our team made, and the functional requirements it affects.

| Ambiguity | Question | Decision | Related FRs |
|---|---|---|---|
| **A-01 · Account identifier and login.** The brief says a customer registers but does not say what identifies an account or how users log in. | What is the unique identifier of a customer, and how do users authenticate? | The unique identifier is the mobile phone number. Registration needs name, phone number, and password; email is optional. Login uses a token (for example JWT) and each token carries a role: customer, agent, support, or admin. No real identity checks are done. | FR-1, FR-3, FR-29 |
| **A-02 · Roles and permissions.** Customers, agents, support employees, and admins all use the system, but their permissions are not defined. | Which role may call which operation? | Four fixed roles. Customer: own wallet, inquiry, payment, refund request. Agent: cash top-up and payment on behalf of a customer. Support: payment search, block/unblock, refund approval, reconciliation report, verification upgrade. Admin: billers, fee and limit configuration, daily totals. Any other access is denied. | FR-2, FR-6, FR-17, FR-20, FR-21, FR-24, FR-27, FR-28, FR-29 |
| **A-03 · How an account becomes Verified.** The brief says an account "can be upgraded" but not how. | Who upgrades an account, and is a real identity check needed? | A support employee or admin upgrades the account through a simple operation. No documents or real identity checks are simulated beyond this. The upgrade is written to the audit log. | FR-2, FR-25 |
| **A-04 · Currency and rounding.** The brief requires exact decimals and rounding but gives no scale or rounding rule. | Which currency, precision, and rounding rule do we use? | EGP is the only currency. Amounts are stored as DECIMAL with 2 places, and fees are rounded half-up to 2 places. Percentage fees (for example the 1.5% top-up fee) are rounded after the minimum rule is applied. Floating-point is never used. ElectroCo v2 piasters are converted only inside its adapter. | FR-8, FR-16, FR-5 |
| **A-05 · Transaction history content.** "Transaction history" could mean payments, top-ups, or ledger entries. | What does the history show? | History shows the wallet's ledger entries (top-ups, holds, releases, charges, refunds, commissions), newest first, with paging. Payment details are shown through the payment reference. | FR-3, FR-5 |
| **A-06 · Simulated card top-up and agent cash top-up.** The brief does not define what "simulated" means or where the agent's cash goes. | How does each top-up method work, and are there limits? | Card top-up is a fake endpoint that succeeds, except for a special test card number that fails. Only the last four digits are stored. For agent cash top-up the agent records the amount and the customer's wallet is credited; the agent's own wallet is not debited and cash handling is outside the system. The only rule is that the amount is positive. Agents earn no commission on top-ups. | FR-4, FR-17 |
| **A-07 · How balances and holds are stored.** The brief says balances come from the ledger and money has an available and a held part, but not how. | How do holds, charges, and fees appear in the ledger? | Each ledger entry has a wallet, a bucket (available or held), a signed amount, a type, and a payment reference. A hold is one debit on available and one credit on held; a release is the reverse; a charge removes the amount from held. Fee income and biller settlement go to internal system wallets. Balances are always the sum of entries. | FR-5, FR-12 |
| **A-08 · Biller catalog fields and disabling.** The brief lists billers, services, fields, and min/max amounts but not their structure or the effect of disabling. | What does a catalog entry contain, and what happens to payments in progress when a biller is disabled? | A biller has services; each service has input fields (name, type, required), a minimum and maximum amount, and an active flag. Disabling hides the biller or service from customers and stops new inquiries and payments. Payments already in progress are finished normally. | FR-6, FR-7 |
| **A-09 · Two amount limits.** There is a global limit (5 to 10,000 EGP) and a per-service min and max in the catalog. | Which limit applies? | Both apply and the stricter one wins. Limits apply to the bill amount, not to the fee. | FR-6, FR-18 |
| **A-10 · Bill inquiry for each biller.** TopUpNet has no bill to look up, NetCo has no live inquiry, and AquaCo rejects payments above the bill amount. | How does inquiry work for each biller, and can a customer pay a different amount? | ElectroCo and AquaCo return the bill from the biller. For TopUpNet the customer enters the phone number and amount, and the inquiry only validates them and shows fee and total. Customers always pay the exact inquired amount; there are no partial or higher payments. A payment requires an earlier inquiry for the same biller and inputs. | FR-8, FR-9, FR-15 |
| **A-11 · When the fee is calculated.** The fee shown at inquiry could differ from the fee at payment time if an admin changes configuration or a promotion starts or ends. | Which fee is charged? | The inquiry shows the fee as information. The fee is calculated again when the payment is created, with the current configuration, and the amount used is stored on the payment. Fees are calculated on the bill amount. Tier boundaries are inclusive: up to and including 200 EGP uses 2 EGP. | FR-8, FR-16, FR-24 |
| **A-12 · Promotion rules.** The brief says one biller can have a promotion with dates but not the details. | How does the promotion work and what happens to commission? | One promotion at a time: one biller, a start date and an end date, both included, in the Cairo time zone, stored in configuration. During it the fee is 0. Since commission is 40% of the fee actually charged, commission is also 0 for those payments. | FR-16, FR-17, FR-24 |
| **A-13 · Payment reference and idempotency key.** The brief uses a "unique reference" for the biller and an "idempotency key" from the client but does not say how they relate. | Who creates each one, and what happens if a key is reused with different data? | The client creates the idempotency key and sends it with each payment request, unique per customer. The system generates its own payment reference, used with the biller and for support search. If a key is reused with identical data, the original result is returned; with different data the request is rejected with a conflict error. Keys are stored with the payment. | FR-9, FR-10, FR-20 |
| **A-14 · Simultaneous payments from one wallet.** Two requests may arrive at the same time and the balance covers only one (hard case 4). | How do we prevent a negative balance? | The hold is made inside one database transaction that locks the wallet row, checks the available balance, and then writes the ledger entries. The second request waits, finds insufficient funds, and is Rejected. | FR-5, FR-12, FR-18 |
| **A-15 · What "day" means and what counts toward the daily limit.** The brief does not say how the day is defined or which payments count. | When does the day start, and which payments count? | A day is the calendar day in Africa/Cairo time. Payments in states FundsHeld, SentToBiller, Unknown, and Completed count; Rejected, Failed, and Refunded do not, so money returned to the wallet frees the limit again. Counting in-progress payments stops two simultaneous payments from passing the limit together. | FR-2, FR-18 |
| **A-16 · Velocity rule details.** The brief says more than 5 payments in 60 seconds blocks an account for 10 minutes, but not what is counted or what happens to the sixth payment. | Do rejected attempts count, and what happens to the payment that triggers the block? | Every payment attempt that reaches the fraud checks counts, including rejected ones. The sixth attempt within 60 seconds is rejected and starts the 10-minute block. Attempts during the block are rejected. | FR-18, FR-19 |
| **A-17 · Blocked accounts.** A block can come from the velocity rule or from a support employee, and the brief does not say what a blocked customer can still do. | What is blocked, and does unblocking remove both types of block? | A blocked account cannot make payments. It can still log in, view its wallet and history, and top up. Both block types are stored as block records with a reason. A support unblock removes any active block, and temporary blocks end by themselves after 10 minutes. | FR-19, FR-21 |
| **A-18 · Agent payments.** The brief says an agent can "pay on behalf of a customer" but not whose wallet is charged. | Which wallet pays, and when is commission credited? | The customer's wallet is charged, identified by phone number, and the payment stores the agent's identity. A customer who gives cash first receives a cash top-up from the same agent. Commission (40% of the fee) is credited to the agent's wallet only when the payment reaches Completed, including when it completes later from Unknown. | FR-4, FR-9, FR-17 |
| **A-19 · Timeout and the asynchronous TopUpNet flow.** The 10-second timeout fits live billers, but TopUpNet answers "accepted" and calls back minutes later. | What state is a TopUpNet payment in after "accepted", and what if no callback arrives? | After "accepted" the payment stays SentToBiller. The callback moves it to Completed or Failed. If no "accepted" reply arrives within 10 seconds the payment becomes Unknown. If no callback arrives within a configurable wait (15 minutes), the payment becomes Unknown and follows the normal retry and reconciliation rules. | FR-11, FR-13, FR-14 |
| **A-20 · Callback security and odd callbacks.** The brief only says duplicates must be ignored. | How is a callback trusted, and what about callbacks in unexpected situations? | Callbacks must carry a shared secret in a header, otherwise they are rejected. A callback is matched to a payment by its reference. A second callback for a payment already in a final state is ignored and logged, even if it has a different result. A callback for an Unknown payment follows the lifecycle table. | FR-14, FR-11 |
| **A-21 · Retries of Unknown payments.** The brief gives the delays (1, 5, 15 minutes) but not how they survive a restart or what happens afterwards. | How are retries scheduled, and what happens to the money after the last retry? | The retry count and the next retry time are stored in the database and a scheduler checks for due retries every 30 seconds. After the third retry the payment stays Unknown with funds held, and only a late callback, a retry result, or reconciliation can change it. It is never refunded automatically. | FR-12, FR-13 |
| **A-22 · Failed and Refunded states.** The lifecycle has Failed → Refunded when the hold is released, but not when this happens. | Is Failed a lasting state, and how does this relate to a customer refund? | When a payment becomes Failed, the hold is released in the same step and the payment moves to Refunded, so Failed is a short-lived state. This automatic release is different from the customer-requested refund in A-27. | FR-11, FR-12 |
| **A-23 · Notification channels, events, and retries.** FR-22 names SMS and push, FR-23 names SMS and email, and "retried 3 times" is unclear. | Which channels and events exist, and how many attempts are made? | Channels are SMS, push, and email (email only if the customer gave one). Notifications go to the customer for Completed and Failed (with a clear reason), and a "being processed" message for Unknown. Retry rules apply to every channel: one first attempt plus 3 retries, with a configurable short delay between them, then the notification is marked undelivered. Sending is asynchronous so a provider failure never changes the payment result. Providers are mocked. | FR-22, FR-23 |
| **A-24 · Which values admins can change.** The brief says fees and limits can be edited without redeploying but does not list the values or the effect on existing payments. | Which values are configurable, and what happens to payments already created? | All business-rule values (limits, fees, promotion, commission percentage, timeouts, retry delays) are in a configuration table that the code reads at the time of each calculation. Changes apply to new payments only. Invalid values (negative fees, minimum above maximum) are rejected. Every change is audited. | FR-16, FR-18, FR-24, FR-25 |
| **A-25 · Audit log scope.** "Every money movement and admin action" is broad, and the relation to the ledger is not stated. | What is recorded, and how is it protected? | An audit record contains actor (or "SYSTEM"), time, action, reason, affected entity, and old and new values. It is written in the same database transaction as the ledger entry or admin change. The audit table is append-only: the application offers no update or delete operation. | FR-5, FR-25 |
| **A-26 · Reconciliation details.** The brief does not give the settlement file format, schedule, or what counts as a difference. | What does the file look like, when does reconciliation run, and what is flagged? | The settlement file is a CSV with reference, amount, status, and date, loaded from a folder or upload endpoint. Reconciliation runs nightly with a configurable time and can also be started manually for demos. Payments are matched by reference and date (Cairo time). Flagged differences: in the file but missing in PayLink, Completed in PayLink but missing in the file, amount mismatch, and in the file while Failed in PayLink. Unknown payments are completed if listed and failed if not listed. All other differences are only reported and need support review, with no automatic money movement. The report is stored and can be exported. | FR-11, FR-26 |
| **A-27 · Refund of a completed payment.** Completed is final in the lifecycle, but FR-27 lets a customer ask for a refund of a completed payment. | How is this refund modelled without breaking the lifecycle? | A refund request is a separate record (pending, approved, or rejected) and the payment stays Completed. On approval by support, the bill amount is returned to the customer's wallet with reversing ledger entries; the service fee and agent commission are not returned. Only one refund per payment is allowed. Recovering money from the biller is outside the system. | FR-11, FR-25, FR-27 |
| **A-28 · Daily totals definition.** The brief lists the totals but not the exact meaning. | Which date and which payments feed each total? | Totals use one Cairo calendar day, selected by the admin. Payment counts and amounts, fees earned, and commissions paid are based on payments completed on that day. Failures per biller count payments that became Failed that day. Totals are calculated by queries when requested, with no separate summary tables. | FR-28 |
| **A-29 · NetCo is optional.** The brief says the NetCo batch integration is optional. | Do we build it? | No. NetCo is out of scope for the project. The Biller Integration module is designed so a NetCo adapter could be added later without changing other modules. | FR-15 |
| **A-30 · Mock billers.** The brief says teams may write the mock servers but does not define how they behave. | What do the mock billers do? | We write one small mock server for ElectroCo, AquaCo, and TopUpNet, run by docker compose. Each can be told to succeed, refuse with an error code, delay (for example 12 seconds), or send a duplicate callback. The tests for the hard cases use these modes. | FR-13, FR-14, FR-15 |
