# Finance statements

Status: **CSV and PDF statements are imported by the Telegram bot.** There is no
live bank connection and no open-banking adapter in this build.

## What works

- Send a `.csv` or `.pdf` bank statement to the Personal HQ Telegram bot.
- The bot detects the bank from the file name or statement text. Current profiles
  cover Revolut, Lloyds and Trading 212; other tables and text layouts fall back
  to a generic parser.
- The matching account is selected by bank name, nickname or the document
  caption. If none exists, the bot creates an account named after the bank. Edit
  its details in **Finance → Accounts**.
- Transactions are written to the same ledger as manual entries and browser CSV
  imports.
- Re-sending an updated statement updates matching transactions instead of
  duplicating them. Local category, note and exclusion choices are preserved.
- Raw files are parsed in memory/temporary storage and are not kept. Only the
  normalised transactions are stored. The upload limit is 10 MB.

## Stable overwrite keys

Every statement row gets a key built from the transaction date, amount, merchant
slug and an occurrence number for identical rows. The browser CSV importer uses
the same key. Importing the same row again updates kind, status, dates, amount,
merchant and reference while keeping local annotations.

Where a statement changes a transaction's description, a re-import can look like
a new row. This is unavoidable without a bank transaction id.

## Bank formats

- **Revolut CSV** — `Type`, `Started Date`, `Completed Date`, `Description`,
  `Amount`, `Currency`, `State`. Card payments and transfers become purchases,
  top-ups and credits become income, refunds and fees are detected.
- **Lloyds CSV and PDF** — CSV uses `Transaction Date`, `Transaction Type`,
  `Transaction Description`, `Debit Amount`, `Credit Amount`. Lloyds PDFs are
  read by positioned columns because their text layer interleaves the headers.
- **Trading 212 PDF/CSV** — executed buys and sells, deposits and withdrawals
  are recorded as transfers so they do not double-count as spending or income.
  Interest and dividends are income. Fees stay fees and the category is
  `investments`. The statement's trades and cash transactions are both read.
- **Other banks** — common date, description, amount, debit, credit, currency and
  status headers are recognised. PDFs are read through table extraction first,
  then a line-based fallback.

If a PDF is rejected, send the CSV export or a sample of the PDF; the parser can
be extended with a bank-specific profile. Do not send passwords, PINs or online
banking credentials.

## Sending from Telegram

1. Export the statement from the bank app as CSV or PDF.
2. Send it to the Personal HQ Telegram bot.
3. Optionally add a caption such as `Revolut`, `Lloyds` or `Trading 212` if the
   file name is ambiguous.
4. The bot replies with new, updated and skipped counts.

The bot uses the same owner-only chat ID and stores a short message summary in
the conversation history.

## Limits

- No automatic scheduled sync and no live account connection.
- Non-GBP rows are recorded at face value for now; FX review is a later step.
- Split transactions, transfer matching and investment cost-basis tracking are
  not implemented.
- The parser is deterministic; a PDF that cannot be read should be sent as CSV.
