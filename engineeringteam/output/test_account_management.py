import unittest
from datetime import datetime, timezone, timedelta

from account_management import (
    AccountManagement,
    AccountManagementError,
    AccountNotFoundError,
    InsufficientFundsError,
    InsufficientHoldingsError,
    InvalidQuantityError,
    InvalidAmountError,
    InvalidSymbolError,
    InvalidTimestampError,
    get_share_price,
    _ensure_utc,
    _validate_amount,
    _validate_quantity,
    _validate_symbol,
)


class TestHelpersAndPriceProvider(unittest.TestCase):
    def test_get_share_price_known_symbol_and_normalization(self):
        self.assertEqual(get_share_price("AAPL"), 190.0)
        self.assertEqual(get_share_price(" aapl "), 190.0)

    def test_get_share_price_invalid_symbol_cases(self):
        with self.assertRaises(InvalidSymbolError):
            get_share_price("")
        with self.assertRaises(InvalidSymbolError):
            get_share_price("   ")
        with self.assertRaises(InvalidSymbolError):
            get_share_price("UNKNOWN")

    def test_validate_amount_accepts_positive_numeric_values(self):
        _validate_amount(1)
        _validate_amount(1.5)
        _validate_amount("2.5")

    def test_validate_amount_rejects_non_positive_or_non_numeric_values(self):
        for value in (0, -1, "abc", None):
            with self.assertRaises(InvalidAmountError):
                _validate_amount(value)

    def test_validate_quantity_accepts_positive_numeric_values(self):
        _validate_quantity(1)
        _validate_quantity(1.5)
        _validate_quantity("2.5")

    def test_validate_quantity_rejects_non_positive_or_non_numeric_values(self):
        for value in (0, -1, "abc", None):
            with self.assertRaises(InvalidQuantityError):
                _validate_quantity(value)

    def test_validate_symbol_normalizes_value(self):
        self.assertEqual(_validate_symbol(" aapl "), "AAPL")

    def test_validate_symbol_rejects_invalid_values(self):
        for value in ("", "   ", None, 123):
            with self.assertRaises(InvalidSymbolError):
                _validate_symbol(value)

    def test_ensure_utc_none_returns_timezone_aware_utc(self):
        ts = _ensure_utc(None)
        self.assertIsNotNone(ts.tzinfo)
        self.assertEqual(ts.tzinfo, timezone.utc)

    def test_ensure_utc_converts_aware_timestamp_to_utc(self):
        local_tz = timezone(timedelta(hours=-5))
        local_ts = datetime(2024, 1, 1, 12, 0, tzinfo=local_tz)
        utc_ts = _ensure_utc(local_ts)
        self.assertEqual(utc_ts.tzinfo, timezone.utc)
        self.assertEqual(utc_ts.hour, 17)

    def test_ensure_utc_rejects_invalid_timestamps(self):
        with self.assertRaises(InvalidTimestampError):
            _ensure_utc("2024-01-01")
        with self.assertRaises(InvalidTimestampError):
            _ensure_utc(datetime(2024, 1, 1, 12, 0))


