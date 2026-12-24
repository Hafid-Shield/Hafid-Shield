"""Receive Shield input records and investigate alerts from RabbitMQ."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import sqlite3
import sys
import time

from contract import ContractError, alert_message, parse_message, validate_scope
from investigation import ModelError, investigate
from providers import PROVIDERS, make_chat
from storage import ROOT, MissingRecord, Store

QUEUE = "shield.investigator.v2"
FAILED_QUEUE = QUEUE + ".failed"
RETRY_QUEUE = QUEUE + ".retry"
RETRY_MS = 15000
MAX_RETRIES = 5
DEFAULT_BROKER = "amqp://investigator:local-demo@127.0.0.1:5673/%2F"


@contextmanager
def broker(url):
    try:
        import pika
    except ModuleNotFoundError as error:
        raise RuntimeError("Install the RabbitMQ client from requirements.txt first.") from error
    parameters = pika.URLParameters(url)
    parameters.heartbeat = 1200
    parameters.connection_attempts = 4
    parameters.retry_delay = 2
    parameters.blocked_connection_timeout = 30
    try:
        connection = pika.BlockingConnection(parameters)
        try:
            channel = connection.channel()
            channel.queue_declare(FAILED_QUEUE, durable=True)
            channel.queue_declare(QUEUE, durable=True, arguments={
                "x-dead-letter-exchange": "", "x-dead-letter-routing-key": FAILED_QUEUE,
            })
            channel.queue_declare(RETRY_QUEUE, durable=True, arguments={
                "x-message-ttl": RETRY_MS, "x-dead-letter-exchange": "", "x-dead-letter-routing-key": QUEUE,
            })
            channel.confirm_delivery()
            yield channel, pika
        finally:
            if connection.is_open:
                connection.close()
    except pika.exceptions.AMQPError as error:
        raise RuntimeError("RabbitMQ could not complete the queue operation.") from error


def send(channel, pika, target, body, headers=None):
    channel.basic_publish(
        exchange="", routing_key=target, body=body, mandatory=True,
        properties=pika.BasicProperties(content_type="application/json", delivery_mode=2, headers=headers),
    )


def publish(url, messages):
    bodies = [json.dumps(message, ensure_ascii=False).encode("utf-8") for message in messages]
    for body in bodies:
        parse_message(body)
    with broker(url) as (channel, pika):
        for body in bodies:
            send(channel, pika, QUEUE, body)


def handle_delivery(channel, pika, tag, properties, body, store, chat):
    headers = (properties.headers or {}) if properties is not None else {}
    try:
        message = parse_message(body)
        if message["type"] == "alert":
            report = investigate(store, message["scope"], message["incident_id"], message["revision"], chat)
        else:
            store.put(message)
            report = None
    except ContractError as error:
        channel.basic_nack(tag, requeue=False)
        print(f"Rejected message: {error}", file=sys.stderr)
        return None
    except (MissingRecord, ModelError, sqlite3.OperationalError, OSError) as error:
        attempt = headers.get("investigator_attempt", 0)
        if type(attempt) is not int or attempt < 0:
            attempt = 0
        if attempt >= MAX_RETRIES:
            channel.basic_nack(tag, requeue=False)
            print(f"Retry limit reached: {error}", file=sys.stderr)
        else:
            # Publisher confirmation happens before the original delivery is acknowledged.
            send(channel, pika, RETRY_QUEUE, body, {"investigator_attempt": attempt + 1})
            channel.basic_ack(tag)
            print(f"Retry {attempt + 1} scheduled: {error}", file=sys.stderr)
        return None
    channel.basic_ack(tag)
    return report


def worker(url, store, chat, once, idle_timeout=120):
    with broker(url) as (channel, pika):
        idle_deadline = time.monotonic() + idle_timeout
        while True:
            method, properties, body = channel.basic_get(QUEUE, auto_ack=False)
            if method is None:
                if once and time.monotonic() >= idle_deadline:
                    raise RuntimeError("No completed investigation arrived before the wait limit.")
                channel.connection.sleep(0.25)
                continue
            report = handle_delivery(channel, pika, method.delivery_tag, properties, body, store, chat)
            if report is not None:
                print(json.dumps(report, ensure_ascii=False), flush=True)
                if once:
                    return report


def case_alert(store, args, scope):
    revision = args.revision if args.revision is not None else store.latest("case", scope, args.incident_id)
    if revision is None:
        raise MissingRecord("No matching case is stored. Import a case or run seed for the bundled test data.")
    return alert_message(scope, args.incident_id, revision)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", type=Path, default=Path(
        os.environ.get("INVESTIGATOR_DB", str(ROOT / "runtime/investigator.sqlite3"))))
    parser.add_argument("--broker", default=os.environ.get("INVESTIGATOR_AMQP_URL", DEFAULT_BROKER))
    parser.add_argument("--ollama", default=os.environ.get("INVESTIGATOR_OLLAMA_URL", "http://127.0.0.1:11434"))
    parser.add_argument("--provider", choices=PROVIDERS,
                        default=os.environ.get("INVESTIGATOR_PROVIDER", "ollama"))
    parser.add_argument("--model", default=os.environ.get("INVESTIGATOR_MODEL"))
    parser.add_argument("--application", default="enterprise-it")
    parser.add_argument("--company", default="novalume")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("seed", help="Import the original sample rules and cases for manual testing.")
    for name, help_text in (
        ("submit", "Publish Shield data or alert messages from a JSON file."),
        ("import", "Import Shield data records directly into a local database."),
    ):
        commands.add_parser(name, help=help_text).add_argument("path", type=Path)
    for name, help_text in (
        ("publish", "Send a stored case alert to RabbitMQ."),
        ("direct", "Investigate a stored case directly with the selected model."),
        ("report", "Print a saved report for a case revision."),
    ):
        command = commands.add_parser(name, help=help_text)
        command.add_argument("incident_id")
        command.add_argument("--revision", type=int)
    commands.add_parser("worker", help="Receive Shield records and alerts.").add_argument("--once", action="store_true")
    args = parser.parse_args()
    store = Store(args.database)
    scope = {"application": args.application, "company": args.company}
    try:
        validate_scope(scope)
        store.initialize()
        if args.provider not in PROVIDERS:
            raise ValueError("Select one of these model providers: " + ", ".join(PROVIDERS))
        if args.command in ("worker", "direct"):
            chat = make_chat(args.provider, args.model, args.ollama)
        if args.command == "seed":
            from sample_data import fixture_messages
            messages = list(fixture_messages())
            for message in messages:
                store.put(message)
            print(f"Loaded {len(messages)} sample rule versions and cases.")
        elif args.command in ("import", "submit"):
            raw = json.loads(args.path.read_text(encoding="utf-8-sig"))
            messages = raw if isinstance(raw, list) else [raw]
            if args.command == "submit":
                publish(args.broker, messages)
            else:
                for message in messages:
                    store.put(message)
            print(f"Processed {len(messages)} input message(s).")
        elif args.command == "worker":
            worker(args.broker, store, chat, args.once)
        else:
            alert = case_alert(store, args, scope)
            revision = alert["revision"]
            if args.command == "publish":
                publish(args.broker, [alert])
            elif args.command == "direct":
                print(json.dumps(investigate(store, scope, args.incident_id, revision, chat), indent=2,
                                 ensure_ascii=False))
            else:
                report = store.report(scope, args.incident_id, revision)
                if report is None:
                    raise RuntimeError("No report exists for that case revision.")
                print(json.dumps(report, indent=2, ensure_ascii=False))
    except (OSError, ValueError, RuntimeError, sqlite3.Error) as error:
        print(f"Investigator: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
