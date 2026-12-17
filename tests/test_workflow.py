from datetime import date

import pytest

from agent import OfflineProvider
from models import Classification, Intent
from order_store import OrderStoreError
from policy_store import PolicyStore
from workflow import process_message


class BrokenOrderTool:
    as_of_date = "2026-12-17"

    def get_order(self, order_id):
        raise RuntimeError("simulated tool failure")


class DraftSpy(OfflineProvider):
    drafted = False

    def classify(self, message, provided_order_id):
        return Classification(intent=Intent.ORDER_TRACKING, order_id="ORD001", confidence=0.99)

    def draft(self, *args, **kwargs):
        self.drafted = True
        return super().draft(*args, **kwargs)


def test_order_lookup_tool_error_stops_before_draft_creation():
    provider = DraftSpy()

    with pytest.raises(OrderStoreError):
        process_message(
            "Where is my order ORD001?",
            order_store=BrokenOrderTool(),
            policy_store=PolicyStore.from_file("policy.json"),
            provider=provider,
            as_of=date(2026, 12, 17),
        )

    assert provider.drafted is False
