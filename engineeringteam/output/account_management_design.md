```markdown
# Module Design: `account_management.py`

## Overview
A single-file, self-contained backend module that implements a simple account management system for a trading simulation platform. It supports:
- Account creation
- Deposits and withdrawals (with non-negative cash constraint)
- Buy/sell trades (with affordability and holdings constraints)
- Transaction history
- Time-point reporting: holdings, portfolio value, and P/L at any timestamp
- Current pricing via `get_share_price(symbol)` (simple included implementation)

The primary public entry point is the class:
- `AccountManagement`

The design keeps all logic in-memory (no database). Timestamps are recorded for all events, enabling historical queries.

---

## Key Concepts & Data Model

### Transaction Types
All actions are recorded as transactions:
- `ACCOUNT_CREATE`
- `DEPOSIT`
- `WITHDRAW`
- `BUY`
- `SELL`

Each transaction includes:
- `tx_id` (unique increasing int or UUID)
- `account_id`
- `type`
- `timestamp` (timezone-aware UTC `datetime`)
- `symbol` (for BUY/SELL)
- `quantity` (for BUY/SELL)
- `price` (executed price for BUY/SELL; captured at transaction time)
- `amount` (cash movement: +deposit, -withdraw, negative for buy cost, positive for sell proceeds)
- `note` (optional)

### Account State
Account is derived from transactions, but we also maintain a cached “current state” for performance:
- `cash_balance`
- `holdings` (dict: symbol -> shares)
- `initial_deposit` (first deposit amount OR sum of deposits up to a chosen definition; see below)
- `created_at`

**Initial deposit definition (recommendation):**
- Track `net_contributions = deposits - withdrawals`.
- For “profit/loss from initial deposit”: use **total deposits** as baseline (or first deposit only). Requirement says “initial deposit”; simplest:
  - `initial_deposit` = first DEPOSIT amount (0 if none)
  - P/L = portfolio_value - initial_deposit
  - Also provide an alternate metric: P/L vs net contributions (more realistic). Expose both.

---

## Public API: `AccountManagement` Class

### Class Signature
```python
class AccountManagement:
    def __init__(self, price_provider: callable | None = None) -> None: ...
```

#### Responsibilities
- Manage accounts in memory
- Record and validate all cash and trade operations
- Provide current and historical reporting
- Provide transaction listing

#### Constructor Parameters
- `price_provider`: Optional function `price_provider(symbol: str) -> float`
  - If not provided, use module-level `get_share_price(symbol)`.

---

## Exceptions

Define custom exceptions for predictable error handling:
```python
class AccountManagementError(Exception): ...
class AccountNotFoundError(AccountManagementError): ...
class InsufficientFundsError(AccountManagementError): ...
class InsufficientHoldingsError(AccountManagementError): ...
class InvalidQuantityError(AccountManagementError): ...
class InvalidAmountError(AccountManagementError): ...
class InvalidSymbolError(AccountManagementError): ...
class InvalidTimestampError(AccountManagementError): ...
```

---

## Internal Data Structures

### `@dataclass` Transaction
```python
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

@dataclass(frozen=True)
class Transaction:
    tx_id: int
    account_id: str
    type: str  # One of: ACCOUNT_CREATE, DEPOSIT, WITHDRAW, BUY, SELL
    timestamp: datetime
    amount: float  # Cash delta (+ for deposit/sell, - for withdraw/buy)
    symbol: Optional[str] = None
    quantity: Optional[float] = None
    price: Optional[float] = None
    note: Optional[str] = None
```

### `@dataclass` Account (cached state + transaction index)
```python
from dataclasses import dataclass, field

@dataclass
class Account:
    account_id: str
    created_at: datetime
    cash_balance: float = 0.0
    holdings: dict[str, float] = field(default_factory=dict)
    transactions: list[Transaction] = field(default_factory=list)
    initial_deposit: float = 0.0
    has_initial_deposit: bool = False  # to set initial_deposit on first deposit
```

---

## Module-Level Share Price Provider

### `get_share_price(symbol: str) -> float`
A simple implementation included for testing/demo purposes.

Design:
- Deterministic mapping for a handful of symbols
- For unknown symbols: raise `InvalidSymbolError` or return a default fixed price (prefer raising)

```python
def get_share_price(symbol: str) -> float:
    """
    Return the current share price for `symbol`.
    Simple built-in implementation for simulation/testing.
    """
