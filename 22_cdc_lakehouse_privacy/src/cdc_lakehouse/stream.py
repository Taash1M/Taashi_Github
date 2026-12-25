"""Read the CDC topics from the offsets that the Iceberg tables say come next."""
from __future__ import annotations

from collections.abc import Iterator

from confluent_kafka import Consumer, Message, TopicPartition
from confluent_kafka.admin import AdminClient

from .events import ChangeEvent, decode
from .settings import Settings
from .sink import IcebergSink


def partitions(settings: Settings, topic: str) -> list[int]:
    metadata = AdminClient({"bootstrap.servers": settings.kafka}).list_topics(timeout=15)
    return list(metadata.topics[topic].partitions) if topic in metadata.topics else []


def read_topic(settings: Settings, topic: str, start: dict[int, int] | None = None) -> Iterator[Message]:
    """Yield messages from `start` up to where each partition ended when the call began."""
    consumer = Consumer({"bootstrap.servers": settings.kafka, "group.id": "iceberg-sink",
                         "enable.auto.commit": False, "auto.offset.reset": "earliest"})
    try:
        ends, assignment = {}, []
        for partition in partitions(settings, topic):
            low, high = consumer.get_watermark_offsets(TopicPartition(topic, partition), timeout=15)
            first = max(low, (start or {}).get(partition, 0))
            if first < high:
                ends[partition] = high
                assignment.append(TopicPartition(topic, partition, first))
        if assignment:
            consumer.assign(assignment)
        while ends:
            for message in consumer.consume(num_messages=1_000, timeout=0.5):
                if message.error():
                    raise RuntimeError(message.error())
                end = ends.get(message.partition())
                if end is None or message.offset() >= end:
                    continue
                if message.offset() == end - 1:
                    del ends[message.partition()]
                yield message
    finally:
        consumer.close()


def read_events(settings: Settings, sink: IcebergSink, table: str) -> Iterator[ChangeEvent]:
    for message in read_topic(settings, settings.topic(table), sink.next_offsets(table)):
        event = decode(message.partition(), message.offset(), message.value())
        if event is not None:
            yield event


def drain(settings: Settings, sink: IcebergSink, *, batch_size: int = 20_000) -> int:
    """Consume every topic up to where it ends now, and return the number of change events read."""
    total = 0
    for table in sink.contracts:  # one topic at a time keeps each Iceberg commit to one table
        batch: list[ChangeEvent] = []
        for event in read_events(settings, sink, table):
            batch.append(event)
            if len(batch) >= batch_size:
                sink.write(batch)
                total += len(batch)
                batch = []
        if batch:
            sink.write(batch)
            total += len(batch)
    return total


def purge_topic(settings: Settings, sink: IcebergSink, table: str) -> dict[int, int]:
    """Delete Kafka records that the lakehouse has already committed. Returns the new low offsets."""
    topic = settings.topic(table)
    request = [TopicPartition(topic, p, o) for p, o in sink.next_offsets(table).items() if o > 0]
    if not request:
        return {}
    admin = AdminClient({"bootstrap.servers": settings.kafka})  # must outlive the futures
    results = admin.delete_records(request)
    return {tp.partition: future.result(timeout=30).low_watermark for tp, future in results.items()}
