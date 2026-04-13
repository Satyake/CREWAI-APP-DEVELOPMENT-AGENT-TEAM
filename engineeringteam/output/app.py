import json
from datetime import datetime, timezone

import gradio as gr

from account_management import AccountManagement, get_share_price


manager = AccountManagement()
CURRENT_ACCOUNT_ID = None


def fmt_money(value):
    return f"${float(value):,.2f}"


def parse_datetime(value):
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
        if dt.tzinfo is None or dt.tzinfo.utcoffset(dt) is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        raise ValueError("Invalid datetime. Use ISO format like 2025-01-01 12:30:00 or 2025-01-01T12:30:00+00:00")


def transactions_to_text(transactions):
    if not transactions:
        return "No transactions."
    lines = []
    for tx in transactions:
        ts = tx.timestamp.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        parts = [
            f"#{tx.tx_id}",
            ts,
            tx.type,
            f"amount={fmt_money(tx.amount)}",
        ]
        if tx.symbol:
            parts.append(f"symbol={tx.symbol}")
        if tx.quantity is not None:
            parts.append(f"qty={tx.quantity}")
        if tx.price is not None:
            parts.append(f"price={fmt_money(tx.price)}")
        if tx.note:
            parts.append(f"note={tx.note}")
        lines.append(" | ".join(parts))
    return "\n".join(lines)


def holdings_to_text(holdings):
    if not holdings:
        return "No holdings."
    lines = []
    for symbol, qty in sorted(holdings.items()):
        try:
            price = get_share_price(symbol)
            value = qty * price
            lines.append(f"{symbol}: {qty} shares @ {fmt_money(price)} = {fmt_money(value)}")
        except Exception:
            lines.append(f"{symbol}: {qty} shares")
    return "\n".join(lines)


def build_status():
    global CURRENT_ACCOUNT_ID
    if not CURRENT_ACCOUNT_ID:
        return (
            "No account created yet.",
            "No holdings.",
            "No transactions.",
        )

    try:
        cash = manager.get_cash_balance(CURRENT_ACCOUNT_ID)
        holdings = manager.get_holdings(CURRENT_ACCOUNT_ID)
        portfolio_value = manager.get_portfolio_value(CURRENT_ACCOUNT_ID)
        pl_initial = manager.get_profit_loss(CURRENT_ACCOUNT_ID, baseline="initial_deposit")
        pl_net = manager.get_profit_loss(CURRENT_ACCOUNT_ID, baseline="net_contributions")
        transactions = manager.list_transactions(CURRENT_ACCOUNT_ID)

        summary = "\n".join(
            [
                f"Account ID: {CURRENT_ACCOUNT_ID}",
                f"Cash Balance: {fmt_money(cash)}",
                f"Portfolio Value: {fmt_money(portfolio_value)}",
                f"P/L vs Initial Deposit: {fmt_money(pl_initial)}",
                f"P/L vs Net Contributions: {fmt_money(pl_net)}",
            ]
        )
        return summary, holdings_to_text(holdings), transactions_to_text(transactions)
    except Exception as e:
        return f"Error: {e}", "No holdings.", "No transactions."


def refresh_view():
    summary, holdings, txs = build_status()
    return summary, holdings, txs


def create_account(account_id):
    global CURRENT_ACCOUNT_ID
    try:
        requested_id = str(account_id).strip() if account_id else None
        CURRENT_ACCOUNT_ID = manager.create_account(requested_id or None)
        summary, holdings, txs = build_status()
        return f"Account created: {CURRENT_ACCOUNT_ID}", summary, holdings, txs
    except Exception as e:
        summary, holdings, txs = build_status()
        return f"Error: {e}", summary, holdings, txs


def deposit(amount, note):
    global CURRENT_ACCOUNT_ID
    try:
        if not CURRENT_ACCOUNT_ID:
            raise ValueError("Create an account first.")
        manager.deposit(CURRENT_ACCOUNT_ID, amount, note=(note or None))
        summary, holdings, txs = build_status()
        return "Deposit successful.", summary, holdings, txs
    except Exception as e:
        summary, holdings, txs = build_status()
        return f"Error: {e}", summary, holdings, txs


