# Finance and Enable Banking

Status: **local ledger implemented; live bank consent not tested**. Enable
Banking is the selected adapter, but no real bank connection, signing key or
production onboarding has been exercised. Do not describe live bank sync as
working until the owner pilot in the handoff is complete.

## What works now

- Manual entries: income, expense and saving.
- Monthly category budgets with exact minor-unit reporting.
- Accounts (manual, current/savings/credit) with holder name, sort code,
  masked last four digits and an edit flow. Full account numbers are never
  stored.
- Account context: all accounts or a single account. The summary and ledger
  follow the selection; budgets stay explicitly global.
- Deleting an account removes its imported transactions and balance snapshots
  after confirmation. Manual entries and budgets are not account-owned.
- CSV statement import with local header aliases, date/amount normalisation and
  sensitive-column stripping.
- Optional AI header mapping. Only column names are sent, never transaction
  rows, amounts, account numbers or merchant values.
- Read-only AI finance tools: `get_finance_overview` and
  `search_finance_transactions`. The assistant cannot change a budget, account,
  category or transaction.
- Idempotent imports keyed by `provider_id` per account.
- Pending exposure, booked spend, refunds, remaining and after-pending totals.
- Budget periods with allocation, carry and a closed state.
- Category annotation on imported transactions.
- Ledger drill-down with manual and bank rows combined.
- Existing savings goals.
- The existing finance proxy, owner session, CSRF and no-store rules.

The first milestone is covered by tests:

1. Create a £250 grocery budget.
2. Import a £120 purchase, a £10 refund and a £15 pending purchase.
3. See £110 booked, £15 pending, £140 remaining and £125 after pending.
4. Repeat the import and see the same result.
5. Settle the £15 and see £125 booked, £125 remaining and no second deduction.

## What is not connected yet

- Enable Banking OAuth consent, JWT signing, session exchange and revocation.
- Automatic 12-hour sync and laptop-wake catch-up.
- Bank-native balance snapshots and account UID remapping.
- Split transactions, transfer matching and FX exception review.
- Alerts, recurring-bill suggestions, trends and monthly close snapshots.
- Any AI or Telegram finance disclosure.

These are deliberate next steps, not hidden behaviour. The Finance page shows
“Manual entries only” and says live bank sync is not connected.

## CSV import

The UI accepts a CSV with this header:

```csv
provider_id,date,description,amount,currency,kind,status,category
```

- `provider_id` is optional; a stable id is generated from the date, amount and
  merchant when it is absent.
- Common aliases work locally: `transaction_date`, `posted_date`,
  `date_completed`, `description`, `payee`, `debit`, `credit`, `money_out`,
  `money_in`, `reference`, `ccy`, and similar. Dates may be `YYYY-MM-DD` or
  `DD/MM/YYYY`.
- Sensitive columns such as account number, sort code, card number, IBAN,
  address, postcode, phone, email and balance are ignored.
- If the headers are unfamiliar, **Map headers with AI** sends only the header
  names to the finance model and uses the returned mapping locally. The raw
  statement is never sent.
- `date` is `YYYY-MM-DD`.
- `amount` is a decimal; use a leading minus for a purchase, or set `kind`
  explicitly. Positive amounts default to `income` when `kind` is absent.
- `kind` is one of `purchase`, `refund`, `income`, `saving`, `fee`, `transfer`.
- `status` is `booked` or `pending`; `pending` uses the authorisation date.
- `category` is optional and can be changed later on the transaction row.
- `currency` defaults to GBP. A non-GBP row can include `gbp_amount`; otherwise
  the original amount is treated as the GBP impact and should be reviewed.

Imports are staged by the owner and committed through the API. Repeating the
same file updates bank facts without overwriting local category, note, exclusion
or review choices.

## API

All routes are under `/api/finance`, require the owner session, and are
allowlisted by the Next.js proxy.

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/api/finance?month=YYYY-MM` | All manual data, accounts, ledger and overview |
| `GET` | `/api/finance/overview?month=` | Budget and cash overview |
| `GET` | `/api/finance/transactions?month=&limit=&offset=` | Combined manual and bank ledger |
| `POST` | `/api/finance/transactions/import` | Idempotent statement rows |
| `PATCH` | `/api/finance/transactions/{id}/annotations` | Local category, note, exclusion |
| `POST` | `/api/finance/transactions/import/analyze` | Map unknown CSV headers only |
| `GET/POST` | `/api/finance/accounts` | List or create accounts |
| `PATCH` | `/api/finance/accounts/{id}` | Edit an account |
| `PUT` | `/api/finance/budgets/{id}/period` | Allocation, carry and close for a month |
| `GET` | `/api/finance/connections` | Connection attempts and status |

Money is returned as integer minor units and as a decimal string. The canonical
calculation is in `apps/api/app/finance_ledger.py`.

## Configuration placeholders

`.env.example` reserves the Enable Banking configuration without a secret:

```dotenv
FINANCE_BANK_SYNC_ENABLED=false
ENABLE_BANKING_APP_ID=
ENABLE_BANKING_PRIVATE_KEY_FILE=
ENABLE_BANKING_REDIRECT_URL=
FINANCE_SESSION_KEY_FILE=
FINANCE_SYNC_INTERVAL_HOURS=12
```

The private key and session key must be mounted read-only into the API and kept
out of Git, logs, n8n history and model prompts. The flag stays `false` until
the provider and restricted production onboarding are verified. Account setup
and application registration stay in the Enable Banking control panel; the app
does not implement a duplicate setup API.

## Enable Banking next pass

1. Pin the provider contract and fixtures from the API reference.
2. Add a server-only signer using RS256, the application id as `kid`, issuer
   `enablebanking.com`, audience `api.enablebanking.com`, and short `iat`/`exp`.
3. Add `GET /application` configuration verification and `GET /aspsps` discovery.
4. Implement single-use state, consent redirect, callback exchange and encrypted
   session reference.
5. Map provider accounts to stable local account ids; never use session UIDs as
   permanent ids.
6. Read balances and paginated transactions, commit only complete windows, and
   record coverage and gaps.
7. Add renewal, revocation and a scheduler-only `/api/finance/sync-due` route.
8. Prove one closed Revolut statement period line by line before enabling any
   automation or combined totals.

Until then, manual tracking and CSV import remain fully usable.
