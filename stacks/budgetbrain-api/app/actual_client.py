"""
Read-only data access layer over Actual Budget, via actualpy.

Deliberately read-only for v1: this module never calls actual.commit() or
mutates transactions/budgets. The AI advises; you execute changes yourself
in Actual's own UI. If write access is wanted later (e.g. auto-creating a
"goal savings" transfer), add it as an explicit, separately-gated function
— don't fold it into these read helpers.

NOTE: this was written against the documented actualpy API (see
https://actualpy.readthedocs.io/) but not exercised against a live Actual
server in this environment (no network access here). Sanity-check the
field names below (transaction.amount, budget.balance, category.name,
account.balance) against your installed actualpy version before relying
on it — minor-version API drift is the likeliest source of bugs.
"""
import datetime
import decimal
from collections import defaultdict
from contextlib import contextmanager

from actual import Actual
from actual.queries import get_accounts, get_budgets, get_transactions

from app.config import settings


@contextmanager
def actual_session():
    with Actual(
        base_url=settings.actual_base_url,
        password=settings.actual_password,
        encryption_password=settings.actual_encryption_password,
        file=settings.actual_file,
    ) as actual:
        yield actual


def _to_date(raw) -> datetime.date | None:
    """
    Actual stores transaction dates internally as an integer in YYYYMMDD
    form (e.g. 20260802), not a Python date/datetime. Handle both that and
    a real date/datetime defensively, in case this varies by actualpy
    version or transaction source.
    """
    if raw is None:
        return None
    if isinstance(raw, datetime.date):
        return raw
    if isinstance(raw, int):
        s = str(raw)
        return datetime.date(int(s[0:4]), int(s[4:6]), int(s[6:8]))
    if isinstance(raw, str):
        return datetime.date.fromisoformat(raw)
    raise TypeError(f"Unrecognized date format from actualpy: {raw!r} ({type(raw)})")


def _cents_to_dollars(amount) -> float:
    """actualpy transaction amounts are stored as integer cents."""
    if amount is None:
        return 0.0
    return float(decimal.Decimal(amount) / 100)


def get_account_balances() -> list[dict]:
    with actual_session() as actual:
        return [
            {"account": a.name, "balance": round(float(a.balance), 2), "offbudget": bool(a.offbudget)}
            for a in get_accounts(actual.session)
        ]


def get_total_balance(on_budget_only: bool = True) -> float:
    balances = get_account_balances()
    if on_budget_only:
        balances = [b for b in balances if not b["offbudget"]]
    return round(sum(b["balance"] for b in balances), 2)


def get_spending_by_category(days: int = 30) -> list[dict]:
    """Sum of (negative = expense) transaction amounts per category over the trailing window."""
    since = datetime.date.today() - datetime.timedelta(days=days)
    totals: dict[str, float] = defaultdict(float)

    with actual_session() as actual:
        for t in get_transactions(actual.session):
            t_date = _to_date(t.date)
            if t_date is None or t_date < since:
                continue
            if t.amount is None or t.amount >= 0:
                continue  # only expenses
            cat_name = t.category.name if t.category else "Uncategorized"
            totals[cat_name] += abs(_cents_to_dollars(t.amount))

    return sorted(
        [{"category": k, "spent": round(v, 2)} for k, v in totals.items()],
        key=lambda x: -x["spent"],
    )


def get_budget_status(month: str | None = None) -> list[dict]:
    """
    Budgeted vs actual per category for a given month (YYYY-MM). Defaults
    to the current month. `budget.balance` in actualpy already reflects
    leftover (positive) or overspent (negative) for that category/month.
    """
    with actual_session() as actual:
        results = []
        for b in get_budgets(actual.session):
            results.append(
                {
                    "category": b.category.name if b.category else "Uncategorized",
                    "budgeted": _cents_to_dollars(getattr(b, "amount", None)),
                    "balance": _cents_to_dollars(b.balance),
                }
            )
        return results


def get_recent_transactions(days: int = 14, limit: int = 50) -> list[dict]:
    since = datetime.date.today() - datetime.timedelta(days=days)
    with actual_session() as actual:
        txns = [
            {
                "date": str(_to_date(t.date)),
                "payee": t.payee.name if t.payee else None,
                "category": t.category.name if t.category else "Uncategorized",
                "amount": _cents_to_dollars(t.amount),
                "notes": t.notes,
            }
            for t in get_transactions(actual.session)
            if _to_date(t.date) and _to_date(t.date) >= since
        ]
    txns.sort(key=lambda x: x["date"], reverse=True)
    return txns[:limit]


def get_average_monthly_income(months: int = 3) -> float:
    """Rough average of positive (income) transactions over the trailing N months."""
    since = datetime.date.today() - datetime.timedelta(days=30 * months)
    total = 0.0
    with actual_session() as actual:
        for t in get_transactions(actual.session):
            t_date = _to_date(t.date)
            if t_date and t_date >= since and t.amount and t.amount > 0:
                total += _cents_to_dollars(t.amount)
    return round(total / months, 2) if months else 0.0


def get_average_monthly_spend(months: int = 3) -> float:
    since = datetime.date.today() - datetime.timedelta(days=30 * months)
    total = 0.0
    with actual_session() as actual:
        for t in get_transactions(actual.session):
            t_date = _to_date(t.date)
            if t_date and t_date >= since and t.amount and t.amount < 0:
                total += abs(_cents_to_dollars(t.amount))
    return round(total / months, 2) if months else 0.0