def withdraw(amount, note):
    global CURRENT_ACCOUNT_ID
    try:
        if not CURRENT_ACCOUNT_ID:
            raise ValueError("Create an account first.")
        manager.withdraw(CURRENT_ACCOUNT_ID, amount, note=(note or None))
        summary, holdings, txs = build_status()
        return "Withdrawal successful.", summary, holdings, txs
    except Exception as e:
        summary, holdings, txs = build_status()
        return f"Error: {e}", summary, holdings, txs


def buy(symbol, quantity, note):
    global CURRENT_ACCOUNT_ID
    try:
        if not CURRENT_ACCOUNT_ID:
            raise ValueError("Create an account first.")
        symbol = str(symbol).strip().upper()
        price = get_share_price(symbol)
        manager.buy_shares(CURRENT_ACCOUNT_ID, symbol, quantity, note=(note or None))
        summary, holdings, txs = build_status()
        return f"Bought {quantity} shares of {symbol} at {fmt_money(price)}.", summary, holdings, txs
    except Exception as e:
        summary, holdings, txs = build_status()
        return f"Error: {e}", summary, holdings, txs


def sell(symbol, quantity, note):
    global CURRENT_ACCOUNT_ID
    try:
        if not CURRENT_ACCOUNT_ID:
            raise ValueError("Create an account first.")
        symbol = str(symbol).strip().upper()
        price = get_share_price(symbol)
        manager.sell_shares(CURRENT_ACCOUNT_ID, symbol, quantity, note=(note or None))
        summary, holdings, txs = build_status()
        return f"Sold {quantity} shares of {symbol} at {fmt_money(price)}.", summary, holdings, txs
    except Exception as e:
        summary, holdings, txs = build_status()
        return f"Error: {e}", summary, holdings, txs


def lookup_price(symbol):
    try:
        sym = str(symbol).strip().upper()
        price = get_share_price(sym)
        return f"{sym}: {fmt_money(price)}"
    except Exception as e:
        return f"Error: {e}"


def point_in_time_report(at_text, baseline, price_lookup):
    global CURRENT_ACCOUNT_ID
    try:
        if not CURRENT_ACCOUNT_ID:
            raise ValueError("Create an account first.")
        at = parse_datetime(at_text)
        if at is None:
            raise ValueError("Enter a datetime.")
        cash = manager.get_cash_balance_at(CURRENT_ACCOUNT_ID, at)
        holdings = manager.get_holdings_at(CURRENT_ACCOUNT_ID, at)
        value = manager.get_portfolio_value_at(CURRENT_ACCOUNT_ID, at, price_lookup=price_lookup)
        pl = manager.get_profit_loss_at(CURRENT_ACCOUNT_ID, at, baseline=baseline, price_lookup=price_lookup)

        report = {
            "account_id": CURRENT_ACCOUNT_ID,
            "at_utc": at.astimezone(timezone.utc).isoformat(),
            "cash_balance": round(cash, 2),
            "holdings": holdings,
            "portfolio_value": round(value, 2),
            "profit_loss": round(pl, 2),
            "baseline": baseline,
            "price_lookup": price_lookup,
        }
        return json.dumps(report, indent=2)
    except Exception as e:
        return f"Error: {e}"


