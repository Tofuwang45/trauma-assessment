# trauma_assessment

LGPD-aware, trauma-informed WhatsApp voice-to-voice chatbot MVP for surveying
and supporting human-trafficking-related calls for help in Brazilian Portuguese.

> Status: MVP / reference implementation. Do **not** deploy to real users
> without completing the organizational compliance work (Meta Business
> Verification, ANPD DPIA, DPO appointment) described in
> [`docs/lgpd_compliance.md`](docs/lgpd_compliance.md).

## What it does

A WhatsApp user sends a voice memo in Brazilian Portuguese. Meta pushes a
webhook to `wa-webhook` (Cloud Run). The webhook verifies Meta's HMAC,
publishes the payload to Pub/Sub (`wa-inbound`), and returns HTTP 200 within
~1 second. A separate `wa-worker` (Cloud Run, Pub/Sub push) downloads the
audio from Meta's Media API, transcodes OGG/OPUS → 16 kHz WAV, runs Google
Cloud Speech-to-Text v2 (`chirp_2`, `pt-BR`), redacts PII via Cloud DLP,
retrieves humanitarian context with a small RAG index, asks Vertex AI Gemini
for a structured trauma-informed reply, synthesises an OGG/OPUS voice note
via Cloud Text-to-Speech (`pt-BR-Chirp3-HD`), and posts it back to the user as
a native WhatsApp voice note. Crisis-flagged conversations are published to a
`human-handoff` topic.

Architecture, data-flow and sequence diagrams live in
[`docs/architecture.md`](docs/architecture.md).

## Website mockup (no backend)

To preview how the conversation would look on a support website (voice + text,
scripted scenarios only):

```bash
cd demo
python -m http.server 8765
# open http://localhost:8765
```

See [`demo/README.md`](demo/README.md) for scenario details. Toggle **PT / EN** in the demo header for English.

## Quick start (local simulation)

The fastest feedback loop runs the full pipeline against a sample OGG file
**without** any WhatsApp account.

```bash
python -m venv .venv
. .venv/Scripts/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"

cp .env.example .env              # then fill in GCP_PROJECT at minimum
gcloud auth application-default login
gcloud config set project $(grep ^GCP_PROJECT= .env | cut -d= -f2)

# Embed the seed RAG corpus once
python scripts/build_rag_index.py

# Drop a 16 kHz mono OGG/OPUS file at tests/fixtures/sample_ptbr.ogg
python scripts/local_simulate.py tests/fixtures/sample_ptbr.ogg
```

The script prints the transcript, the redacted version, the retrieved RAG
snippets and the Gemini JSON, and writes the synthesised reply to
`out/reply.ogg`.

## Run the services locally

```bash
# Terminal 1 - webhook
uvicorn trauma_assessment.webhook.main:app --port 8080 --reload

# Terminal 2 - worker (receives Pub/Sub push)
uvicorn trauma_assessment.worker.main:app --port 8081 --reload
```

Expose port 8080 via `ngrok http 8080` and register the URL as your Meta
webhook callback. See [`docs/architecture.md`](docs/architecture.md) for the
end-to-end live setup.

## Deploy to GCP (southamerica-east1)

One-time bootstrap (enables APIs, creates topics, bucket, service accounts):

```bash
bash infra/bootstrap.sh
```

Deploy the services:

```bash
bash infra/deploy_webhook.sh
bash infra/deploy_worker.sh
```

Then in the Meta App dashboard set the webhook URL to the `wa-webhook` Cloud
Run URL and the verify token to whatever you stored in Secret Manager.

## Tests

```bash
pytest
```

## Repository layout

See the top-level files; full file-by-file rationale is in
[`docs/architecture.md`](docs/architecture.md).

## Compliance, ethics and limits

This MVP is a reference implementation, not a production system. It must not
be exposed to real victims without:

- Meta Business Verification (the "blue tick" path).
- Brazilian legal review under the LGPD ([`docs/lgpd_compliance.md`](docs/lgpd_compliance.md)),
  including DPIA and DPO appointment.
- Trauma-informed clinical sign-off on the system prompt and crisis
  escalation flow ([`docs/trauma_informed_design.md`](docs/trauma_informed_design.md)).
- A staffed `human-handoff` operator queue. The MVP only emits the events.

The bot must **never** present itself as a human and must never give medical
or legal directives. It is a routing and resourcing tool that points users to
verified human services (Ligue 180, Disque 100, local shelters).

## License

Apache-2.0
