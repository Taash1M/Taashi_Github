"""Offer the same tools over the Model Context Protocol, so any MCP client can work the desk.

`approve` is left out on purpose. An agent can ask for a payment, but only a person can approve one.
"""
from __future__ import annotations

from typing import Any, Literal

from mcp.server.mcpserver import MCPServer

from .data import build_books
from .desk import Desk


def build_server(desk: Desk) -> MCPServer:
    server = MCPServer("invoice-desk")

    @server.tool(description=Desk.get_invoice.__doc__)
    def get_invoice(invoice_id: str) -> dict[str, Any]:
        return desk.get_invoice(invoice_id)

    @server.tool(description=Desk.get_purchase_order.__doc__)
    def get_purchase_order(invoice_id: str) -> dict[str, Any]:
        return desk.get_purchase_order(invoice_id)

    @server.tool(description=Desk.get_receipts.__doc__)
    def get_receipts(invoice_id: str) -> dict[str, Any]:
        return desk.get_receipts(invoice_id)

    @server.tool(description=Desk.find_related_invoices.__doc__)
    def find_related_invoices(invoice_id: str) -> list[dict[str, Any]]:
        return desk.find_related_invoices(invoice_id)

    @server.tool(description=Desk.decide.__doc__)
    def decide(invoice_id: str, decision: Literal["release", "hold", "escalate"], reason: str) -> dict[str, Any]:
        return desk.decide(invoice_id, decision, reason)

    return server


if __name__ == "__main__":
    build_server(Desk(build_books(200, seed=1))).run()
