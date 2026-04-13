
# account_management.py
"""
A simple in-memory account management system for a trading simulation platform.

Features:
- Account creation
- Deposits / withdrawals (prevents negative cash)
- Buy / sell shares (prevents overspending / short selling)
- Transaction history
- Current and point-in-time reporting: holdings, cash, portfolio value, profit/loss
- Price provider integration via get_share_price(symbol) with a simple built-in implementation
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Optional, Any
import uuid


# -----------------------------
# Exceptions
# -----------------------------
class AccountManagementError(Exception):
    """Base class for all account management errors."""


class AccountNotFoundError(AccountManagementError):
    pass


class InsufficientFundsError(AccountManagementError):
    pass


class InsufficientHoldingsError(AccountManagementError):
    pass


class InvalidQuantityError(AccountManagementError):
    pass


class InvalidAmountError(AccountManagementError):
    pass


class InvalidSymbolError(AccountManagementError):
    pass


class InvalidTimestampError(AccountManagementError):
    pass


# -----------------------------
# Price Provider (simple demo)
# -----------------------------
def get_share_price(symbol: str) -> float:
    """
    Return the current share price for `symbol`.
    Simple built-in deterministic implementation for simulation/testing.

    Raises:
        InvalidSymbolError: if symbol is invalid/unknown.
    """
    if not isinstance(symbol, str) or not symbol.strip():
        raise InvalidSymbolError("Symbol must be a non-empty string.")
    sym = symbol.strip().upper()

    # Deterministic mapping for a few symbols.
    prices = {
        "AAPL": 190.00,
        "MSFT": 410.00,
        "GOOG": 175.00,
        "AMZN": 180.00,
        "TSLA": 170.00,
        "NVDA": 900.00,
        "META": 500.00,
        "SPY": 520.00,
    }
    if sym not in prices:
        raise InvalidSymbolError(f"Unknown symbol: {sym}")
    return float(prices[sym])


# -----------------------------
# Data Models
# -----------------------------
@dataclass(frozen=True)
class Transaction:
    tx_id: int
    account_id: str
    type: str  # ACCOUNT_CREATE, DEPOSIT, WITHDRAW, BUY, SELL
    timestamp: datetime
    amount: float  # cash delta (+deposit/sell, -withdraw/buy cost)
    symbol: Optional[str] = None
    quantity: Optional[float] = None
    price: Optional[float] = None
    note: Optional[str] = None


@dataclass
class Account:
    account_id: str
    created_at: datetime
    cash_balance: float = 0.0
    holdings: dict[str, float] = field(default_factory=dict)
    transactions: list[Transaction] = field(default_factory=list)
    initial_deposit: float = 0.0
    has_initial_deposit: bool = False


# -----------------------------
# Helpers
# -----------------------------
def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(ts: Optional[datetime]) -> datetime:
    if ts is None:
        return _utcnow()
    if not isinstance(ts, datetime):
        raise InvalidTimestampError("Timestamp must be a datetime.")
    if ts.tzinfo is None or ts.tzinfo.utcoffset(ts) is None:
        raise InvalidTimestampError("Timestamp must be timezone-aware (UTC recommended).")
    return ts.astimezone(timezone.utc)


def _validate_amount(amount: float) -> None:
    try:
        amt = float(amount)
    except (TypeError, ValueError):
        raise InvalidAmountError("Amount must be a number.")
    if not (amt > 0.0):
        raise InvalidAmountError("Amount must be > 0.")


def _validate_quantity(qty: float) -> None:
    try:
        q = float(qty)
    except (TypeError, ValueError):
        raise InvalidQuantityError("Quantity must be a number.")
    if not (q > 0.0):
        raise InvalidQuantityError("Quantity must be > 0.")


def _validate_symbol(symbol: str) -> str:
    if not isinstance(symbol, str):
        raise InvalidSymbolError("Symbol must be a string.")
    sym = symbol.strip().upper()
    if not sym:
        raise InvalidSymbolError("Symbol must be a non-empty string.")
    return sym


# -----------------------------
# Account Management
# -----------------------------
class AccountManagement:
    """
    In-memory account manager for a trading simulation platform.
    """

    TX_ACCOUNT_CREATE = "ACCOUNT_CREATE"
    TX_DEPOSIT = "DEPOSIT"
    TX_WITHDRAW = "WITHDRAW"
    TX_BUY = "BUY"
    TX_SELL = "SELL"

    def __init__(self, price_provider: Optional[Callable[[str], float]] = None) -> None:
        self._price_provider: Callable[[str], float] = price_provider or get_share_price
        self._accounts: dict[str, Account] = {}
        self._next_tx_id: int = 1

    # ---- internal access/recording ----
    def _get_account(self, account_id: str) -> Account:
        if account_id not in self._accounts:
            raise AccountNotFoundError(f"Account not found: {account_id}")
        return self._accounts[account_id]

    def _new_tx_id(self) -> int:
        tx_id = self._next_tx_id
        self._next_tx_id += 1
        return tx_id

    def _record_transaction(
        self,
        account: Account,
        tx_type: str,
        *,
        timestamp: datetime,
        amount: float,
        symbol: Optional[str] = None,
        quantity: Optional[float] = None,
        price: Optional[float] = None,
        note: Optional[str] = None,
    ) -> Transaction:
        tx = Transaction(
            tx_id=self._new_tx_id(),
            account_id=account.account_id,
            type=tx_type,
            timestamp=timestamp,
            amount=float(amount),
            symbol=symbol,
            quantity=None if quantity is None else float(quantity),
            price=None if price is None else float(price),
            note=note,
        )
        account.transactions.append(tx)
        return tx

    # ---- lifecycle ----
    def create_account(self, account_id: Optional[str] = None, *, timestamp: Optional[datetime] = None) -> str:
        ts = _ensure_utc(timestamp)
        acc_id = account_id if account_id is not None else str(uuid.uuid4())
        if not isinstance(acc_id, str) or not acc_id.strip():
            raise AccountManagementError("account_id must be a non-empty string (or None to auto-generate).")
        acc_id = acc_id.strip()
        if acc_id in self._accounts:
            raise AccountManagementError(f"Account already exists: {acc_id}")

        account = Account(account_id=acc_id, created_at=ts)
        self._accounts[acc_id] = account
        self._record_transaction(account, self.TX_ACCOUNT_CREATE, timestamp=ts, amount=0.0)
        return acc_id

    # ---- cash operations ----
    def deposit(
        self,
        account_id: str,
        amount: float,
        *,
        timestamp: Optional[datetime] = None,
        note: Optional[str] = None,
    ) -> Transaction:
        _validate_amount(amount)
        ts = _ensure_utc(timestamp)
        account = self._get_account(account_id)

        amt = float(amount)
        account.cash_balance += amt

        if not account.has_initial_deposit:
            account.initial_deposit = amt
            account.has_initial_deposit = True

        return self._record_transaction(
            account,
            self.TX_DEPOSIT,
            timestamp=ts,
            amount=amt,
            note=note,
        )

    def withdraw(
        self,
        account_id: str,
        amount: float,
        *,
        timestamp: Optional[datetime] = None,
        note: Optional[str] = None,
    ) -> Transaction:
        _validate_amount(amount)
        ts = _ensure_utc(timestamp)
        account = self._get_account(account_id)

        amt = float(amount)
        if account.cash_balance - amt < -1e-12:
            raise InsufficientFundsError(
                f"Insufficient funds to withdraw {amt:.2f}; cash balance is {account.cash_balance:.2f}."
            )

        account.cash_balance -= amt
        return self._record_transaction(
            account,
            self.TX_WITHDRAW,
            timestamp=ts,
            amount=-amt,
            note=note,
        )

    # ---- trading operations ----
    def buy_shares(
        self,
        account_id: str,
        symbol: str,
        quantity: float,
        *,
        timestamp: Optional[datetime] = None,
        note: Optional[str] = None,
    ) -> Transaction:
        sym = _validate_symbol(symbol)
        _validate_quantity(quantity)
        ts = _ensure_utc(timestamp)
        account = self._get_account(account_id)

        price = float(self._price_provider(sym))
        qty = float(quantity)
        cost = price * qty

        if account.cash_balance - cost < -1e-12:
            raise InsufficientFundsError(
                f"Insufficient funds to buy {qty} shares of {sym} at {price:.2f} (cost {cost:.2f}); "
                f"cash balance is {account.cash_balance:.2f}."
            )

        account.cash_balance -= cost
        account.holdings[sym] = account.holdings.get(sym, 0.0) + qty

        return self._record_transaction(
            account,
            self.TX_BUY,
            timestamp=ts,
            amount=-cost,
            symbol=sym,
            quantity=qty,
            price=price,
            note=note,
        )

    def sell_shares(
        self,
        account_id: str,
        symbol: str,
        quantity: float,
        *,
        timestamp: Optional[datetime] = None,
        note: Optional[str] = None,
    ) -> Transaction:
        sym = _validate_symbol(symbol)
        _validate_quantity(quantity)
        ts = _ensure_utc(timestamp)
        account = self._get_account(account_id)

        qty = float(quantity)
        held = account.holdings.get(sym, 0.0)
        if held + 1e-12 < qty:
            raise InsufficientHoldingsError(
                f"Insufficient holdings to sell {qty} shares of {sym}; holdings are {held}."
            )

        price = float(self._price_provider(sym))
        proceeds = price * qty

        new_qty = held - qty
        if abs(new_qty) <= 1e-12:
            account.holdings.pop(sym, None)
        else:
            account.holdings[sym] = new_qty

        account.cash_balance += proceeds

        return self._record_transaction(
            account,
            self.TX_SELL,
            timestamp=ts,
            amount=proceeds,
            symbol=sym,
            quantity=qty,
            price=price,
            note=note,
        )

    # ---- current reporting ----
    def get_cash_balance(self, account_id: str) -> float:
        account = self._get_account(account_id)
        return float(account.cash_balance)

    def get_holdings(self, account_id: str) -> dict[str, float]:
        account = self._get_account(account_id)
        return dict(account.holdings)

    def get_portfolio_value(self, account_id: str) -> float:
        account = self._get_account(account_id)
        total = float(account.cash_balance)
        for sym, qty in account.holdings.items():
            price = float(self._price_provider(sym))
            total += qty * price
        return float(total)

    def get_profit_loss(self, account_id: str, *, baseline: str = "initial_deposit") -> float:
        account = self._get_account(account_id)
        pv = self.get_portfolio_value(account_id)
        b = self._baseline_value_current(account, baseline=baseline)
        return float(pv - b)

    def _baseline_value_current(self, account: Account, *, baseline: str) -> float:
        baseline = str(baseline).strip().lower()
        totals = self._aggregate_contributions(account.transactions)
        if baseline == "initial_deposit":
            return float(account.initial_deposit if account.has_initial_deposit else 0.0)
        if baseline == "net_contributions":
            return float(totals["net_contributions"])
        if baseline == "total_deposits":
            return float(totals["total_deposits"])
        raise AccountManagementError(
            "Invalid baseline. Use one of: 'initial_deposit', 'net_contributions', 'total_deposits'."
        )

    def _aggregate_contributions(self, txs: list[Transaction]) -> dict[str, float]:
        total_deposits = 0.0
        total_withdrawals = 0.0
        for tx in txs:
            if tx.type == self.TX_DEPOSIT:
                total_deposits += tx.amount
            elif tx.type == self.TX_WITHDRAW:
                total_withdrawals += (-tx.amount)  # stored as negative delta
        return {
            "total_deposits": float(total_deposits),
            "total_withdrawals": float(total_withdrawals),
            "net_contributions": float(total_deposits - total_withdrawals),
        }

    # ---- historical reporting (point-in-time) ----
    def _replay_until(
        self,
        account: Account,
        at: datetime,
    ) -> tuple[float, dict[str, float], dict[str, float], dict[str, float], float, bool]:
        """
        Replay transactions up to and including `at`.

        Returns:
          cash_balance_at,
          holdings_at,
          aggregates: {'total_deposits', 'total_withdrawals', 'net_contributions'},
          last_trade_price: symbol->price (from BUY/SELL up to at),
          initial_deposit_at,
          has_initial_deposit_at
        """
        ts_at = _ensure_utc(at)

        cash = 0.0
        holdings: dict[str, float] = {}
        total_deposits = 0.0
        total_withdrawals = 0.0
        last_trade_price: dict[str, float] = {}
        initial_deposit_at = 0.0
        has_initial_deposit_at = False

        # Ensure deterministic order
        txs = sorted(account.transactions, key=lambda t: (t.timestamp, t.tx_id))
        for tx in txs:
            if tx.timestamp > ts_at:
                break

            if tx.type == self.TX_DEPOSIT:
                cash += tx.amount
                total_deposits += tx.amount
                if not has_initial_deposit_at:
                    initial_deposit_at = tx.amount
                    has_initial_deposit_at = True
            elif tx.type == self.TX_WITHDRAW:
                cash += tx.amount  # negative delta
                total_withdrawals += (-tx.amount)
            elif tx.type == self.TX_BUY:
                cash += tx.amount  # negative cost
                if tx.symbol is not None and tx.quantity is not None:
                    holdings[tx.symbol] = holdings.get(tx.symbol, 0.0) + tx.quantity
                if tx.symbol is not None and tx.price is not None:
                    last_trade_price[tx.symbol] = tx.price
            elif tx.type == self.TX_SELL:
                cash += tx.amount  # positive proceeds
                if tx.symbol is not None and tx.quantity is not None:
                    holdings[tx.symbol] = holdings.get(tx.symbol, 0.0) - tx.quantity
                    if abs(holdings[tx.symbol]) <= 1e-12:
                        holdings.pop(tx.symbol, None)
                if tx.symbol is not None and tx.price is not None:
                    last_trade_price[tx.symbol] = tx.price
            elif tx.type == self.TX_ACCOUNT_CREATE:
                # no-op
                pass

        aggregates = {
            "total_deposits": float(total_deposits),
            "total_withdrawals": float(total_withdrawals),
            "net_contributions": float(total_deposits - total_withdrawals),
        }
        return float(cash), dict(holdings), aggregates, dict(last_trade_price), float(initial_deposit_at), bool(
            has_initial_deposit_at
        )

    def get_cash_balance_at(self, account_id: str, at: datetime) -> float:
        account = self._get_account(account_id)
        cash, _, _, _, _, _ = self._replay_until(account, at)
        return float(cash)

    def get_holdings_at(self, account_id: str, at: datetime) -> dict[str, float]:
        account = self._get_account(account_id)
        _, holdings, _, _, _, _ = self._replay_until(account, at)
        return dict(holdings)

    def get_portfolio_value_at(self, account_id: str, at: datetime, *, price_lookup: str = "current") -> float:
        account = self._get_account(account_id)
        cash, holdings, _, last_trade_price, _, _ = self._replay_until(account, at)

        mode = str(price_lookup).strip().lower()
        total = float(cash)

        if mode == "current":
            for sym, qty in holdings.items():
                total += qty * float(self._price_provider(sym))
            return float(total)

        if mode == "execution":
            for sym, qty in holdings.items():
                if sym in last_trade_price:
                    px = float(last_trade_price[sym])
                else:
                    # Fallback to current price if never traded up to `at`
                    px = float(self._price_provider(sym))
                total += qty * px
            return float(total)

        raise AccountManagementError("Invalid price_lookup. Use 'current' or 'execution'.")

    def get_profit_loss_at(
        self,
        account_id: str,
        at: datetime,
        *,
        baseline: str = "initial_deposit",
        price_lookup: str = "current",
    ) -> float:
        account = self._get_account(account_id)
        cash, holdings, aggregates, last_trade_price, initial_dep_at, has_initial_dep_at = self._replay_until(
            account, at
        )

        pv = self.get_portfolio_value_at(account_id, at, price_lookup=price_lookup)

        bname = str(baseline).strip().lower()
        if bname == "initial_deposit":
            b = initial_dep_at if has_initial_dep_at else 0.0
        elif bname == "net_contributions":
            b = aggregates["net_contributions"]
        elif bname == "total_deposits":
            b = aggregates["total_deposits"]
        else:
            raise AccountManagementError(
                "Invalid baseline. Use one of: 'initial_deposit', 'net_contributions', 'total_deposits'."
            )
        return float(pv - float(b))

    # ---- transaction history ----
    def list_transactions(
        self,
        account_id: str,
        *,
        start: Optional[datetime] = None,
        end: Optional[datetime] = None,
        tx_type: Optional[str] = None,
        symbol: Optional[str] = None,
    ) -> list[Transaction]:
        account = self._get_account(account_id)

        start_ts = _ensure_utc(start) if start is not None else None
        end_ts = _ensure_utc(end) if end is not None else None
        if start_ts is not None and end_ts is not None and start_ts > end_ts:
            raise InvalidTimestampError("start must be <= end.")

        type_filter = tx_type.strip().upper() if isinstance(tx_type, str) and tx_type.strip() else None
        symbol_filter = _validate_symbol(symbol) if symbol is not None else None

        out: list[Transaction] = []
        for tx in sorted(account.transactions, key=lambda t: (t.timestamp, t.tx_id)):
            if start_ts is not None and tx.timestamp < start_ts:
                continue
            if end_ts is not None and tx.timestamp > end_ts:
                continue
            if type_filter is not None and tx.type != type_filter:
                continue
            if symbol_filter is not None and (tx.symbol or "").upper() != symbol_filter:
                continue
            out.append(tx)
        return out


# -----------------------------
# Optional demo
# -----------------------------
def _demo() -> None:
    am = AccountManagement()
    acc = am.create_account()
    am.deposit(acc, 10_000, note="Initial funding")
    am.buy_shares(acc, "AAPL", 10, note="Buy Apple")
    am.buy_shares(acc, "MSFT", 5, note="Buy Microsoft")
    am.sell_shares(acc, "AAPL", 2, note="Trim Apple")

    print("Account:", acc)
    print("Cash:", am.get_cash_balance(acc))
    print("Holdings:", am.get_holdings(acc))
    print("Portfolio Value:", am.get_portfolio_value(acc))
    print("P/L (initial_deposit):", am.get_profit_loss(acc, baseline="initial_deposit"))
    print("P/L (net_contributions):", am.get_profit_loss(acc, baseline="net_contributions"))

    print("\nTransactions:")
    for tx in am.list_transactions(acc):
        print(tx)


if __name__ == "__main__":
    _demo()
