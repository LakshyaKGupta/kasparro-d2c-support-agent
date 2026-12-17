"""Small, transparent keyword retrieval over fictional policy records."""

import json
import re
from pathlib import Path
from typing import Any

from models import Intent


class PolicyStoreError(RuntimeError):
    """Raised when fictional policy data cannot be loaded safely."""


class PolicyStore:
    def __init__(self, payload: dict[str, Any]):
        if payload.get("fictional") is not True:
            raise PolicyStoreError("This MVP accepts only explicitly fictional policy data.")
        self.payload = payload
        self.policies = payload.get("policies", [])

    @classmethod
    def from_file(cls, path: str | Path) -> "PolicyStore":
        try:
            return cls(json.loads(Path(path).read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError, TypeError, AttributeError) as exc:
            raise PolicyStoreError("Fictional policy data could not be loaded.") from exc

    def retrieve(self, intent: Intent, query: str = "") -> list[dict[str, str]]:
        query_terms = set(re.findall(r"[a-z0-9]+", query.lower()))
        candidates = []
        for policy in self.policies:
            intent_match = intent.value in policy.get("intents", [])
            keyword_terms = set(
                term
                for keyword in policy.get("keywords", [])
                for term in re.findall(r"[a-z0-9]+", keyword.lower())
            )
            query_match = bool(query_terms & keyword_terms)
            specialised_exclusion = (
                policy.get("group") == "non_returnable"
                and not any(term in query.lower() for term in ("personalised", "personalized", "custom"))
            )
            policy_question_without_match = intent is Intent.POLICY_INQUIRY and query and not query_match
            include_for_intent = not query or query_match or intent is not Intent.POLICY_INQUIRY
            if intent_match and not specialised_exclusion and not policy_question_without_match and include_for_intent:
                candidates.append(policy)
        return [self._evidence(row) for row in candidates]

    def all_evidence(self) -> list[dict[str, str]]:
        return [self._evidence(row) for row in self.policies]

    def with_overrides(self, overrides: list[dict[str, Any]]) -> "PolicyStore":
        payload = {**self.payload, "policies": [*self.policies, *overrides]}
        return PolicyStore(payload)

    def _evidence(self, row: dict[str, Any]) -> dict[str, str]:
        return {
            "policy_id": str(row["policy_id"]),
            "group": str(row.get("group", row["policy_id"])),
            "name": str(row["name"]),
            "text": str(row["text"]),
            "source_id": str(self.payload["source_id"]),
            "source_url": str(self.payload.get("source_url", "")),
            "retrieved_at": str(self.payload["retrieved_at"]),
        }
