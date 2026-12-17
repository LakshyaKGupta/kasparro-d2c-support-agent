"""Read-only access to the assignment's mock order database."""

import json
from pathlib import Path

from models import Order


class OrderStoreError(RuntimeError):
    """Raised when mock order data cannot be loaded safely."""


class OrderStore:
    def __init__(self, orders: list[Order], as_of_date: str):
        if len({order.order_id for order in orders}) != len(orders):
            raise OrderStoreError("Mock order data contains duplicate order IDs.")
        self._orders = {order.order_id: order for order in orders}
        self.as_of_date = as_of_date

    @classmethod
    def from_file(cls, path: str | Path) -> "OrderStore":
        try:
            payload = json.loads(Path(path).read_text(encoding="utf-8"))
            if payload.get("mock_data") is not True:
                raise OrderStoreError("Order data must be explicitly marked mock_data=true.")
            return cls(
                [Order.model_validate(row) for row in payload["orders"]],
                payload["as_of_date"],
            )
        except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError, AttributeError) as exc:
            raise OrderStoreError("Mock order data could not be loaded or validated.") from exc

    def get_order(self, order_id: str | None) -> Order | None:
        if not order_id:
            return None
        return self._orders.get(order_id.strip().upper())

    def all_orders(self) -> list[Order]:
        return list(self._orders.values())
