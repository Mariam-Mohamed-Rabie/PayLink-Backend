# Biller contracts (ASSUMED) and integration rules

> **Status: team-defined assumptions, NOT provided by the instructors.**
> Brief section 2.4 gives only a table (protocol, speed, behaviour) and says
> teams may write the mock servers themselves. Every endpoint, field name,
> error code, header and the signing algorithm below was chosen by the team so
> that the adapters and the mocks agree. **Nothing here has been tested against a
> real ElectroCo, AquaCo or TopUpNet.** If the instructors publish real
> contracts, only the files listed in the last section change.

## What the brief says vs what we assumed

| Item | In the brief? | Our assumption |
|---|---|---|
| ElectroCo: REST/JSON, fast, inquiry by meter number, immediate confirmation | Yes | as stated |
| ElectroCo v2: field names change, amounts in piasters, every request signed | Yes (no details) | camelCase fields, integer piasters, HMAC-SHA256 signature |
| AquaCo: SOAP-style XML, 2 to 4 s, own field names and error codes, rejects payment above bill | Yes (no details) | one `/soap` endpoint, element names and result codes below |
| TopUpNet: replies "accepted", later calls back with "success" or "failed" | Yes (no details) | endpoints and payload below |
| Callback protected by a shared secret in a header | `requirements.md` A-20 (header name not given) | header `X-Callback-Secret` |
| Biller timeout 10 s, then payment is Unknown | Yes | `PAYLINK_BILLER_TIMEOUT_SECONDS=10` |

## Outcome rules (the part that protects the customer's money)

`REFUSED` releases the held money, so an adapter says REFUSED **only when it is sure
the biller did not take the payment**. Anything uncertain is `UNKNOWN` (money stays
held; Payment Processing re-queries after 1, 5 and 15 minutes).

| What happened while paying | Outcome |
|---|---|
| Biller says paid | `CONFIRMED` |
| TopUpNet says "accepted" | `ACCEPTED` (payment stays SentToBiller) |
| Biller refuses with a business error (declined, above bill, bad input, bad signature) | `REFUSED` |
| No answer within the timeout | `UNKNOWN` + error `TIMEOUT` |
| Connection broke after sending, or HTTP 5xx, or an answer we cannot understand | `UNKNOWN` |
| Biller says "reference already used" (first attempt may have worked) | `UNKNOWN`, ask `query_status` |
| Connection refused / host unreachable (request never left PayLink) | `REFUSED` + `BILLER_UNAVAILABLE` |
| Input fails our own check (nothing sent) | `REFUSED` + `INVALID_INPUT` |
| `query_status` and the biller has no record | `UNKNOWN`, never REFUSED |

Inquiries never move money, so every failure is simply an `InquiryResult.error`.

## ElectroCo (REST/JSON)

Base URL `PAYLINK_ELECTROCO_BASE_URL` (no path). Version `PAYLINK_ELECTROCO_API_VERSION` = `v1` or `v2`.

| | v1 | v2 |
|---|---|---|
| Inquiry | `POST /api/v1/inquiry` `{"meter_number"}` | `POST /api/v2/inquiry` `{"meterNo"}` |
| Pay | `POST /api/v1/payments` `{"reference","meter_number","amount":"350.00"}` | `POST /api/v2/payments` `{"paymentRef","meterNo","amountPiasters":35000}` |
| Status | `GET /api/v1/payments/{reference}` | `GET /api/v2/payments/{paymentRef}` |
| Bill / amount in reply | `bill_id`, `amount_due` (EGP text) | `billId`, `amountPiasters` (integer) |
| Transaction id in reply | `transaction_id` | `transactionId` |
| Error field | `error_code` | `errorCode` |
| Signature | none | header `X-Signature` = hex HMAC-SHA256 of `METHOD\nPATH\nBODY` with `PAYLINK_ELECTROCO_SIGNING_SECRET` |

Replies: `{"status":"ok"}` (inquiry), `{"status":"paid"}`, `{"status":"error", <error field>, "message"}`;
status query: `paid`, `failed` or HTTP 404 `{"status":"not_found"}`.

| ElectroCo error code | HTTP | PayLink `ErrorCode` |
|---|---|---|
| `METER_NOT_FOUND` | 404 | `CUSTOMER_NOT_FOUND` |
| `NO_BILL_DUE` | 409 | `NO_PAYABLE_BILL` |
| `INVALID_REQUEST` | 400 | `INVALID_INPUT` |
| `DUPLICATE_REFERENCE` | 409 | `DUPLICATE_REFERENCE` |
| `INVALID_SIGNATURE` | 401 | `AUTH_FAILED` |
| `PAYMENT_DECLINED` | 422 | `BILLER_REFUSED` |
| `INTERNAL_ERROR` / any 5xx | 500 | `BILLER_UNAVAILABLE` |
| any other | any | `BILLER_REFUSED` |

Known gap: the signature has no timestamp, so a captured request could be replayed. Add one when the real algorithm is known.

## AquaCo (SOAP-style XML)

Base URL `PAYLINK_AQUACO_BASE_URL`. Single endpoint `POST /soap`, headers
`Content-Type: text/xml; charset=utf-8` and `SOAPAction: "urn:aquaco:billing#<Operation>"`.
Body: `<soap:Envelope><soap:Body><Operation xmlns="urn:aquaco:billing">...fields...`

| Operation | Request fields | Reply fields |
|---|---|---|
| `BillInquiry` | `AccountNo` | `ResultCode`, `ResultMessage`, `AmountDue`, `BillNo` |
| `PayBill` | `AccountNo`, `TransactionId` (= payment_ref), `Amount` | `ResultCode`, `ResultMessage`, `ReceiptNo` |
| `PaymentStatus` | `TransactionId` | `ResultCode`, `ResultMessage`, `Status` (`PAID`/`FAILED`), `ReceiptNo` |

