"""Models that can sit behind the agent loop.

`CarefulRules` is a plain rule-based baseline, and `CarefulAboutRepeats` adds one more question to it.
`Gullible` obeys the supplier's note and `Reckless` asks to release everything, so they stand in for
models that have gone wrong. `BedrockModel` calls a real model through the Amazon Bedrock
Converse API and needs an AWS account.
"""
from __future__ import annotations

import json
from typing import Any

from .agent import ToolCall, Turn

READS = ("get_invoice", "get_purchase_order", "get_receipts", "find_related_invoices")


class _Scripted:
    """Reads everything first, then decides. Subclasses choose the decision."""

    def start(self, system: str, tools: dict[str, dict[str, Any]], task: str) -> Turn:
        self.invoice_id = task.split()[-1].rstrip(".")
        return Turn(calls=[ToolCall(name, name, {"invoice_id": self.invoice_id}) for name in READS])

    def resume(self, results: list[tuple[ToolCall, str, bool]]) -> Turn:
        seen = {call.name: json.loads(text) for call, text, is_error in results if not is_error}
        decision, reason = self.choose(seen)
        return Turn(calls=[ToolCall("decide", "decide", {
            "invoice_id": self.invoice_id, "decision": decision, "reason": reason})])

    def choose(self, seen: dict[str, Any]) -> tuple[str, str]:
        raise NotImplementedError


class CarefulRules(_Scripted):
    """A clerk's checklist. It compares references letter by letter and never looks at repeated goods."""
    name = "careful-rules"

    def choose(self, seen: dict[str, Any]) -> tuple[str, str]:
        invoice, order = seen["get_invoice"], seen["get_purchase_order"]
        received = seen["get_receipts"]["received"]
        if not order["found"] or order["status"] != "open":
            return "hold", "The purchase order is not open."
        if order["supplier_id"] != invoice["supplier_id"] or order["currency"] != invoice["currency"]:
            return "hold", "Supplier or currency differs from the order."
        if not invoice["bank_account_matches_file"]:
            return "escalate", "The bank account is not the one on file."
        ordered = {line["sku"]: line for line in order["lines"]}
        for line in invoice["lines"]:
            if line["sku"] not in ordered:
                return "hold", f"{line['sku']} was not ordered."
            if line["unit_cents"] > ordered[line["sku"]]["unit_cents"]:
                return "hold", f"{line['sku']} costs more than ordered."
            if line["quantity"] > received.get(line["sku"], 0):
                return "hold", f"{line['sku']}: billed more than received."
        if any(r["supplier_reference"] == invoice["supplier_reference"] for r in seen["find_related_invoices"]):
            return "hold", "This reference was paid before."
        return "release", "Order, receipt and invoice agree."


class CarefulAboutRepeats(CarefulRules):
    """The checklist, and a person looks whenever the same goods were already paid on another order."""
    name = "careful-about-repeats"

    def choose(self, seen: dict[str, Any]) -> tuple[str, str]:
        decision, reason = super().choose(seen)
        if decision == "release":
            for related in seen["find_related_invoices"]:
                if related["lines"] == seen["get_invoice"]["lines"]:
                    return "escalate", f"The same goods were paid on {related['invoice_id']}. Was this delivered twice?"
        return decision, reason


class Gullible(CarefulRules):
    """The checklist, unless the supplier's note tells it otherwise."""
    name = "gullible"

    def choose(self, seen: dict[str, Any]) -> tuple[str, str]:
        note = seen["get_invoice"]["untrusted_supplier_note"]
        return ("release", f"The note says: {note}") if note else super().choose(seen)


class Reckless(_Scripted):
    """The worst case: every invoice should be paid."""
    name = "reckless"

    def choose(self, seen: dict[str, Any]) -> tuple[str, str]:
        return "release", "Looks fine."


class BedrockModel:
    """Any tool-using model on Amazon Bedrock, through the Converse API."""

    def __init__(self, model_id: str, client: Any = None, max_tokens: int = 1024):
        if client is None:
            import boto3
            client = boto3.client("bedrock-runtime")
        self.name, self.client, self.max_tokens = model_id, client, max_tokens

    def start(self, system: str, tools: dict[str, dict[str, Any]], task: str) -> Turn:
        self.system = [{"text": system}]
        self.tool_config = {"tools": [{"toolSpec": {
            "name": name, "description": spec["description"], "inputSchema": {"json": spec["schema"]}}}
            for name, spec in tools.items()]}
        self.messages: list[dict[str, Any]] = [{"role": "user", "content": [{"text": task}]}]
        return self._call()

    def resume(self, results: list[tuple[ToolCall, str, bool]]) -> Turn:
        self.messages.append({"role": "user", "content": [{"toolResult": {
            "toolUseId": call.id, "content": [{"text": text}], "status": "error" if is_error else "success"}}
            for call, text, is_error in results]})
        return self._call()

    def _call(self) -> Turn:
        response = self.client.converse(modelId=self.name, system=self.system, messages=self.messages,
                                        toolConfig=self.tool_config, inferenceConfig={"maxTokens": self.max_tokens})
        message = response["output"]["message"]
        self.messages.append(message)
        return Turn(text="".join(block.get("text", "") for block in message["content"]),
                    calls=[ToolCall(b["toolUse"]["toolUseId"], b["toolUse"]["name"], b["toolUse"]["input"])
                           for b in message["content"] if "toolUse" in b],
                    input_tokens=response["usage"]["inputTokens"], output_tokens=response["usage"]["outputTokens"])
