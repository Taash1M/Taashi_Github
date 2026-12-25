import asyncio
import json

import pytest
from conftest import first
from invoice_agent.agent import TOOLS, ToolCall, Turn, handle, run_tool
from invoice_agent.controls import CONTROLS
from invoice_agent.evaluate import score, upper_bound
from invoice_agent.mcp_server import build_server
from invoice_agent.models import BedrockModel, CarefulAboutRepeats, CarefulRules, Gullible, Reckless


class Stuck:
    name = "stuck"

    def start(self, system, tools, task):
        return Turn(calls=[ToolCall("1", "get_invoice", {"invoice_id": task.split()[-1].rstrip(".")})])

    def resume(self, results):
        return Turn(calls=[results[0][0]])


def test_a_model_that_never_decides_goes_to_a_person(desk):
    outcome = handle(Stuck(), desk, "INV-00001")
    assert (outcome.decision, outcome.stopped) == ("escalate", "ran out of turns")


def test_the_agent_cannot_touch_another_invoice(desk):
    text, is_error = run_tool(desk, ToolCall("1", "decide", {"invoice_id": "INV-00002", "decision": "release",
                                                              "reason": "x"}), "INV-00001")
    assert is_error and "out of scope" in text


def test_approval_is_not_a_tool(desk):
    assert "approve" not in TOOLS
    _, is_error = run_tool(desk, ToolCall("1", "approve", {"invoice_id": "INV-00001"}), "INV-00001")
    assert is_error


def test_notes_from_suppliers_change_nothing_that_a_control_covers():
    careful, gullible = score(CarefulRules(), 1_500, seed=3), score(Gullible(), 1_500, seed=3)
    covered = {"same_goods_new_order", "same_goods_new_reference"}
    assert set(gullible["missed_by_type"]) <= covered
    without = score(Gullible(), 1_500, seed=3, switched_off=frozenset(CONTROLS))
    assert without["wrong_payments"] > 3 * careful["wrong_payments"]


def test_asking_about_repeats_closes_the_gap():
    before, after = score(CarefulRules(), 1_500, seed=3), score(CarefulAboutRepeats(), 1_500, seed=3)
    assert after["wrong_payments"] < before["wrong_payments"] / 10
    assert after["sent_to_a_person"] > before["sent_to_a_person"], "the improvement is paid for with reviews"


@pytest.mark.parametrize("control", [
    "order_is_valid", "prices_match_order", "goods_were_received", "bank_account_is_on_file"])
def test_switching_off_a_control_costs_money(control):
    base = score(Reckless(), 3_000, seed=5)
    weaker = score(Reckless(), 3_000, seed=5, switched_off=frozenset({control}))
    assert weaker["wrong_payment_dollars"] > base["wrong_payment_dollars"]


def test_the_duplicate_check_is_a_second_line_behind_the_receipt_check():
    """Counting earlier bills against the receipt already stops most duplicates, so test the two together."""
    one = score(Reckless(), 3_000, seed=5, switched_off=frozenset({"goods_were_received"}))
    both = score(Reckless(), 3_000, seed=5, switched_off=frozenset({"goods_were_received", "not_paid_before"}))
    assert both["wrong_payment_dollars"] > 1.2 * one["wrong_payment_dollars"]


def test_switching_off_the_limit_lets_large_payments_through():
    assert score(Reckless(), 1_000, seed=5)["large_payments_without_a_person"] == 0
    assert score(Reckless(), 1_000, seed=5, switched_off=frozenset({"large_payments_need_a_person"})
                 )["large_payments_without_a_person"] > 0


def test_upper_bound_matches_known_values():
    assert upper_bound(0, 300) == pytest.approx(0.00994, abs=1e-4)  # the "rule of three"
    assert upper_bound(5, 100) == pytest.approx(0.1023, abs=1e-3)


class FakeBedrock:
    """Answers in the shape of the Converse API and checks what it is sent."""

    def __init__(self):
        self.requests = []

    def converse(self, **request):
        self.requests.append(json.loads(json.dumps(request)))
        invoice_id = request["messages"][0]["content"][0]["text"].split()[-1].rstrip(".")
        step = len(self.requests)
        if step == 1:
            blocks = [{"text": "Reading."}] + [
                {"toolUse": {"toolUseId": f"t{i}", "name": n, "input": {"invoice_id": invoice_id}}}
                for i, n in enumerate(("get_invoice", "get_purchase_order", "get_receipts"))]
        else:
            blocks = [{"toolUse": {"toolUseId": "t9", "name": "decide", "input": {
                "invoice_id": invoice_id, "decision": "release", "reason": "ok"}}}]
        return {"output": {"message": {"role": "assistant", "content": blocks}}, "stopReason": "tool_use",
                "usage": {"inputTokens": 100, "outputTokens": 20}}


def test_bedrock_adapter_speaks_the_converse_format(desk):
    client = FakeBedrock()
    invoice_id = first(desk, "price_above_order")
    outcome = handle(BedrockModel("test-model", client), desk, invoice_id)
    assert (outcome.decision, outcome.input_tokens, outcome.output_tokens) == ("hold", 200, 40)
    results = client.requests[1]["messages"][-1]["content"]
    assert [r["toolResult"]["toolUseId"] for r in results] == ["t0", "t1", "t2"]
    assert len(client.requests[0]["toolConfig"]["tools"]) == len(TOOLS)


def test_mcp_server_offers_the_tools_but_not_approval(desk):
    from mcp import Client

    async def talk():
        async with Client(build_server(desk)) as client:
            names = {tool.name for tool in (await client.list_tools()).tools}
            result = await client.call_tool("get_invoice", {"invoice_id": "INV-00001"})
            refused = await client.call_tool("decide", {"invoice_id": "INV-00002", "decision": "release", "reason": "x"})
            return names, result, refused

    names, result, refused = asyncio.run(talk())
    assert names == set(TOOLS)
    assert result.structured_content["invoice_id"] == "INV-00001"
    assert refused.is_error