class TestAccountManagementLifecycleAndCash(unittest.TestCase):
    def setUp(self):
        self.am = AccountManagement()

    def test_create_account_with_explicit_id_records_creation_transaction(self):
        ts = datetime(2024, 1, 1, 10, 0, tzinfo=timezone.utc)
        acc_id = self.am.create_account("acct-1", timestamp=ts)
        self.assertEqual(acc_id, "acct-1")

        txs = self.am.list_transactions(acc_id)
        self.assertEqual(len(txs), 1)
        self.assertEqual(txs[0].type, self.am.TX_ACCOUNT_CREATE)
        self.assertEqual(txs[0].amount, 0.0)
        self.assertEqual(txs[0].timestamp, ts)

    def test_create_account_auto_generates_id(self):
        acc_id = self.am.create_account()
        self.assertIsInstance(acc_id, str)
        self.assertTrue(acc_id)

    def test_create_account_rejects_invalid_or_duplicate_id(self):
        with self.assertRaises(AccountManagementError):
            self.am.create_account("")
        self.am.create_account("acct-1")
        with self.assertRaises(AccountManagementError):
            self.am.create_account("acct-1")

    def test_account_lookup_methods_raise_for_unknown_account(self):
        with self.assertRaises(AccountNotFoundError):
            self.am.get_cash_balance("missing")
        with self.assertRaises(AccountNotFoundError):
            self.am.get_holdings("missing")
        with self.assertRaises(AccountNotFoundError):
            self.am.list_transactions("missing")

    def test_deposit_updates_balance_sets_initial_deposit_once_and_records_note(self):
        acc_id = self.am.create_account("acct-1")
        tx1 = self.am.deposit(acc_id, 1000, note="first")
        tx2 = self.am.deposit(acc_id, 500, note="second")

        self.assertEqual(self.am.get_cash_balance(acc_id), 1500.0)

        account = self.am._get_account(acc_id)
        self.assertEqual(account.initial_deposit, 1000.0)
        self.assertTrue(account.has_initial_deposit)

        self.assertEqual(tx1.type, self.am.TX_DEPOSIT)
        self.assertEqual(tx1.amount, 1000.0)
        self.assertEqual(tx1.note, "first")
        self.assertEqual(tx2.amount, 500.0)
        self.assertEqual(tx2.note, "second")

    def test_deposit_rejects_invalid_amount(self):
        acc_id = self.am.create_account("acct-1")
        for value in (0, -1, "bad", None):
            with self.assertRaises(InvalidAmountError):
                self.am.deposit(acc_id, value)

    def test_withdraw_updates_balance_and_records_negative_amount(self):
        acc_id = self.am.create_account("acct-1")
        self.am.deposit(acc_id, 1000)
        tx = self.am.withdraw(acc_id, 250, note="atm")
        self.assertEqual(self.am.get_cash_balance(acc_id), 750.0)
        self.assertEqual(tx.type, self.am.TX_WITHDRAW)
        self.assertEqual(tx.amount, -250.0)
        self.assertEqual(tx.note, "atm")

    def test_withdraw_rejects_invalid_amount(self):
        acc_id = self.am.create_account("acct-1")
        self.am.deposit(acc_id, 100)
        for value in (0, -1, "bad", None):
            with self.assertRaises(InvalidAmountError):
                self.am.withdraw(acc_id, value)

    def test_withdraw_prevents_negative_cash_balance(self):
        acc_id = self.am.create_account("acct-1")
        self.am.deposit(acc_id, 100)
        with self.assertRaises(InsufficientFundsError):
            self.am.withdraw(acc_id, 100.01)

    def test_transaction_ids_are_sequential(self):
        acc_id = self.am.create_account("acct-1")
        self.am.deposit(acc_id, 100)
        self.am.withdraw(acc_id, 10)
        txs = self.am.list_transactions(acc_id)
        self.assertEqual([tx.tx_id for tx in txs], [1, 2, 3])