```

---

## AccountManagement: Methods (Detailed)

### 1) Account Lifecycle

#### `create_account(account_id: str | None = None, *, timestamp: datetime | None = None) -> str`
Creates a new account.

- If `account_id` is None: generate a unique ID (e.g., UUID4 string).
- Records an `ACCOUNT_CREATE` transaction.
- Initializes cached state.

Validation:
- Prevent duplicate IDs.

Returns:
- `account_id`

Signature:
```python
def create_account(self, account_id: str | None = None, *, timestamp: datetime | None = None) -> str: ...
```

---

### 2) Cash Operations

#### `deposit(account_id: str, amount: float, *, timestamp: datetime | None = None, note: str | None = None) -> Transaction`
Adds cash to account and records a `DEPOSIT`.

Rules:
- `amount > 0`
- On first deposit only: set `initial_deposit = amount` (per “initial deposit” requirement)
- Updates `cash_balance`

Returns:
- The created `Transaction`

Signature:
```python
def deposit(self, account_id: str, amount: float, *, timestamp: datetime | None = None, note: str | None = None) -> Transaction: ...
```

#### `withdraw(account_id: str, amount: float, *, timestamp: datetime | None = None, note: str | None = None) -> Transaction`
Removes cash if it doesn’t go negative.

Rules:
- `amount > 0`
- Must satisfy `cash_balance - amount >= 0`
- Records `WITHDRAW` with negative `amount` delta

Returns:
- The created `Transaction`

Signature:
```python
def withdraw(self, account_id: str, amount: float, *, timestamp: datetime | None = None, note: str | None = None) -> Transaction: ...
```

---

### 3) Trading Operations

#### `buy_shares(account_id: str, symbol: str, quantity: float, *, timestamp: datetime | None = None, note: str | None = None) -> Transaction`
Records a BUY at current price.

Rules:
- `quantity > 0`
- `price = price_provider(symbol)` at transaction time
- `cost = price * quantity`
- Must satisfy `cash_balance >= cost`
- Updates holdings: `holdings[symbol] += quantity`
- Updates cash: `cash_balance -= cost`
- Records `BUY` transaction with:
  - `amount = -cost`, `price=price`, `quantity=quantity`, `symbol=symbol`

Returns:
- The created `Transaction`

Signature:
```python
def buy_shares(self, account_id: str, symbol: str, quantity: float, *, timestamp: datetime | None = None, note: str | None = None) -> Transaction: ...
```

#### `sell_shares(account_id: str, symbol: str, quantity: float, *, timestamp: datetime | None = None, note: str | None = None) -> Transaction`
Records a SELL at current price.

Rules:
- `quantity > 0`
- Must satisfy `holdings.get(symbol, 0) >= quantity`
- `price = price_provider(symbol)` at transaction time
- `proceeds = price * quantity`
- Updates holdings: `holdings[symbol] -= quantity` (remove key if becomes 0)
- Updates cash: `cash_balance += proceeds`
- Records `SELL` with:
  - `amount = +proceeds`, `price=price`, `quantity=quantity`, `symbol=symbol`

Returns:
- The created `Transaction`

Signature:
```python
def sell_shares(self, account_id: str, symbol: str, quantity: float, *, timestamp: datetime | None = None, note: str | None = None) -> Transaction: ...
```

---

### 4) Reporting: Current Snapshot

#### `get_cash_balance(account_id: str) -> float`
Returns current cash balance from cached state.

Signature:
```python
def get_cash_balance(self, account_id: str) -> float: ...
```

#### `get_holdings(account_id: str) -> dict[str, float]`
Returns a copy of current holdings.

Signature:
```python
def get_holdings(self, account_id: str) -> dict[str, float]: ...
```

#### `get_portfolio_value(account_id: str) -> float`
Computes current total value:
- `cash_balance + sum(quantity * current_price(symbol))`

Signature:
```python
def get_portfolio_value(self, account_id: str) -> float: ...
```

#### `get_profit_loss(account_id: str, *, baseline: str = "initial_deposit") -> float`
Returns current P/L.

Baselines:
- `"initial_deposit"`: `portfolio_value - initial_deposit`
- `"net_contributions"`: `portfolio_value - (total_deposits - total_withdrawals)`
- `"total_deposits"`: `portfolio_value - total_deposits`

Signature:
```python
def get_profit_loss(self, account_id: str, *, baseline: str = "initial_deposit") -> float: ...
```

---

### 5) Reporting: Historical (Point-in-Time)

All historical reporting uses transaction replay **up to and including** the specified timestamp.

#### `get_holdings_at(account_id: str, at: datetime) -> dict[str, float]`
Returns holdings at a point in time.

Implementation approach:
- Validate `at` is timezone-aware (or normalize).
- Replay transactions in chronological order up to `at`, applying:
  - BUY: +qty
  - SELL: -qty
- Ignore prices.

Signature:
```python
def get_holdings_at(self, account_id: str, at: datetime) -> dict[str, float]: ...
```

#### `get_cash_balance_at(account_id: str, at: datetime) -> float`
Replays transactions up to `at` applying cash deltas.

Signature:
```python
def get_cash_balance_at(self, account_id: str, at: datetime) -> float: ...
```

#### `get_portfolio_value_at(account_id: str, at: datetime, *, price_lookup: str = "current") -> float`
Portfolio value at time `at`.

Pricing modes:
- `"current"`: value holdings at `at` using **current** prices (simpler; meets “at any point in time” for holdings; but value is current-marked)
- `"execution"`: value holdings using last known execution prices up to `at` per symbol (approx historical)
  - Maintain in replay: `last_trade_price[symbol]` from BUY/SELL transactions up to `at`
  - For symbols with no trade price: fall back to current or error (choose fall back to current with note)

Signature:
```python
def get_portfolio_value_at(self, account_id: str, at: datetime, *, price_lookup: str = "current") -> float: ...
```

#### `get_profit_loss_at(account_id: str, at: datetime, *, baseline: str = "initial_deposit", price_lookup: str = "current") -> float`
P/L computed using portfolio value at `at` and baseline computed up to `at`:
- initial_deposit: first deposit at or before `at` (0 if none)
- net_contributions: deposits - withdrawals up to `at`
- total_deposits: deposits up to `at`

Signature:
```python
def get_profit_loss_at(self, account_id: str, at: datetime, *, baseline: str = "initial_deposit", price_lookup: str = "current") -> float: ...
```

---

### 6) Transaction History

#### `list_transactions(account_id: str, *, start: datetime | None = None, end: datetime | None = None, tx_type: str | None = None, symbol: str | None = None) -> list[Transaction]`
Returns transactions filtered by:
- time range `[start, end]` inclusive
- optional transaction type
- optional symbol

Return is sorted ascending by timestamp then tx_id.

Signature:
```python
def list_transactions(self, account_id: str, *, start: datetime | None = None, end: datetime | None = None, tx_type: str | None = None, symbol: str | None = None) -> list[Transaction]: ...
```

---

## Internal/Private Helpers (within module)

### Timestamp + ID Utilities
```python
def _utcnow() -> datetime: ...
def _ensure_utc(ts: datetime | None) -> datetime: ...
```

### Validation Helpers
```python
def _validate_amount(amount: float) -> None: ...
def _validate_quantity(qty: float) -> None: ...
def _validate_symbol(symbol: str) -> None: ...
```

### Account Access
```python
def _get_account(self, account_id: str) -> Account: ...
```

### Transaction Recording
Centralized method to create and append transactions and update cached state.
```python
def _record_transaction(self, account: Account, tx_type: str, *, timestamp: datetime, amount: float, symbol: str | None = None, quantity: float | None = None, price: float | None = None, note: str | None = None) -> Transaction: ...
```

### Replay Engine (for historical queries)
```python
def _replay_until(self, account: Account, at: datetime) -> tuple[float, dict[str, float], dict[str, float], dict[str, float]]:
    """
    Returns:
      cash_balance_at,
      holdings_at,
      aggregates: {'total_deposits':..., 'total_withdrawals':..., 'net_contributions':...},
      last_trade_price: symbol->price (from BUY/SELL up to at)
    """
