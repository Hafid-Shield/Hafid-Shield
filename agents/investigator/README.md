# Spring Shield Investigator

This prototype investigates fictional Enterprise IT alerts. It runs one local model and reads test evidence with three tools. It stores a JSON report and can include a draft rule revision when the test evidence supports a change.

## Data

- `fixtures/rules.json` contains 60 rules, with 10 shared checks and 50 checks across all ten Enterprise IT services. Each rule has an allowed and blocked test input. One historical rate-limit revision is included separately.
- `fixtures/incidents.json` contains 13 fictional incidents, including correct blocks, incomplete evidence, an old rule version, and a rate limit that differs from an approved change record.
- Most rules represent checks visible in the Enterprise IT source or gateway. Entries marked `simulation` describe proposed Shield checks. The old Equipment-to-IT-Support retry story is outside this dataset. The demo rate cases concern Equipment’s own inventory action.
- RabbitMQ carries a JSON message with a schema version and incident ID. SQLite stores the events, evidence, exact rule revisions, and reports. Test samples and expected answers stay out of the model’s context.

The Investigator reads only the database records for the supplied incident. It asks for tool lookups in one model turn, then receives the complete available event, rule and facts for the final report. Each report lists the source records supplied to the model. Drafts are attached to reports. Security rules stay in the seeded database under their existing versions. The Enterprise IT gateway, Shield starter, reviewer, and judge are separate from this prototype.

## Local setup

Run these commands from this folder with Python, Docker and Ollama installed. Start the Ollama app before using the model.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
ollama pull qwen3:8b
docker compose up -d --wait
.\.venv\Scripts\python.exe agent.py seed
.\.venv\Scripts\python.exe agent.py publish equipment-configured-limit-too-low
.\.venv\Scripts\python.exe agent.py worker --once
```

The worker prints the JSON report. Read the saved copy with:

```powershell
.\.venv\Scripts\python.exe agent.py report equipment-configured-limit-too-low
```

The demo broker listens on the local computer at port 5673. For a different broker, set `INVESTIGATOR_AMQP_URL` in the worker and publisher environments. Set `INVESTIGATOR_MODEL` to try a different Ollama model, or `INVESTIGATOR_DB` to use a fresh database for a repeat run. The default database is `runtime/investigator.sqlite3`. An incident already saved in a database reuses its report.

## Verification

```powershell
python -m unittest -v
docker compose config --quiet
```

The unit suite checks all 120 allowed and blocked rule inputs, the incident and revision references, and the agent’s report and queue behavior with scripted responses. Running the setup sequence also exercises the actual broker and local model. For a case where no rule change is warranted, publish `finance-partial-delivery` and run the worker again.
