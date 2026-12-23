"""Run the Investigator using RabbitMQ alerts or one local fixture."""
import argparse
from contextlib import contextmanager
import json
import os
import sqlite3
from pathlib import Path
import sys
import time

from investigation import ModelError, OllamaChat, investigate
from storage import ROOT, Store

QUEUE = "shield.investigator.alerts.v1"
FAILED_QUEUE = QUEUE + ".failed"
DEFAULT_BROKER = "amqp://investigator:local-demo@127.0.0.1:5673/%2F"


def format_alert(incident_id):
    return json.dumps({"schema_version": 1, "incident_id": incident_id}).encode("utf-8")


def parse_alert(body):
    if len(body) > 1024:
        raise ValueError("Alert is too large.")
    alert = json.loads(body)
    if (
        not isinstance(alert, dict)
        or set(alert) != {"schema_version", "incident_id"}
        or type(alert["schema_version"]) is not int
        or alert["schema_version"] != 1
        or not isinstance(alert["incident_id"], str)
        or not 1 <= len(alert["incident_id"].strip()) <= 120
    ):
        raise ValueError("Invalid Investigator alert.")
    return alert["incident_id"]


@contextmanager
def broker(url):
    try:
        import pika
    except ModuleNotFoundError as error:
        raise RuntimeError("Install the RabbitMQ client from requirements.txt first.") from error
    parameters = pika.URLParameters(url)
    # The single worker may spend several minutes in local inference.
    parameters.heartbeat = 1200
    parameters.connection_attempts = 4
    parameters.retry_delay = 2
    parameters.blocked_connection_timeout = 30
    try:
        connection = pika.BlockingConnection(parameters)
        try:
            channel = connection.channel()
            channel.queue_declare(FAILED_QUEUE, durable=True)
            channel.queue_declare(
                QUEUE, durable=True, arguments={
                    "x-dead-letter-exchange": "", "x-dead-letter-routing-key": FAILED_QUEUE,
                },
            )
            yield channel, pika
        finally:
            if connection.is_open:
                connection.close()
    except pika.exceptions.AMQPError as error:
        raise RuntimeError("RabbitMQ could not complete the queue operation.") from error


def publish(url, incident_id):
    with broker(url) as (channel, pika):
        channel.confirm_delivery()
        channel.basic_publish(
            exchange="", routing_key=QUEUE, body=format_alert(incident_id), mandatory=True,
            properties=pika.BasicProperties(content_type="application/json", delivery_mode=2),
        )


def handle_delivery(channel, delivery_tag, body, store, chat):
    try:
        incident_id = parse_alert(body)
        report = investigate(store, incident_id, chat)
    except ValueError as error:
        channel.basic_nack(delivery_tag, requeue=False)
        print(f"Moved invalid alert to the failed queue: {error}", file=sys.stderr)
        return None
    except (OSError, RuntimeError, sqlite3.Error) as error:
        channel.basic_nack(delivery_tag, requeue=True)
        raise RuntimeError("Investigation failed. The alert was requeued for the next worker run.") from error
    channel.basic_ack(delivery_tag)
    return report


def worker(url, store, chat, once):
    with broker(url) as (channel, _):
        idle_deadline = time.monotonic() + 15
        while True:
            method, _, body = channel.basic_get(QUEUE, auto_ack=False)
            if method is None:
                if once and time.monotonic() >= idle_deadline:
                    raise RuntimeError("No alert arrived in the Investigator queue.")
                channel.connection.sleep(0.25)
                continue
            report = handle_delivery(channel, method.delivery_tag, body, store, chat)
            if report is not None:
                print(json.dumps(report, ensure_ascii=False), flush=True)
                if once:
                    return


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=Path(
        os.environ.get("INVESTIGATOR_DB", str(ROOT / "runtime/investigator.sqlite3"))))
    parser.add_argument("--broker", default=os.environ.get("INVESTIGATOR_AMQP_URL", DEFAULT_BROKER))
    parser.add_argument("--ollama", default=os.environ.get("INVESTIGATOR_OLLAMA_URL", "http://127.0.0.1:11434"))
    parser.add_argument("--model", default=os.environ.get("INVESTIGATOR_MODEL", "qwen3:8b"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("seed", help="Load the fictional policy and incident records.")
    for command, help_text in (
        ("publish", "Send one known incident to RabbitMQ."),
        ("direct", "Investigate a fixture through Ollama without a broker."),
        ("report", "Print the saved report for an incident."),
    ):
        commands.add_parser(command, help=help_text).add_argument("incident_id")
    commands.add_parser("worker", help="Read alerts from RabbitMQ.").add_argument("--once", action="store_true")
    args = parser.parse_args()
    store = Store(args.database)
    try:
        store.initialize()
        chat = OllamaChat(args.ollama, args.model)
        if args.command == "publish":
            store.incident(args.incident_id)
            publish(args.broker, args.incident_id)
        elif args.command == "worker":
            worker(args.broker, store, chat, args.once)
        elif args.command == "direct":
            print(json.dumps(investigate(store, args.incident_id, chat), indent=2, ensure_ascii=False))
        elif args.command == "report":
            report = store.report(args.incident_id)
            if report is None:
                raise RuntimeError("No saved report for that incident.")
            print(json.dumps(report, indent=2, ensure_ascii=False))
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as error:
        print(f"Investigator: {error}", file=sys.stderr)
        cause = error.__cause__
        if isinstance(cause, ModelError):
            print(f"Model: {cause}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
