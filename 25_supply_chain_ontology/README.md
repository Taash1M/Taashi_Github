# 25. Late parts: which customer orders are hit, and what to do about it

A supplier emails that a shipment is three weeks late. A planner now has to work out which customer orders depend on that part, sometimes three levels down in a bill of materials, and which of those will really miss their date. Then someone has to choose: pay to speed up the shipment, use a replacement part, or call the customer.

This project models that business as an ontology: objects (suppliers, parts, shipments, orders), the links between them, and a short list of actions that are the only way to change anything. That is the approach Palantir Foundry made popular. It is written here in plain Python, YAML and DuckDB to learn the ideas. **It does not use Foundry or any Palantir software.**

*Personal experiment on synthetic data. It isn't work done for an employer.*

```mermaid
graph LR
    S[Supplier] --- H[Shipment]
    H --- P[Part]
    P ---|"bill of materials,<br/>any depth"| P
    P ---|approved replacement| P
    P --- O[Customer order]
    O --- C[Customer]
    X["Actions:<br/>report_delay<br/>expedite_shipment<br/>use_substitute"] ==>|change| H
    X ==>|change| O
```

## Results

1,500 open orders, 40 products, 240 bought parts. Each of 240 shipments was delayed by 21 days, one at a time.

| Way to find the affected orders | Orders flagged | Really late |
| --- | --- | --- |
| Every order that contains the part | 21,574 | 743 |
| Orders with that part due during the gap | 5,441 | 743 |
| **Plan that gives stock and shipments to orders in turn** | **743** | **743** |

By this plan's rules, both shortcuts find every late order, so neither is wrong. They also hand the planner 7 to 29 orders to check for each one that matters. More than half of the delays (135 of 240) made no order late at all, because stock covered the gap.

**Choosing a response.** Without action, those delays push $7.28M of orders past their date. The search spends $1.50M on faster shipping and replacement parts and brings that down to $0.69M. In 13 cases it found nothing worth paying for.

**Checking the search.** It adds the most useful action until nothing helps, which is quick but can miss the best mix. In the 80 cases small enough to try every combination, it found the best answer in 69. The worst miss cost $9,136.

Full numbers are in [`results/study.json`](results/study.json).

## Run it

Python 3.11 or later.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export PYTHONPATH=src
python -m pytest tests            # 24 tests, about a second
python -m supply_ontology.demo    # rebuilds the numbers above, under a minute
```

## Design choices

- **Actions are the only way in.** Each one names who may use it, what it may edit and what it needs. A planner can't spend money on shipping, and nobody can use a replacement that engineering hasn't approved.
- **Scenarios are free.** A scenario is a thin layer over the real data, so a planner can try ten answers and throw nine away.
- **A scenario is replayed, not copied.** When a manager adopts one, every action is checked again against today's data. If somebody else has already sped up that shipment, the whole scenario is refused and nothing changes.
- **Limits apply to the total.** The first version capped each request to 14 days, and the search simply asked twice. Now the shipment remembers how far it has been moved.

## Files

| Path | What it holds |
| --- | --- |
| [`ontology.yml`](ontology.yml) | Objects, links and actions |
| [`src/supply_ontology/model.py`](src/supply_ontology/model.py) | Typed objects, links in both directions, scenarios |
| [`src/supply_ontology/actions.py`](src/supply_ontology/actions.py) | The three actions, with roles and history |
| [`src/supply_ontology/planning.py`](src/supply_ontology/planning.py) | Recursive SQL over the bill of materials, and the plan |
| [`src/supply_ontology/respond.py`](src/supply_ontology/respond.py) | The search, and the exhaustive check |

## Limits

- The plan ignores build time and factory capacity. An order is ready when its last part arrives.
- Orders get parts strictly in order of due date, then customer tier.
- A late order counts at its full value, though many customers would wait. Real penalties would change what is worth paying for.
- Everything runs in memory for one planner. There is no database behind it and no user login.