class TestTradingOperations(unittest.TestCase):
    def setUp(self):
        self.prices = {"AAPL": 100.0, "MSFT": 50.0, "SPY": 400.0}
        self.am = AccountManagement(price_provider=lambda symbol: self.prices[symbol])
        self.acc_id = self.am.create_account("acct-1")
        self.am.deposit(self.acc_id, 1000)

    def test_buy_shares_updates_cash_holdings_and_records_transaction(self):
        tx = self.am.buy_shares(self.acc_id, " aapl ", 3, note="buy apple")
        self.assertEqual(self.am.get_cash_balance(self.acc_id), 700.0)
        self.assertEqual(self.am.get_holdings(self.acc_id), {"AAPL": 3.0})
        self.assertEqual(tx.type, self.am.TX_BUY)
        self.assertEqual(tx.symbol, "AAPL")
        self.assertEqual(tx.quantity, 3.0)
        self.assertEqual(tx.price, 100.0)
        self.assertEqual(tx.amount, -300.0)
        self.assertEqual(tx.note, "buy apple")

    def test_buy_shares_accumulates_existing_holdings(self):
        self.am.buy_shares(self.acc_id, "AAPL", 2)
        self.am.buy_shares(self.acc_id, "AAPL", 1.5)
        self.assertEqual(self.am.get_holdings(self.acc_id), {"AAPL": 3.5})

    def test_buy_shares_rejects_invalid_symbol_or_quantity(self):
        with self.assertRaises(InvalidSymbolError):
            self.am.buy_shares(self.acc_id, "", 1)
        for value in (0, -1, "bad", None):
            with self.assertRaises(InvalidQuantityError):
                self.am.buy_shares(self.acc_id, "AAPL", value)

    def test_buy_shares_prevents_overspending(self):
        with self.assertRaises(InsufficientFundsError):
            self.am.buy_shares(self.acc_id, "AAPL", 20)

    def test_sell_shares_updates_cash_holdings_and_removes_symbol_when_zero(self):
        self.am.buy_shares(self.acc_id, "AAPL", 3)
        tx = self.am.sell_shares(self.acc_id, "AAPL", 3, note="close")
        self.assertEqual(self.am.get_cash_balance(self.acc_id), 1000.0)
        self.assertEqual(self.am.get_holdings(self.acc_id), {})
        self.assertEqual(tx.type, self.am.TX_SELL)
        self.assertEqual(tx.symbol, "AAPL")
        self.assertEqual(tx.quantity, 3.0)
        self.assertEqual(tx.price, 100.0)
        self.assertEqual(tx.amount, 300.0)
        self.assertEqual(tx.note, "close")

    def test_sell_shares_partial_sale_reduces_holdings(self):
        self.am.buy_shares(self.acc_id, "AAPL", 5)
        self.am.sell_shares(self.acc_id, "AAPL", 2)
        self.assertEqual(self.am.get_holdings(self.acc_id), {"AAPL": 3.0})
        self.assertEqual(self.am.get_cash_balance(self.acc_id), 700.0)

    def test_sell_shares_rejects_invalid_symbol_or_quantity(self):
        self.am.buy_shares(self.acc_id, "AAPL", 1)
        with self.assertRaises(InvalidSymbolError):
            self.am.sell_shares(self.acc_id, "", 1)
        for value in (0, -1, "bad", None):
            with self.assertRaises(InvalidQuantityError):
                self.am.sell_shares(self.acc_id, "AAPL", value)

    def test_sell_shares_prevents_selling_more_than_held(self):
        self.am.buy_shares(self.acc_id, "AAPL", 1)
        with self.assertRaises(InsufficientHoldingsError):
            self.am.sell_shares(self.acc_id, "AAPL", 1.1)

    def test_get_holdings_returns_copy_not_internal_reference(self):
        self.am.buy_shares(self.acc_id, "AAPL", 2)
        holdings = self.am.get_holdings(self.acc_id)
        holdings["AAPL"] = 999
        self.assertEqual(self.am.get_holdings(self.acc_id), {"AAPL": 2.0})


class TestCurrentReporting(unittest.TestCase):
    def setUp(self):
        self.prices = {"AAPL": 100.0, "MSFT": 50.0}
        self.am = AccountManagement(price_provider=lambda symbol: self.prices[symbol])
        self.acc_id = self.am.create_account("acct-1")
        self.am.deposit(self.acc_id, 1000)

    def test_get_portfolio_value_includes_cash_and_market_value(self):
        self.am.buy_shares(self.acc_id, "AAPL", 2)
        self.am.buy_shares(self.acc_id, "MSFT", 4)
        self.assertEqual(self.am.get_cash_balance(self.acc_id), 600.0)
        self.assertEqual(self.am.get_portfolio_value(self.acc_id), 1000.0)

    def test_get_profit_loss_with_initial_deposit_baseline(self):
        self.am.buy_shares(self.acc_id, "AAPL", 2)
        self.prices["AAPL"] = 120.0
        self.assertEqual(self.am.get_portfolio_value(self.acc_id), 1040.0)
        self.assertEqual(self.am.get_profit_loss(self.acc_id, baseline="initial_deposit"), 40.0)

    def test_get_profit_loss_with_net_contributions_and_total_deposits_baselines(self):
        self.am.deposit(self.acc_id, 500)
        self.am.withdraw(self.acc_id, 200)
        self.assertEqual(self.am.get_portfolio_value(self.acc_id), 1300.0)
        self.assertEqual(self.am.get_profit_loss(self.acc_id, baseline="net_contributions"), 0.0)
        self.assertEqual(self.am.get_profit_loss(self.acc_id, baseline="total_deposits"), -200.0)

    def test_get_profit_loss_invalid_baseline_raises_error(self):
        with self.assertRaises(AccountManagementError):
            self.am.get_profit_loss(self.acc_id, baseline="bad")

    def test_aggregate_contributions(self):
        self.am.deposit(self.acc_id, 500)
        self.am.withdraw(self.acc_id, 100)
        account = self.am._get_account(self.acc_id)
        totals = self.am._aggregate_contributions(account.transactions)
        self.assertEqual(
            totals,
            {
                "total_deposits": 1500.0,
                "total_withdrawals": 100.0,
                "net_contributions": 1400.0,
            },
        )