with gr.Blocks(title="Trading Simulation Account Demo") as demo:
    gr.Markdown("# Trading Simulation Account Demo")
    gr.Markdown("Simple single-user prototype for account creation, cash movements, share trades, portfolio reporting, and transaction history.")

    status_message = gr.Textbox(label="Message", interactive=False)

    with gr.Row():
        summary_box = gr.Textbox(label="Account Summary", lines=8, interactive=False)
        holdings_box = gr.Textbox(label="Current Holdings", lines=8, interactive=False)
        transactions_box = gr.Textbox(label="Transactions", lines=16, interactive=False)

    refresh_btn = gr.Button("Refresh")
    refresh_btn.click(fn=refresh_view, inputs=None, outputs=[summary_box, holdings_box, transactions_box])

    with gr.Tab("Account"):
        with gr.Row():
            account_id_input = gr.Textbox(label="Account ID (optional)", placeholder="Leave blank to auto-generate")
            create_btn = gr.Button("Create Account")
        create_btn.click(
            fn=create_account,
            inputs=[account_id_input],
            outputs=[status_message, summary_box, holdings_box, transactions_box],
        )

        with gr.Row():
            deposit_amount = gr.Number(label="Deposit Amount", value=10000)
            deposit_note = gr.Textbox(label="Deposit Note", value="Initial funding")
            deposit_btn = gr.Button("Deposit")
        deposit_btn.click(
            fn=deposit,
            inputs=[deposit_amount, deposit_note],
            outputs=[status_message, summary_box, holdings_box, transactions_box],
        )

        with gr.Row():
            withdraw_amount = gr.Number(label="Withdraw Amount", value=1000)
            withdraw_note = gr.Textbox(label="Withdraw Note", value="")
            withdraw_btn = gr.Button("Withdraw")
        withdraw_btn.click(
            fn=withdraw,
            inputs=[withdraw_amount, withdraw_note],
            outputs=[status_message, summary_box, holdings_box, transactions_box],
        )

    with gr.Tab("Trade"):
        with gr.Row():
            price_symbol = gr.Dropdown(
                choices=["AAPL", "MSFT", "GOOG", "AMZN", "TSLA", "NVDA", "META", "SPY"],
                value="AAPL",
                label="Symbol",
            )
            price_btn = gr.Button("Get Current Price")
            price_output = gr.Textbox(label="Current Price", interactive=False)
        price_btn.click(fn=lookup_price, inputs=[price_symbol], outputs=[price_output])

        with gr.Row():
            buy_symbol = gr.Dropdown(
                choices=["AAPL", "MSFT", "GOOG", "AMZN", "TSLA", "NVDA", "META", "SPY"],
                value="AAPL",
                label="Buy Symbol",
            )
            buy_qty = gr.Number(label="Buy Quantity", value=1)
            buy_note = gr.Textbox(label="Buy Note", value="")
            buy_btn = gr.Button("Buy Shares")
        buy_btn.click(
            fn=buy,
            inputs=[buy_symbol, buy_qty, buy_note],
            outputs=[status_message, summary_box, holdings_box, transactions_box],
        )

        with gr.Row():
            sell_symbol = gr.Dropdown(
                choices=["AAPL", "MSFT", "GOOG", "AMZN", "TSLA", "NVDA", "META", "SPY"],
                value="AAPL",
                label="Sell Symbol",
            )
            sell_qty = gr.Number(label="Sell Quantity", value=1)
            sell_note = gr.Textbox(label="Sell Note", value="")
            sell_btn = gr.Button("Sell Shares")
        sell_btn.click(
            fn=sell,
            inputs=[sell_symbol, sell_qty, sell_note],
            outputs=[status_message, summary_box, holdings_box, transactions_box],
        )

    with gr.Tab("Point-in-Time Report"):
        report_time = gr.Textbox(
            label="Datetime (ISO format)",
            placeholder="Example: 2025-01-01 12:30:00 or 2025-01-01T12:30:00+00:00",
        )
        with gr.Row():
            baseline_input = gr.Dropdown(
                choices=["initial_deposit", "net_contributions", "total_deposits"],
                value="initial_deposit",
                label="Baseline",
            )
            price_lookup_input = gr.Dropdown(
                choices=["current", "execution"],
                value="current",
                label="Price Lookup",
            )
        report_btn = gr.Button("Generate Report")
        report_output = gr.Textbox(label="Point-in-Time Report", lines=12, interactive=False)

        report_btn.click(
            fn=point_in_time_report,
            inputs=[report_time, baseline_input, price_lookup_input],
            outputs=[report_output],
        )

    demo.load(fn=refresh_view, inputs=None, outputs=[summary_box, holdings_box, transactions_box])


if __name__ == "__main__":
    demo.launch()