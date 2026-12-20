import logging
from datetime import datetime
from typing import Any, Dict, List, Optional

from flask import current_app

from app.extensions import db
from app.models import BankAccount, PlaidItem, Transaction, User

logger = logging.getLogger(__name__)


class PlaidService:
    def __init__(self):
        self._client = None

    @staticmethod
    def _coerce_str(value: Any) -> Optional[str]:
        if value is None:
            return None
        if hasattr(value, "value"):
            return str(value.value)
        return str(value)

    def _get_client(self):
        if self._client is not None:
            return self._client
        client_id = current_app.config.get("PLAID_CLIENT_ID")
        secret = current_app.config.get("PLAID_SECRET")
        env_name = (current_app.config.get("PLAID_ENV") or "sandbox").lower()
        if not client_id or not secret:
            raise RuntimeError("Plaid credentials are not configured")

        import plaid
        from plaid.api import plaid_api

        host_map = {
            "sandbox": plaid.Environment.Sandbox,
            "development": plaid.Environment.Sandbox,
            "production": plaid.Environment.Production,
        }
        configuration = plaid.Configuration(
            host=host_map.get(env_name, plaid.Environment.Sandbox),
            api_key={"clientId": client_id, "secret": secret},
        )
        api_client = plaid.ApiClient(configuration)
        self._client = plaid_api.PlaidApi(api_client)
        return self._client

    def create_link_token(self, user: User) -> str:
        from plaid.model.link_token_create_request import LinkTokenCreateRequest
        from plaid.model.link_token_create_request_user import LinkTokenCreateRequestUser
        from plaid.model.products import Products
        from plaid.model.country_code import CountryCode

        client = self._get_client()
        request = LinkTokenCreateRequest(
            user=LinkTokenCreateRequestUser(client_user_id=str(user.id)),
            client_name="IntelliBank",
            products=[Products("transactions"), Products("auth")],
            country_codes=[CountryCode("US")],
            language="en",
        )
        response = client.link_token_create(request)
        return response["link_token"]

    def exchange_public_token(self, user: User, public_token: str) -> PlaidItem:
        from plaid.model.item_public_token_exchange_request import ItemPublicTokenExchangeRequest

        client = self._get_client()
        exchange = client.item_public_token_exchange(
            ItemPublicTokenExchangeRequest(public_token=public_token)
        )
        access_token = exchange["access_token"]
        item_id = exchange["item_id"]

        item = PlaidItem(
            user_id=user.id,
            item_id=item_id,
            access_token=access_token,
            status="active",
        )
        db.session.add(item)
        db.session.commit()
        self.sync_accounts(user, item)
        return item

    def sync_accounts(self, user: User, item: PlaidItem) -> List[BankAccount]:
        from plaid.model.accounts_balance_get_request import AccountsBalanceGetRequest

        client = self._get_client()
        response = client.accounts_balance_get(AccountsBalanceGetRequest(access_token=item.access_token))
        accounts = []
        for acct in response.get("accounts", []):
            account_id = acct["account_id"]
            row = BankAccount.query.filter_by(account_id=account_id).first()
            balances = acct.get("balances", {})
            if not row:
                row = BankAccount(
                    user_id=user.id,
                    plaid_item_id=item.id,
                    account_id=account_id,
                )
                db.session.add(row)
            row.name = acct.get("name")
            row.account_type = self._coerce_str(acct.get("subtype") or acct.get("type"))
            row.current_balance = float(balances.get("current") or 0.0)
            row.available_balance = float(balances.get("available") or balances.get("current") or 0.0)
            row.currency = balances.get("iso_currency_code") or "USD"
            row.last_synced_at = datetime.utcnow()
            accounts.append(row)
        db.session.commit()
        return accounts

    def sync_transactions(self, user: User, item: PlaidItem, days: int = 30) -> int:
        from plaid.model.transactions_sync_request import TransactionsSyncRequest

        client = self._get_client()
        cursor = None
        inserted = 0
        while True:
            request_kwargs = {"access_token": item.access_token}
            if cursor:
                request_kwargs["cursor"] = cursor
            response = client.transactions_sync(TransactionsSyncRequest(**request_kwargs))
            for tx in response.get("added", []):
                plaid_tx_id = tx.get("transaction_id")
                if not plaid_tx_id:
                    continue
                if Transaction.query.filter_by(plaid_transaction_id=plaid_tx_id).first():
                    continue
                amount = float(tx.get("amount") or 0.0)
                signed_amount = PlaidService.plaid_amount_to_signed(amount)
                category_raw = (tx.get("personal_finance_category") or {}).get("primary")
                if hasattr(category_raw, "value"):
                    category_raw = category_raw.value
                db.session.add(
                    Transaction(
                        user_id=user.id,
                        amount=signed_amount,
                        description=tx.get("name") or "Plaid transaction",
                        category=category_raw,
                        merchant=tx.get("merchant_name"),
                        transaction_date=datetime.fromisoformat(str(tx.get("date"))),
                        source="plaid",
                        plaid_transaction_id=plaid_tx_id,
                    )
                )
                inserted += 1
            cursor = response.get("next_cursor")
            if not response.get("has_more"):
                break
        from app.services.transaction_service import TransactionService

        TransactionService.sync_stored_balance(user)
        db.session.commit()
        return inserted

    @staticmethod
    def plaid_amount_to_signed(amount: float) -> float:
        """Plaid positive amounts are outflows. Negative amounts are inflows."""
        return -float(amount)

    def list_accounts(self, user: User) -> List[BankAccount]:
        return BankAccount.query.filter_by(user_id=user.id).all()

    def list_items(self, user: User) -> List[PlaidItem]:
        return PlaidItem.query.filter_by(user_id=user.id).all()
