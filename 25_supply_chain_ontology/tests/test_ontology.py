import json
from datetime import date, timedelta

import pytest
from supply_ontology.actions import Desk, User
from supply_ontology.data import TODAY, build_store
from supply_ontology.model import Ontology, OntologyError, Store
from supply_ontology.planning import NEVER, Planner, newly_late
from supply_ontology.respond import exhaustive, greedy, options

BUYER, PLANNER, MANAGER = User("Bo", "buyer"), User("Pia", "planner"), User("Max", "manager")


@pytest.fixture
def small() -> Store:
    """One tester (P) holds two boards (A). A board needs three chips (B1) and a case (B2)."""
    store = Store(Ontology.load())
    store.load("Supplier", [{"supplier_id": "S", "name": "S", "region": "EMEA"}])
    store.load("Customer", [{"customer_id": "C", "name": "C", "tier": 1}])
    store.load("Part", [{"part_id": p, "name": p, "made_in_house": p in "PA", "on_hand": n}
                        for p, n in (("P", 0), ("A", 0), ("B1", 6), ("B2", 100), ("B1X", 50))])
    store.load("BomLine", [{"bom_id": f"{x}{y}", "parent_id": x, "child_id": y, "quantity": q}
                           for x, y, q in (("P", "A", 2), ("A", "B1", 3), ("A", "B2", 1), ("P", "B2", 1))])
    store.load("Shipment", [{"shipment_id": "SH", "part_id": "B1", "supplier_id": "S", "quantity": 6, "expedited_days": 0,
                             "arrives": TODAY + timedelta(days=10), "expedite_dollars_per_day": 50}])
    store.load("Substitute", [{"substitute_id": s, "part_id": "B1", "replacement_id": "B1X", "approved": ok}
                              for s, ok in (("GOOD", True), ("BAD", False))])
    store.load("CustomerOrder", [{"order_id": f"O{n}", "customer_id": "C", "part_id": "P", "quantity": 1, "rank": n, "swaps": "{}",
                                  "due": TODAY + timedelta(days=d), "dollars": 5_000} for n, d in ((1, 5), (2, 12), (3, 80))])
    store.check_links()
    return store


def test_quantities_multiply_through_every_level(small):
    assert Planner(small).needs["P"] == {"B1": 6, "B2": 3}


def test_orders_get_parts_in_rank_order(small):
    plan = Planner(small).plan(small, TODAY)
    assert plan["O1"].ready == TODAY and not plan["O1"].late  # takes the six chips in stock
    assert plan["O2"].ready == TODAY + timedelta(days=10) and not plan["O2"].late  # waits for the shipment
    assert plan["O3"].ready == NEVER and plan["O3"].waiting_for == "B1"  # nothing is left for it


def test_a_delay_only_hurts_the_order_that_was_counting_on_it(small):
    planner, event = Planner(small), Desk(small).scenario()
    event.apply(PLANNER, "report_delay", shipment_id="SH", days=7)
    late = newly_late(planner.plan(small, TODAY), planner.plan(event.store, TODAY))
    assert [p.order_id for p in late] == ["O2"]
    assert planner.orders_that_contain("B1") == ["O1", "O2", "O3"]


def test_a_loop_in_the_bill_of_materials_does_not_hang(small):
    small.load("BomLine", [{"bom_id": "loop", "parent_id": "A", "child_id": "P", "quantity": 1}])
    assert Planner(small).needs["P"]["B1"] == 6


def test_links_work_in_both_directions(small):
    assert small.follow("shipment_supplier", "SH")["name"] == "S"
    assert [s["shipment_id"] for s in small.follow_back("shipment_part", "B1")] == ["SH"]


def test_a_scenario_leaves_the_real_data_alone(small):
    event = Desk(small).scenario()
    event.apply(PLANNER, "report_delay", shipment_id="SH", days=7)
    assert small.get("Shipment", "SH")["arrives"] == TODAY + timedelta(days=10)
    assert event.store.edits() == {"Shipment": ["SH"]}


@pytest.mark.parametrize(("user", "action", "parameters", "reason"), [
    (PLANNER, "expedite_shipment", {"shipment_id": "SH", "days": 3}, "a planner may not"),
    (BUYER, "expedite_shipment", {"shipment_id": "SH", "days": 15}, "14 days in total"),
    (BUYER, "expedite_shipment", {"shipment_id": "SH", "days": -3}, "14 days in total"),
    (BUYER, "expedite_shipment", {"shipment_id": "SH", "days": "3"}, "expected int"),
    (BUYER, "expedite_shipment", {"shipment_id": "SH"}, "exactly these parameters"),
    (BUYER, "report_delay", {"shipment_id": "SH", "days": 500}, "between 1 and 120"),
    (BUYER, "report_delay", {"shipment_id": "NOPE", "days": 5}, "there is no Shipment"),
    (PLANNER, "use_substitute", {"order_id": "O2", "substitute_id": "BAD"}, "not approved"),
    (MANAGER, "delete_everything", {}, "no action called"),
])
def test_actions_that_are_refused(small, user, action, parameters, reason):
    desk = Desk(small)
    with pytest.raises(OntologyError, match=reason):
        desk.apply(user, action, **parameters)
    assert desk.history == []