```

---

## Invariants & Constraints
- Cash balance is never allowed to go negative on withdrawals or buys.
- Holdings are never allowed to go negative on sells.
- Quantity and amounts must be strictly positive for the corresponding actions.
- All externally visible dicts returned are copies to prevent mutation of internal state.
- Transactions are append-only; current state is derived by applying them in order (and cached for current).

---

## Minimal Demo/Test Hook (Optional, still within module)
Include a tiny CLI runner for manual testing:
```python
def _demo() -> None:
    # create account, deposit, buy/sell, report
    ...

if __name__ == "__main__":
    _demo()
```

This is optional but keeps module self-contained and easy to smoke-test.

---

## Summary of Public Surface (Engineer Checklist)

### Module: `account_management`
- `get_share_price(symbol: str) -> float`
- Exceptions: `AccountManagementError`, `AccountNotFoundError`, `InsufficientFundsError`, `InsufficientHoldingsError`, `InvalidQuantityError`, `InvalidAmountError`, `InvalidSymbolError`, `InvalidTimestampError`
- `Transaction` dataclass
- `Account` dataclass (internal but fine if left in module scope)
- `AccountManagement` class with:
  - `__init__(price_provider=None)`
  - `create_account(...) -> str`
  - `deposit(...) -> Transaction`
  - `withdraw(...) -> Transaction`
  - `buy_shares(...) -> Transaction`
  - `sell_shares(...) -> Transaction`
  - `get_cash_balance(account_id) -> float`
  - `get_holdings(account_id) -> dict[str, float]`
  - `get_portfolio_value(account_id) -> float`
  - `get_profit_loss(account_id, baseline="initial_deposit") -> float`
  - `get_cash_balance_at(account_id, at) -> float`
  - `get_holdings_at(account_id, at) -> dict[str, float]`
  - `get_portfolio_value_at(account_id, at, price_lookup="current") -> float`
  - `get_profit_loss_at(account_id, at, baseline="initial_deposit", price_lookup="current") -> float`
  - `list_transactions(account_id, start=None, end=None, tx_type=None, symbol=None) -> list[Transaction]`
```