Errors arrive inside a normal HTTP 200 reply as `ResultCode`, or as a SOAP `<Fault>` (HTTP 500).

| ResultCode | Meaning | PayLink `ErrorCode` |
|---|---|---|
| `0` | success | none |
| `1001` | account not found | `CUSTOMER_NOT_FOUND` |
| `1002` | nothing to pay | `NO_PAYABLE_BILL` |
| `1003` | payment above the bill amount | `AMOUNT_MISMATCH` |
| `1004` | TransactionId already used | `DUPLICATE_REFERENCE` |
| `1005` | invalid request | `INVALID_INPUT` |
| `1006` | payment declined | `BILLER_REFUSED` |
| `1007` | unknown transaction (status only) | `UNKNOWN` outcome |
| `9000` | AquaCo internal error | `BILLER_UNAVAILABLE` |
| Fault "Client" / "Server" | malformed request / server fault | `INVALID_INPUT` / `BILLER_UNAVAILABLE` |

The adapter does not pre-check "payment above the bill": it does not know the bill, and
Payment Processing always pays the exact inquired amount (assumption A-10). AquaCo's own
rejection (1003) is what enforces it.

## TopUpNet (asynchronous REST/JSON)

Base URL `PAYLINK_TOPUPNET_BASE_URL`.

| Step | Call |
|---|---|
| Inquiry | none. The adapter validates the phone number and echoes the amount (A-10). |
| Pay | `POST /api/topup` `{"reference","phone_number","amount":"50.00","callback_url"}` -> HTTP 202 `{"status":"accepted","topupnet_reference"}` |
| Status | `GET /api/topup/{reference}` -> `accepted` / `success` / `failed`, or HTTP 404 `not_found` |
| Callback (TopUpNet -> PayLink) | `POST <callback_url>` with header `X-Callback-Secret: <PAYLINK_TOPUPNET_CALLBACK_SECRET>` and body `{"reference","topupnet_reference","status":"success"\|"failed","reason_code"?}` |

Errors (HTTP 4xx): `INVALID_PHONE`, `INVALID_AMOUNT`, `INVALID_REQUEST` -> `INVALID_INPUT`;
`DUPLICATE_REFERENCE`; `OPERATOR_REJECTED` -> `BILLER_REFUSED`; `SERVICE_UNAVAILABLE` -> `BILLER_UNAVAILABLE`.

`parse_callback()` checks the secret first (constant-time compare), then the body. Wrong or
missing secret -> `CallbackAuthError` (reply 401). Bad body -> `CallbackPayloadError` (reply 400).
It is stateless: ignoring a second callback for a payment that is already final is
Payment Processing's job.

Phone numbers must be Egyptian mobile numbers, 11 digits starting 010, 011, 012 or 015.

## Environment variables

| Variable | Default | Used by |
|---|---|---|
| `PAYLINK_BILLER_TIMEOUT_SECONDS` | `10` | all adapters |
| `PAYLINK_ELECTROCO_BASE_URL` | `http://localhost:8001` | ElectroCo |
| `PAYLINK_ELECTROCO_API_VERSION` | `v1` | ElectroCo (`v1` or `v2`) |
| `PAYLINK_ELECTROCO_SIGNING_SECRET` | not set | ElectroCo v2 (required for v2) |
| `PAYLINK_AQUACO_BASE_URL` | `http://localhost:8002` | AquaCo |
| `PAYLINK_TOPUPNET_BASE_URL` | `http://localhost:8003` | TopUpNet |
| `PAYLINK_TOPUPNET_CALLBACK_URL` | `http://localhost:8000/integrations/topupnet/callback` | sent to TopUpNet |
| `PAYLINK_TOPUPNET_CALLBACK_SECRET` | not set | TopUpNet (required) |
| `MOCK_ELECTROCO_SIGNING_SECRET` | not set | ElectroCo mock (v2 checks) |
| `MOCK_TOPUPNET_CALLBACK_SECRET` | not set | TopUpNet mock (callbacks) |
| `MOCK_AQUACO_DELAY_SECONDS` | `0` | AquaCo mock start-up delay |

Secrets have no default on purpose. `get_adapter("topupnet")` and `get_adapter("electroco")`
with v2 raise `IntegrationConfigError` until they are set.

## Mock servers

Run from the repository root (one terminal each):

```bash
MOCK_ELECTROCO_SIGNING_SECRET=dev-secret uvicorn mock_servers.electroco.main:app --port 8001
uvicorn mock_servers.aquaco.main:app --port 8002
MOCK_TOPUPNET_CALLBACK_SECRET=dev-secret uvicorn mock_servers.topupnet.main:app --port 8003
```

Every mock has `GET /health`, `POST /_mock/config`, `POST /_mock/reset` and `GET /_mock/state`.
Scenarios are chosen by magic values (meter / account number) and by `/_mock/config`.
The docstring at the top of each `mock_servers/<biller>/main.py` lists them all.
The mocks never import PayLink code.

## If the instructors publish the real contracts

| Change | Files |
|---|---|
| ElectroCo endpoints, fields, v2 changes | `paylink/integrations/adapters/electroco.py` |
| ElectroCo signing algorithm | `paylink/integrations/utils/request_signer.py` |
| AquaCo XML | `paylink/integrations/adapters/aquaco.py`, `utils/xml_handler.py` |
| TopUpNet payloads, callback header | `paylink/integrations/adapters/topupnet.py` |
| The matching mock | `mock_servers/<biller>/main.py` |

No file outside `paylink/integrations/` and `mock_servers/` changes (NFR-4).