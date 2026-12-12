"""Finance tables, statement ledger and budget periods."""

from datetime import UTC, date, datetime
from uuid import uuid4

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)

from app.owner import OWNER_ID, metadata

stamp = DateTime(timezone=True)

finance_entries = Table(
    "finance_entries",
    metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column(
        "user_id",
        Integer,
        ForeignKey("owner_account.id", ondelete="CASCADE"),
        nullable=False,
        default=OWNER_ID,
    ),
    Column("kind", String(16), nullable=False),
    Column("amount", Numeric(12, 2), nullable=False),
    Column("category", String(60), nullable=False, default=""),
    Column("note", Text, nullable=False, default=""),
    Column("occurred_on", Date, nullable=False, default=date.today),
    Column("created_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
)
Index(
    "finance_entries_user_date_idx",
    finance_entries.c.user_id,
    finance_entries.c.occurred_on.desc(),
)

finance_budgets = Table(
    "finance_budgets",
    metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column(
        "user_id",
        Integer,
        ForeignKey("owner_account.id", ondelete="CASCADE"),
        nullable=False,
        default=OWNER_ID,
    ),
    Column("category", String(60), nullable=False),
    Column("monthly_limit", Numeric(12, 2), nullable=False),
    Column("created_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
    Column("updated_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
)
Index(
    "finance_budgets_user_category_idx",
    finance_budgets.c.user_id,
    func.lower(finance_budgets.c.category),
    unique=True,
)

finance_goals = Table(
    "finance_goals",
    metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column(
        "user_id",
        Integer,
        ForeignKey("owner_account.id", ondelete="CASCADE"),
        nullable=False,
        default=OWNER_ID,
    ),
    Column("name", String(80), nullable=False),
    Column("target_amount", Numeric(12, 2), nullable=False),
    Column("saved_amount", Numeric(12, 2), nullable=False, default=0),
    Column("target_date", Date),
    Column("created_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
    Column("updated_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
)
Index("finance_goals_user_idx", finance_goals.c.user_id)

finance_accounts = Table(
    "finance_accounts",
    metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column(
        "user_id",
        Integer,
        ForeignKey("owner_account.id", ondelete="CASCADE"),
        nullable=False,
        default=OWNER_ID,
    ),
    Column("bank_name", String(80), nullable=False, default=""),
    Column("nickname", String(80), nullable=False, default=""),
    Column("masked_id", String(80), nullable=False, default=""),
    Column("holder_name", String(120), nullable=False, default=""),
    Column("sort_code", String(8), nullable=False, default=""),
    Column("account_last4", String(4), nullable=False, default=""),
    Column("iban_last4", String(4), nullable=False, default=""),
    Column("currency", String(3), nullable=False, default="GBP"),
    Column("kind", String(16), nullable=False, default="current"),
    Column("active", Boolean, nullable=False, default=True),
    Column("created_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
    Column("updated_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
    CheckConstraint(
        "kind IN ('current','savings','credit')",
        name="finance_accounts_kind_check",
    ),
)
Index(
    "finance_accounts_user_active_idx",
    finance_accounts.c.user_id,
    finance_accounts.c.active,
)
finance_transactions = Table(
    "finance_transactions",
    metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column(
        "user_id",
        Integer,
        ForeignKey("owner_account.id", ondelete="CASCADE"),
        nullable=False,
        default=OWNER_ID,
    ),
    Column(
        "account_id",
        Uuid,
        ForeignKey("finance_accounts.id", ondelete="CASCADE"),
        nullable=False,
    ),
    Column("provider_id", String(200), nullable=False),
    Column("kind", String(16), nullable=False, default="purchase"),
    Column("status", String(16), nullable=False, default="booked"),
    Column("booked_on", Date),
    Column("value_on", Date, nullable=False),
    Column("amount_minor", BigInteger, nullable=False),
    Column("currency", String(3), nullable=False, default="GBP"),
    Column("gbp_minor", BigInteger, nullable=False),
    Column("fx_rate", Numeric(18, 8)),
    Column("merchant", String(200), nullable=False, default=""),
    Column("reference", String(200), nullable=False, default=""),
    Column("category", String(60), nullable=False, default=""),
    Column("note", Text, nullable=False, default=""),
    Column("excluded", Boolean, nullable=False, default=False),
    Column("excluded_reason", String(200), nullable=False, default=""),
    Column("review_state", String(16), nullable=False, default="new"),
    Column("source", String(16), nullable=False, default="csv"),
    Column("first_seen_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
    Column("last_seen_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
    Column("created_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
    Column("updated_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
    CheckConstraint(
        "kind IN ('purchase','refund','income','saving','fee','transfer')",
        name="finance_transactions_kind_check",
    ),
    CheckConstraint(
        "status IN ('pending','booked')",
        name="finance_transactions_status_check",
    ),
    CheckConstraint(
        "source IN ('csv','manual')",
        name="finance_transactions_source_check",
    ),
    CheckConstraint(
        "review_state IN ('new','categorised','excluded','review')",
        name="finance_transactions_review_check",
    ),
    CheckConstraint(
        "amount_minor > 0",
        name="finance_transactions_amount_check",
    ),
    UniqueConstraint(
        "user_id",
        "account_id",
        "provider_id",
        name="finance_transactions_provider_key",
    ),
)
Index(
    "finance_transactions_account_date_idx",
    finance_transactions.c.user_id,
    finance_transactions.c.account_id,
    finance_transactions.c.value_on.desc(),
)
Index(
    "finance_transactions_category_date_idx",
    finance_transactions.c.user_id,
    func.lower(finance_transactions.c.category),
    finance_transactions.c.value_on.desc(),
)
Index(
    "finance_transactions_status_date_idx",
    finance_transactions.c.user_id,
    finance_transactions.c.status,
    finance_transactions.c.value_on.desc(),
)

finance_budget_periods = Table(
    "finance_budget_periods",
    metadata,
    Column("id", Uuid, primary_key=True, default=uuid4),
    Column(
        "user_id",
        Integer,
        ForeignKey("owner_account.id", ondelete="CASCADE"),
        nullable=False,
        default=OWNER_ID,
    ),
    Column("category", String(60), nullable=False),
    Column("month", Date, nullable=False),
    Column("allocation_minor", BigInteger, nullable=False),
    Column("carry_minor", BigInteger, nullable=False, default=0),
    Column("closed_at", stamp),
    Column("created_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
    Column("updated_at", stamp, nullable=False, default=lambda: datetime.now(UTC)),
    CheckConstraint(
        "allocation_minor >= 0",
        name="finance_budget_periods_allocation_check",
    ),
    UniqueConstraint(
        "user_id",
        "category",
        "month",
        name="finance_budget_periods_key",
    ),
)
Index(
    "finance_budget_periods_month_idx",
    finance_budget_periods.c.user_id,
    finance_budget_periods.c.month,
)