class TestHistoricalReporting(unittest.TestCase):
    def setUp(self):
        self.prices = {"AAPL": 100.0, "MSFT": 50.0}
        self.am = AccountManagement(price_provider=lambda symbol: self.prices[symbol])

        self.t0 = datetime(2024, 1, 1, 9, 0, tzinfo=timezone.utc)
        self.t1 = datetime(2024, 1, 1, 10, 0, tzinfo=timezone.utc)
        self.t2 = datetime(2024, 1, 1, 11, 0, tzinfo=timezone.utc)
        self.t3 = datetime(2024, 1, 1, 12, 0, tzinfo=timezone.utc)
        self.t4 = datetime(2024, 1, 1, 13, 0, tzinfo=timezone.utc)

        self.acc_id = self.am.create_account("acct-1", timestamp=self.t0)
        self.am.deposit(self.acc_id, 1000, timestamp=self.t1)
        self.am.buy_shares(self.acc_id, "AAPL", 2, timestamp=self.t2)
        self.am.withdraw(self.acc_id, 100, timestamp=self.t3)
        self.am.sell_shares(self.acc_id, "AAPL", 1, timestamp=self.t4)

    def test_get_cash_balance_at_replays_transactions_up_to_timestamp(self):
        self.assertEqual(self.am.get_cash_balance_at(self.acc_id, self.t0), 0.0)
        self.assertEqual(self.am.get_cash_balance_at(self.acc_id, self.t1), 1000.0)
        self.assertEqual(self.am.get_cash_balance_at(self.acc_id, self.t2), 800.0)
        self.assertEqual(self.am.get_cash_balance_at(self.acc_id, self.t3), 700.0)
        self.assertEqual(self.am.get_cash_balance_at(self.acc_id, self.t4), 800.0)

    def test_get_holdings_at_replays_transactions_up_to_timestamp(self):
        self.assertEqual(self.am.get_holdings_at(self.acc_id, self.t1), {})
        self.assertEqual(self.am.get_holdings_at(self.acc_id, self.t2), {"AAPL": 2.0})
        self.assertEqual(self.am.get_holdings_at(self.acc_id, self.t4), {"AAPL": 1.0})

    def test_get_portfolio_value_at_current_and_execution_modes(self):
        self.prices["AAPL"] = 130.0
        current_value = self.am.get_portfolio_value_at(self.acc_id, self.t2, price_lookup="current")
        execution_value = self.am.get_portfolio_value_at(self.acc_id, self.t2, price_lookup="execution")
        self.assertEqual(current_value, 1060.0)
        self.assertEqual(execution_value, 1000.0)

    def test_get_portfolio_value_at_invalid_price_lookup_raises(self):
        with self.assertRaises(AccountManagementError):
            self.am.get_portfolio_value_at(self.acc_id, self.t2, price_lookup="bad")

    def test_get_profit_loss_at_for_multiple_baselines(self):
        self.prices["AAPL"] = 130.0
        self.assertEqual(
            self.am.get_profit_loss_at(self.acc_id, self.t2, baseline="initial_deposit", price_lookup="current"),
            60.0,
        )
        self.assertEqual(
            self.am.get_profit_loss_at(self.acc_id, self.t3, baseline="net_contributions", price_lookup="execution"),
            -100.0,
        )
        self.assertEqual(
            self.am.get_profit_loss_at(self.acc_id, self.t3, baseline="total_deposits", price_lookup="execution"),
            -100.0,
        )

    def test_get_profit_loss_at_invalid_baseline_raises(self):
        with self.assertRaises(AccountManagementError):
            self.am.get_profit_loss_at(self.acc_id, self.t2, baseline="bad")

    def test_replay_until_uses_tx_id_to_break_timestamp_ties(self):
        am = AccountManagement(price_provider=lambda symbol: 100.0)
        ts = datetime(2024, 1, 2, 10, 0, tzinfo=timezone.utc)
        acc_id = am.create_account("acct-2", timestamp=ts)
        am.deposit(acc_id, 500, timestamp=ts)
        am.buy_shares(acc_id, "AAPL", 2, timestamp=ts)
        account = am._get_account(acc_id)

        cash, holdings, aggregates, last_trade_price, initial_deposit, has_initial = am._replay_until(account, ts)
        self.assertEqual(cash, 300.0)
        self.assertEqual(holdings, {"AAPL": 2.0})
        self.assertEqual(aggregates["total_deposits"], 500.0)
        self.assertEqual(last_trade_price, {"AAPL": 100.0})
        self.assertEqual(initial_deposit, 500.0)
        self.assertTrue(has_initial)


