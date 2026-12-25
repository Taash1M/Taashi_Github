"""Write synthetic bills in the shape each cloud really exports, plus the incidents hidden in them.

- AWS: Cost and Usage Report 2.0 columns, with Savings Plan lines that cancel out
- Azure: cost and usage details, with tags as JSON text
- GCP: the BigQuery billing export, with credits and labels as nested lists

Every account, resource and amount is made up.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

START = date(2026, 6, 1)
DAYS = 183
TEAMS = ("search", "checkout", "growth", "risk", "data-platform")
SAVINGS_PLAN_DISCOUNT = 0.28

# service, share of the fleet, typical dollars a day for one resource
CATALOG = {
    "aws": [("AmazonEC2", 0.40, 42), ("AmazonRedshift", 0.10, 160), ("AmazonS3", 0.20, 18), ("AWSGlue", 0.18, 35),
            ("AmazonBedrock", 0.12, 55)],
    "azure": [("Virtual Machines", 0.40, 38), ("Azure Databricks", 0.30, 120), ("Storage", 0.30, 14)],
    "gcp": [("BigQuery", 0.45, 90), ("Compute Engine", 0.30, 40), ("Cloud Storage", 0.25, 12)],
}
FLEET = {"aws": 320, "azure": 140, "gcp": 140}


@dataclass(frozen=True)
class Incident:
    kind: str
    cloud: str
    service: str
    team: str
    start: str
    days: int
    extra_dollars: float


@dataclass(frozen=True)
class Resource:
    cloud: str
    service: str
    resource_id: str
    team: str | None
    tag_key: str
    daily: float


def _fleet(rng: np.random.Generator) -> list[Resource]:
    resources = []
    for cloud, count in FLEET.items():
        services = CATALOG[cloud]
        picks = rng.choice(len(services), size=count, p=[s[1] for s in services])
        for number, pick in enumerate(picks):
            service, _, typical = services[pick]
            roll = rng.random()
            team: str | None = str(rng.choice(TEAMS))
            key = str(rng.choice(["team", "Team", "cost-center"], p=[0.7, 0.2, 0.1]))
            if roll < 0.07:
                team = None  # nobody tagged it
            elif roll < 0.17:
                team = "shared"  # used by everyone, such as a network hub
            resources.append(Resource(cloud, service, f"{cloud}-{service.lower().replace(' ', '-')}-{number:04d}", team, key,
                                      float(typical * rng.lognormal(0, 0.5))))
    return resources


def _incidents(rng: np.random.Generator, count: int) -> list[tuple[Incident, int, np.ndarray]]:
    planned: list[tuple[Incident, int, np.ndarray]] = []
    used: set[tuple[str, str]] = set()
    while len(planned) < count:
        cloud = str(rng.choice(list(CATALOG)))
        service = str(rng.choice([s[0] for s in CATALOG[cloud]]))
        team = str(rng.choice(TEAMS))
        if (service, team) in used:
            continue
        used.add((service, team))
        kind = str(rng.choice(["spike", "left_running", "creep"], p=[0.4, 0.4, 0.2]))
        first = int(rng.integers(50, DAYS - 25))
        size = float(np.clip(rng.lognormal(np.log(350), 0.8), 60, 2500))  # many are small, a few are large
        if kind == "spike":  # one bad job
            extra = np.array([size * 2])
        elif kind == "left_running":  # a cluster that nobody stopped
            extra = np.full(int(rng.integers(5, 15)), size)
        else:  # a cost that grows a little every day
            extra = size * np.arange(1, 21) / 20
        when = (START + timedelta(days=first)).isoformat()
        planned.append((Incident(kind, cloud, service, team, when, len(extra), round(float(extra.sum()), 2)), first, extra))
    return planned


def write_bills(folder: Path, seed: int, incidents: int = 12) -> list[Incident]:
    rng = np.random.default_rng(seed)
    folder.mkdir(parents=True, exist_ok=True)
    fleet, planned = _fleet(rng), _incidents(rng, incidents)
    dates = [START + timedelta(days=d) for d in range(DAYS)]
    weekend = np.array([0.72 if d.weekday() >= 5 else 1.0 for d in dates])
    growth = np.linspace(1.0, 1.18, DAYS)
    costs = {r.resource_id: r.daily * weekend * growth * rng.lognormal(0, 0.15, DAYS) for r in fleet}
    # Ordinary things that look like incidents: month-start batch jobs, and a few planned launches.
    month_start = np.array([d.day == 1 for d in dates])
    for r in rng.choice(np.array(fleet, dtype=object), size=25, replace=False):
        costs[r.resource_id] = costs[r.resource_id] * np.where(month_start, rng.uniform(1.5, 4), 1.0)
    for r in rng.choice(np.array(fleet, dtype=object), size=4, replace=False):
        costs[r.resource_id][int(rng.integers(60, DAYS - 10)):] *= rng.uniform(1.5, 3)
    for incident, first, extra in planned:
        owners = [r for r in fleet if (r.service, r.team) == (incident.service, incident.team)]
        if not owners:  # give the team one small resource, so the incident has somewhere to happen
            owner = Resource(incident.cloud, incident.service, f"{incident.cloud}-extra-{first}", incident.team, "team", 10.0)
            fleet.append(owner)
            costs[owner.resource_id] = 10.0 * weekend * growth
            owners = [owner]
        costs[owners[0].resource_id][first:first + len(extra)] += extra
    writers = {"aws": _aws, "azure": _azure, "gcp": _gcp}
    for cloud, writer in writers.items():
        rows = writer([r for r in fleet if r.cloud == cloud], costs, dates, rng)
        pq.write_table(rows, folder / f"{cloud}.parquet", compression="zstd")
    found = [incident for incident, _, _ in planned]
    (folder / "incidents.json").write_text(json.dumps([asdict(i) for i in found], indent=2))
    return found


def _tags(resource: Resource) -> dict[str, str]:
    return {} if resource.team is None else {resource.tag_key: resource.team}


def _aws(fleet: list[Resource], costs: dict, dates: list[date], rng: np.random.Generator) -> pa.Table:
    rows = []

    def add(day, kind, service, resource_id, unblended, effective, tags, used=None, commitment=None):
        rows.append({"bill_payer_account_id": "111111111111", "line_item_usage_account_id": "222222222222",
                     "line_item_usage_start_date": datetime(day.year, day.month, day.day, tzinfo=UTC),
                     "line_item_line_item_type": kind, "line_item_product_code": service,
                     "line_item_resource_id": resource_id, "line_item_unblended_cost": round(unblended, 6),
                     "savings_plan_savings_plan_effective_cost": round(effective, 6),
                     "savings_plan_used_commitment": used, "savings_plan_total_commitment_to_date": commitment,
                     "line_item_currency_code": "USD", "resource_tags": list(tags.items())})

    covered = {r.resource_id for i, r in enumerate(x for x in fleet if x.service == "AmazonEC2") if i % 2 == 0}
    commitment = round(sum(np.median(costs[i]) for i in covered) * (1 - SAVINGS_PLAN_DISCOUNT) * 1.02, 2)
    for index, day in enumerate(dates):
        room = commitment
        for r in fleet:
            on_demand = round(float(costs[r.resource_id][index]), 6)
            wanted = on_demand * (1 - SAVINGS_PLAN_DISCOUNT)
            if r.resource_id in covered and wanted <= room:
                # The report lists covered use at full price and then takes it off again.
                add(day, "SavingsPlanCoveredUsage", r.service, r.resource_id, on_demand, wanted, _tags(r))
                add(day, "SavingsPlanNegation", r.service, r.resource_id, -on_demand, 0.0, _tags(r))
                room -= round(wanted, 6)
            else:
                add(day, "Usage", r.service, r.resource_id, on_demand, 0.0, _tags(r))
        add(day, "SavingsPlanRecurringFee", "ComputeSavingsPlans", "sp-0001", commitment, 0.0, {},
            round(commitment - room, 6), commitment)
    schema = pa.schema([
        ("bill_payer_account_id", pa.string()), ("line_item_usage_account_id", pa.string()),
        ("line_item_usage_start_date", pa.timestamp("us", tz="UTC")), ("line_item_line_item_type", pa.string()),
        ("line_item_product_code", pa.string()), ("line_item_resource_id", pa.string()),
        ("line_item_unblended_cost", pa.float64()), ("savings_plan_savings_plan_effective_cost", pa.float64()),
        ("savings_plan_used_commitment", pa.float64()), ("savings_plan_total_commitment_to_date", pa.float64()),
        ("line_item_currency_code", pa.string()), ("resource_tags", pa.map_(pa.string(), pa.string()))])
    return pa.Table.from_pylist(rows, schema=schema)


def _azure(fleet: list[Resource], costs: dict, dates: list[date], rng: np.random.Generator) -> pa.Table:
    rows = []
    for index, day in enumerate(dates):
        for r in fleet:
            rows.append({"date": day.strftime("%m/%d/%Y"), "billingAccountId": "az-billing-1", "subscriptionId": "sub-analytics",
                         "meterCategory": r.service, "resourceId": f"/subscriptions/sub-analytics/{r.resource_id}",
                         "costInBillingCurrency": round(float(costs[r.resource_id][index]), 6), "billingCurrency": "USD",
                         "chargeType": "Usage", "tags": json.dumps(_tags(r)) if r.team else ""})
        if day.day == 15:
            rows.append({"date": day.strftime("%m/%d/%Y"), "billingAccountId": "az-billing-1",
                         "subscriptionId": "sub-analytics", "meterCategory": "Virtual Machines", "resourceId": "",
                         "costInBillingCurrency": -round(float(rng.uniform(50, 200)), 6), "billingCurrency": "USD",
                         "chargeType": "Refund", "tags": ""})
    return pa.Table.from_pylist(rows)


def _gcp(fleet: list[Resource], costs: dict, dates: list[date], rng: np.random.Generator) -> pa.Table:
    rows = []
    for index, day in enumerate(dates):
        start = datetime(day.year, day.month, day.day, tzinfo=UTC)
        for r in fleet:
            net = round(float(costs[r.resource_id][index]), 6)
            credits = []
            gross = net
            if r.service == "Compute Engine":  # list price, then a sustained use credit
                gross = round(net / 0.8, 6)
                credits = [{"type": "SUSTAINED_USAGE_DISCOUNT", "amount": round(net - gross, 6)}]
            rows.append({"billing_account_id": "GCP-BILLING-1", "project": {"id": "analytics-prod"},
                         "service": {"description": r.service}, "usage_start_time": start,
                         "resource": {"name": r.resource_id}, "cost": gross, "currency": "USD", "cost_type": "regular",
                         "credits": credits, "labels": [{"key": k, "value": v} for k, v in _tags(r).items()]})
    schema = pa.schema([
        ("billing_account_id", pa.string()), ("project", pa.struct([("id", pa.string())])),
        ("service", pa.struct([("description", pa.string())])), ("usage_start_time", pa.timestamp("us", tz="UTC")),
        ("resource", pa.struct([("name", pa.string())])), ("cost", pa.float64()), ("currency", pa.string()),
        ("cost_type", pa.string()),
        ("credits", pa.list_(pa.struct([("type", pa.string()), ("amount", pa.float64())]))),
        ("labels", pa.list_(pa.struct([("key", pa.string()), ("value", pa.string())])))])
    return pa.Table.from_pylist(rows, schema=schema)
