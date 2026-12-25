"""Connection settings. Defaults match docker-compose.yml; override them with environment variables."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Settings:
    pg_dsn: str = field(default_factory=lambda: os.getenv(
        "PG_DSN", "postgresql://shop:local-demo-only@127.0.0.1:55432/shop"))
    kafka: str = field(default_factory=lambda: os.getenv("KAFKA_BOOTSTRAP", "127.0.0.1:59092"))
    connect_url: str = field(default_factory=lambda: os.getenv("CONNECT_URL", "http://127.0.0.1:58083"))
    warehouse: Path = field(default_factory=lambda: Path(
        os.getenv("WAREHOUSE", str(ROOT / "warehouse"))).resolve())
    topic_prefix: str = "shop.shop"

    def catalog_properties(self) -> dict[str, str]:
        """SQLite catalog and local files here. On AWS use type=glue with an s3:// warehouse."""
        return {"type": "sql", "uri": f"sqlite:///{self.warehouse}/catalog.db",
                "warehouse": f"file://{self.warehouse}/data"}

    def topic(self, table: str) -> str:
        return f"{self.topic_prefix}.{table}"