def test_expediting_twice_cannot_pass_the_limit(small):
    desk = Desk(small)
    desk.apply(BUYER, "expedite_shipment", shipment_id="SH", days=9)
    with pytest.raises(OntologyError, match="in total"):
        desk.apply(BUYER, "expedite_shipment", shipment_id="SH", days=9)


def test_a_replacement_frees_the_order_from_the_late_part(small):
    planner, desk = Planner(small), Desk(small)
    desk.apply(PLANNER, "report_delay", shipment_id="SH", days=7)
    desk.apply(PLANNER, "use_substitute", order_id="O2", substitute_id="GOOD")
    assert not planner.plan(desk.store, TODAY)["O2"].late
    assert json.loads(desk.store.get("CustomerOrder", "O2")["swaps"]) == {"B1": "B1X"}


def test_history_keeps_who_did_what_and_the_values_before(small):
    desk = Desk(small)
    desk.apply(PLANNER, "report_delay", shipment_id="SH", days=7)
    entry = desk.history[0]
    assert (entry["user"], entry["action"]) == ("Pia", "report_delay")
    assert entry["after"][0]["arrives"] - entry["before"][0]["arrives"] == timedelta(days=7)


def test_only_a_manager_adopts_and_every_step_is_checked_again(small):
    desk = Desk(small)
    plan = desk.scenario()
    plan.apply(PLANNER, "report_delay", shipment_id="SH", days=7)
    plan.apply(BUYER, "expedite_shipment", shipment_id="SH", days=10)
    with pytest.raises(OntologyError, match="only a manager"):
        desk.adopt(plan, PLANNER)
    desk.apply(BUYER, "expedite_shipment", shipment_id="SH", days=6)  # somebody else acted in the meantime
    with pytest.raises(OntologyError, match="in total"):
        desk.adopt(plan, MANAGER)
    assert len(desk.history) == 1  # none of the scenario was applied


def test_adopting_gives_the_same_result_as_the_scenario(small):
    desk = Desk(small)
    plan = desk.scenario()
    plan.apply(PLANNER, "report_delay", shipment_id="SH", days=7)
    assert desk.adopt(plan, MANAGER) == 1
    assert desk.store.get("Shipment", "SH") == plan.store.get("Shipment", "SH")


def test_greedy_finds_the_cheapest_answer_here(small):
    planner, event = Planner(small), Desk(small).scenario()
    event.apply(PLANNER, "report_delay", shipment_id="SH", days=7)
    late = newly_late(planner.plan(small, TODAY), planner.plan(event.store, TODAY))
    choices = options(event.store, late, "SH")
    score, chosen, _ = greedy(planner, event, choices, TODAY)
    # The replacement for O2 also leaves the late shipment for O3, which had no chips at all. Expediting saves only O2.
    assert [o.action for o in chosen] == ["use_substitute"]
    assert score == exhaustive(planner, event, choices, TODAY) == 400


def test_objects_must_fit_the_ontology(small):
    with pytest.raises(OntologyError, match="expected int"):
        small.load("Customer", [{"customer_id": "D", "name": "D", "tier": "1"}])
    with pytest.raises(OntologyError, match="do not match"):
        small.load("Customer", [{"customer_id": "D"}])
    small.load("CustomerOrder", [{**small.get("CustomerOrder", "O1"), "order_id": "O9", "customer_id": "GHOST"}])
    with pytest.raises(OntologyError, match="GHOST"):
        small.check_links()


def test_the_graph_query_never_misses_an_order_that_becomes_late():
    store = build_store(3, orders=300)
    planner = Planner(store)
    before = planner.plan(store, TODAY)
    for shipment in store.all("Shipment")[::60]:
        event = Desk(store).scenario()
        event.apply(PLANNER, "report_delay", shipment_id=shipment["shipment_id"], days=30)
        late = {p.order_id for p in newly_late(before, planner.plan(event.store, TODAY))}
        assert late <= set(planner.orders_that_contain(shipment["part_id"]))


def test_the_same_seed_gives_the_same_company():
    assert build_store(5, orders=50).all("CustomerOrder") == build_store(5, orders=50).all("CustomerOrder")
    assert isinstance(TODAY, date)