class TestTransactionHistory(unittest.TestCase):
    def setUp(self):
        self.prices = {"AAPL": 100.0, "MSFT": 50.0}
        self.am = AccountManagement(price_provider=lambda symbol: self.prices[symbol])

        self.t0 = datetime(2024, 1, 1, 9, 0, tzinfo=timezone.utc)
        self.t1 = datetime(2024, 1, 1, 10, 0, tzinfo=timezone.utc)
        self.t2 = datetime(2024, 1, 1, 11, 0, tzinfo=timezone.utc)
        self.t3 = datetime(2024, 1, 1, 12, 0, tzinfo=timezone.utc)
        self.t4 = datetime(2024, 1, 1, 13, 0, tzinfo=timezone.utc)

        self.acc_id = self.am.create_account("acct-1", timestamp=self.t0)
        self.am.deposit(self.acc_id, 1000, timestamp=self.t1)
        self.am.buy_shares(self.acc_id, "AAPL", 2, timestamp=self.t2)
        self.am.buy_shares(self.acc_id, "MSFT", 1, timestamp=self.t3)
        self.am.sell_shares(self.acc_id, "AAPL", 1, timestamp=self.t4)

    def test_list_transactions_returns_sorted_all_transactions(self):
        txs = self.am.list_transactions(self.acc_id)
        self.assertEqual([tx.type for tx in txs], ["ACCOUNT_CREATE", "DEPOSIT", "BUY", "BUY", "SELL"])

    def test_list_transactions_filters_by_date_range_inclusive(self):
        txs = self.am.list_transactions(self.acc_id, start=self.t2, end=self.t3)
        self.assertEqual([tx.timestamp for tx in txs], [self.t2, self.t3])

    def test_list_transactions_filters_by_type(self):
        txs = self.am.list_transactions(self.acc_id, tx_type="buy")
        self.assertEqual(len(txs), 2)
        self.assertTrue(all(tx.type == "BUY" for tx in txs))

    def test_list_transactions_filters_by_symbol(self):
        txs = self.am.list_transactions(self.acc_id, symbol=" aapl ")
        self.assertEqual(len(txs), 2)
        self.assertEqual([tx.symbol for tx in txs], ["AAPL", "AAPL"])

    def test_list_transactions_combined_filters(self):
        txs = self.am.list_transactions(self.acc_id, tx_type="buy", symbol="MSFT")
        self.assertEqual(len(txs), 1)
        self.assertEqual(txs[0].symbol, "MSFT")
        self.assertEqual(txs[0].type, "BUY")

    def test_list_transactions_rejects_invalid_time_range(self):
        with self.assertRaises(InvalidTimestampError):
            self.am.list_transactions(self.acc_id, start=self.t4, end=self.t1)

    def test_list_transactions_rejects_invalid_symbol_filter(self):
        with self.assertRaises(InvalidSymbolError):
            self.am.list_transactions(self.acc_id, symbol="")

    def test_list_transactions_rejects_naive_timestamps(self):
        naive = datetime(2024, 1, 1, 10, 0)
        with self.assertRaises(InvalidTimestampError):
            self.am.list_transactions(self.acc_id, start=naive)
        with self.assertRaises(InvalidTimestampError):
            self.am.list_transactions(self.acc_id, end=naive)


if __name__ == "__main__":
    unittest.main()