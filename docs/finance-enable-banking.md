# Finance and Enable Banking

Status: **read-only sandbox adapter implemented for supported EU/EEA banks**.
The sandbox application is registered, the consent/callback flow is wired, and a
real S-Pankki sandbox account synced 97 transactions line by line.

**Enable Banking does not support UK banks.** `GET /aspsps?country=GB` returns an
empty list and its market documentation omits the United Kingdom. Revolut UK
therefore cannot be connected through Enable Banking, in sandbox or production.
Use CSV import for UK accounts; see the UK section below.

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
- Enable Banking sandbox connect flow: country and bank selection, consent
  redirect, single-use state, callback exchange and encrypted session storage.
- Account mapping by stable `identification_hash`; session UIDs are never used
  as permanent account ids.
- Read-only balances plus paginated transactions, committed through the same
  idempotent ledger as CSV rows.
- Manual **Sync** and **Disconnect** actions on the Finance page.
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

- A production Enable Banking application for supported countries. UK banks are
  not available at all.
- Production activation and restricted account linking for EU/EEA banks. A
  production app needs an HTTPS redirect URL and either a signed contract or
  “Activate by linking accounts” for personal use.
- Automatic 12-hour sync and laptop-wake catch-up. Sync is manual for now.
- Renewal prompts and a scheduler-only sync route.
- Balance history charts, coverage/gap tracking and FX exception review.
- Split transactions, transfer matching and payment initiation (payments are
  deliberately out of scope).
- Any AI or Telegram finance disclosure.

These are deliberate next steps. The Finance page shows the real connection
status and a read-only sync note.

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
| `GET` | `/api/finance/connections/meta` | Application name, environment and countries |
| `GET` | `/api/finance/connections/aspsps?country=` | Banks available in a country |
| `POST` | `/api/finance/connections/start` | Create state and return the consent URL |
| `GET` | `/api/finance/connections/callback` | Validate state, exchange code, map accounts |
| `POST` | `/api/finance/connections/{id}/sync` | Fetch balances and transactions |
| `DELETE` | `/api/finance/connections/{id}` | Revoke the provider session |

Money is returned as integer minor units and as a decimal string. The canonical
calculation is in `apps/api/app/finance_ledger.py`.

## Configuration

The sandbox application is configured with:

```dotenv
FINANCE_BANK_SYNC_ENABLED=true
ENABLE_BANKING_APP_ID=<application uuid>
ENABLE_BANKING_PRIVATE_KEY_FILE=/run/secrets/enable-banking.pem
ENABLE_BANKING_REDIRECT_URL=http://localhost:3100/api/finance/connections/callback
FINANCE_SESSION_KEY_FILE=/run/secrets/finance-session.key
FINANCE_SYNC_INTERVAL_HOURS=12
```

Put `enable-banking.pem` and `finance-session.key` in `./secrets`; compose mounts
that directory read-only at `/run/secrets`. Both files are ignored by Git. The
session key is a Fernet key (`openssl rand -base64 32 | tr '+/' '-_'`) and
encrypts the provider session id at rest.

The private key and session key must stay out of Git, logs, n8n history and
model prompts. Account setup and application registration stay in the Enable
Banking control panel; the app does not implement a duplicate setup API.

## Production checklist (supported EU/EEA banks)

1. Register a **Production** application in the Enable Banking control panel.
2. Use an HTTPS redirect, for example
   `https://<your-hq-host>/api/finance/connections/callback`.
3. Download the production `.pem`, replace `secrets/enable-banking.pem`, and
   update `ENABLE_BANKING_APP_ID` and `ENABLE_BANKING_REDIRECT_URL`.
4. Activate the app by signing the agreement or by **Activate by linking
   accounts** for restricted personal use. Restricted apps only see the accounts
   linked to them.
5. Open Finance → **Connect bank**, choose the supported country and bank,
   complete consent, then run **Sync**.

## UK banks

Enable Banking has no UK coverage: its market list has no United Kingdom and
`GET /aspsps?country=GB` is empty. Do not register a production application for
Revolut UK or another UK-only bank.

The mainstream UK aggregators are not a quick self-serve replacement for a
personal project:

- **TrueLayer** does not offer production access for personal, hobbyist or
  non-commercial projects.
- **Plaid** offers EU/UK production only through custom commercial plans.
- **GoCardless Bank Account Data** stopped new onboarding in 2025; existing
  accounts are unaffected.

The practical UK path is the existing CSV import, which already handles
Revolut-style exports and strips account numbers, sort codes, card numbers,
IBANs and addresses. Live UK sync would need a commercially contracted provider
and a new adapter; the connection/ledger model is provider-agnostic.

## Legal pages for the production application

GitHub Pages publishes the privacy and terms pages from `docs/` over HTTPS:

- Privacy: `https://toni-21.github.io/personal-hq/privacy.html`
- Terms: `https://toni-21.github.io/personal-hq/terms.html`
- Index: `https://toni-21.github.io/personal-hq/`

Use a real, monitored data-protection mailbox in the Enable Banking form. The
current pages use `dannyore001@gmail.com` as the data-protection contact.

Suggested application description:

> Personal HQ is a private, owner-operated workspace for notes, plans and
> personal finance. It uses Enable Banking to read the owner's own account
> balances and transactions on a read-only basis after explicit consent. It
> does not initiate payments or provide financial advice.

## Enable Banking next pass

1. Register and activate the production application for UK banks.
2. Prove one closed Revolut UK statement period line by line.
3. Add the 12-hour scheduler and catch-up route, with renewal prompts before
   consent expiry.
4. Read balances into the dashboard, add coverage/gap tracking and FX review.
5. Keep payments disabled; this adapter is AIS-only.

Until then, manual tracking, CSV import and the sandbox connection remain fully
usable.
