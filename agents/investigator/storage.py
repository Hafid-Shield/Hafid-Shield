"""Read exact, company-scoped incident evidence and keep one report per alert."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3

ROOT = Path(__file__).resolve().parent


class UnknownIncident(ValueError):
    pass


class Store:
    def __init__(self, path):
        self.path = Path(path)

    def connect(self):
        connection = sqlite3.connect(self.path, timeout=10)
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def initialize(self):
        catalog = json.loads((ROOT / "fixtures/rules.json").read_text(encoding="utf-8"))
        incidents = json.loads((ROOT / "fixtures/incidents.json").read_text(encoding="utf-8"))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS rules (
                    id TEXT NOT NULL, version INTEGER NOT NULL, data TEXT NOT NULL,
                    PRIMARY KEY (id, version)
                );
                CREATE TABLE IF NOT EXISTS incidents (
                    id TEXT PRIMARY KEY, data TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS reports (
                    incident_id TEXT PRIMARY KEY REFERENCES incidents(id),
                    data TEXT NOT NULL
                );
            """)
            for raw in catalog["rules"] + catalog["historical_revisions"]:
                rule = {field: value for field, value in raw.items() if field != "samples"}
                db.execute("INSERT OR IGNORE INTO rules VALUES (?, ?, ?)",
                           (rule["id"], rule["version"], json.dumps(rule)))
            for raw in incidents:
                incident = {field: value for field, value in raw.items()
                            if field not in ("expected", "expected_patch")}
                db.execute("INSERT OR IGNORE INTO incidents VALUES (?, ?)",
                           (incident["id"], json.dumps(incident)))

    def incident(self, incident_id):
        with closing(self.connect()) as db:
            row = db.execute("SELECT data FROM incidents WHERE id = ?", (incident_id,)).fetchone()
        if row is None:
            raise UnknownIncident(f"Unknown incident: {incident_id}")
        return json.loads(row[0])

    def rule(self, incident):
        with closing(self.connect()) as db:
            row = db.execute("SELECT data FROM rules WHERE id = ? AND version = ?",
                             (incident["rule"], incident["version"])).fetchone()
        if row is None:
            return None
        rule = json.loads(row[0])
        if rule["service"] != "*" and (
            rule["service"] != incident["service"] or rule["action"] != incident["action"]
        ):
            return None
        return rule

    def current_rule_version(self, rule_id):
        with closing(self.connect()) as db:
            return db.execute("SELECT MAX(version) FROM rules WHERE id = ?", (rule_id,)).fetchone()[0]

    def report(self, incident_id):
        with closing(self.connect()) as db:
            row = db.execute("SELECT data FROM reports WHERE incident_id = ?", (incident_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def save_report(self, incident_id, report):
        with closing(self.connect()) as db, db:
            db.execute("INSERT OR IGNORE INTO reports VALUES (?, ?)",
                       (incident_id, json.dumps(report)))
            row = db.execute("SELECT data FROM reports WHERE incident_id = ?", (incident_id,)).fetchone()
        return json.loads(row[0])
