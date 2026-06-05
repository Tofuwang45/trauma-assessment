# Architecture

## System diagram

```mermaid
flowchart LR
    User["WhatsApp user<br/>voice memo OGG/OPUS"] --> Meta["Meta WhatsApp Cloud API"]
    Meta -->|webhook POST| Webhook["Cloud Run: wa-webhook<br/>FastAPI"]
    Webhook -->|verify HMAC<br/>publish<br/>return 200| Inbound[("Pub/Sub<br/>wa-inbound")]
    Inbound -->|push OIDC| Worker["Cloud Run: wa-worker<br/>FastAPI"]
    Worker -->|GET media url<br/>GET bytes<br/>POST media<br/>POST messages| Meta
    Worker --> GCS[("GCS scratch bucket<br/>1-day lifecycle")]
    Worker --> STT["Speech-to-Text v2<br/>chirp_2 pt-BR"]
    Worker --> DLP["Cloud DLP<br/>deidentifyContent"]
    Worker --> Embed["Vertex AI<br/>text-embedding-005"]
    Worker --> Gemini["Vertex AI Gemini<br/>structured JSON"]
    Worker --> TTS["Cloud TTS<br/>pt-BR-Chirp3-HD<br/>OGG_OPUS"]
    Worker --> Firestore[("Firestore<br/>conversations<br/>processed_messages")]
    Worker -->|escalate| Handoff[("Pub/Sub<br/>human-handoff")]
    Secrets["Secret Manager<br/>WA_VERIFY_TOKEN<br/>WA_APP_SECRET<br/>WA_ACCESS_TOKEN"] -.-> Webhook
    Secrets -.-> Worker
```

All resources are pinned to `southamerica-east1` so that voice and transcript
data stay inside Brazil (Vertex AI Gemini and embedding currently default to
`us-central1`; see "Data residency" below for the trade-off).

## Sequence — happy path

```mermaid
sequenceDiagram
    autonumber
    participant U as User WhatsApp
    participant M as Meta Cloud API
    participant W as wa-webhook
    participant Q as Pub/Sub wa-inbound
    participant K as wa-worker
    participant S as Speech-to-Text v2
    participant R as RAG (in-process)
    participant G as Gemini (Vertex)
    participant D as Cloud DLP
    participant T as Cloud TTS
    participant F as Firestore

    U->>M: voice memo
    M->>W: POST /webhook + HMAC
    W->>W: verify signature
    W->>Q: publish payload
    W-->>M: 200 OK (<1s)
    Q->>K: push OIDC
    K->>F: mark_processed_if_new
    K->>M: GET /<MEDIA_ID>
    M-->>K: temp URL (5min TTL)
    K->>M: GET <url> (Bearer)
    M-->>K: OGG/OPUS bytes
    K->>K: ffmpeg -> 16kHz mono WAV
    K->>S: recognize(wav, pt-BR, chirp_2)
    S-->>K: transcript + confidence
    alt confidence < 0.6
        K->>K: hard-coded safe reply
    else
        K->>R: top-k passages
        K->>G: structured generate
        G-->>K: reply_text, crisis_level, needs_handoff, redacted_summary
    end
    K->>D: deidentifyContent(redacted_summary)
    K->>F: append_turn(redacted_summary only)
    K->>T: synthesize(reply_text, pt-BR-Chirp3-HD)
    T-->>K: OGG/OPUS bytes
    K->>M: POST /<PHONE>/media (audio/ogg)
    M-->>K: outbound media_id
    K->>M: POST /<PHONE>/messages (voice=true)
    K-->>Q: ack 204
    M->>U: voice note
```

## Sequence — escalation

```mermaid
sequenceDiagram
    autonumber
    participant K as wa-worker
    participant G as Gemini
    participant K2 as handoff helper
    participant H as Pub/Sub human-handoff
    participant Ops as Operator UI (external)

    G-->>K: crisis_level=acute / needs_handoff=true
    K->>K2: augment_reply_text (adds 190/192 or 180/100)
    K->>H: publish HandoffEvent (hashed user id, redacted summary)
    H->>Ops: push to operator queue (out of scope of MVP)
    K->>K: continue normal reply (TTS + send)
```

## Why two services

The WhatsApp Cloud API enforces ~10 s for a webhook ACK. The STT + LLM + TTS
pipeline routinely takes 5-20 s on cold paths. Combining them in one Cloud
Run service risks missing the ACK, which triggers Meta's exponential backoff
retries for up to seven days and causes the user to receive duplicate
replies.

Splitting into `wa-webhook` (verify + publish + return 200) and `wa-worker`
(everything else, via Pub/Sub push) makes the latency contract explicit:

| Service     | Required latency        | Mechanism                  |
| ----------- | ----------------------- | -------------------------- |
| wa-webhook  | < 1 s (well under 10 s) | sync HMAC + Pub/Sub publish |
| wa-worker   | up to 600 s (ack deadline) | async, Pub/Sub at-least-once |

## Idempotency

Both Meta retries and Pub/Sub at-least-once delivery mean the worker can see
the same WhatsApp message id more than once. We claim it once on the way in:

- `processed_messages/{wa_message_id}` document created atomically with
  `doc.create()`. Subsequent attempts raise `AlreadyExists` and the worker
  short-circuits with `skipped_reason="duplicate"`.

## Data residency

LGPD does not forbid international transfers of sensitive data, but it
imposes stringent requirements when it happens, and a DPIA must justify the
transfer. To keep the legal footprint minimal we keep:

- WhatsApp media + transcript processing in `southamerica-east1`
  (Cloud Run, Cloud Storage, Firestore, Pub/Sub, Speech-to-Text v2).
- Cloud DLP in `southamerica-east1`.
- TTS is multi-regional but the request is initiated from sa-east-1.

Vertex AI Gemini and `text-embedding-005` are not yet generally available
in `southamerica-east1`. We default to `us-central1` and call this out in
the DPIA (`docs/lgpd_compliance.md`). The only data crossing the border is
the **redacted text transcript** plus the **trauma-informed RAG context**;
the raw audio bytes and any pre-redaction transcript never leave Brazil.

If the operating NGO requires zero cross-border transfer, swap Gemini for
`gemini-1.5` in `southamerica-east1` once it is announced, or self-host an
open-weights model on Cloud Run GPU in sa-east-1 (substantially more cost).

## File-by-file map

| Path                                        | Responsibility                                       |
| ------------------------------------------- | ---------------------------------------------------- |
| `src/trauma_assessment/config.py`           | Settings, Secret Manager fallback                    |
| `src/trauma_assessment/webhook/main.py`     | FastAPI entrypoint for Meta webhooks                 |
| `src/trauma_assessment/webhook/verify.py`   | HMAC-SHA256 + subscribe-challenge verification       |
| `src/trauma_assessment/webhook/publisher.py`| Publishes to `wa-inbound`                            |
| `src/trauma_assessment/worker/main.py`      | FastAPI entrypoint for Pub/Sub push                  |
| `src/trauma_assessment/worker/pipeline.py`  | The 11-step orchestrator                             |
| `src/trauma_assessment/worker/whatsapp.py`  | Async client for Media GET / Media POST / send       |
| `src/trauma_assessment/worker/audio.py`     | ffmpeg transcoders                                   |
| `src/trauma_assessment/worker/stt.py`       | Speech-to-Text v2 (chirp_2 pt-BR)                    |
| `src/trauma_assessment/worker/rag.py`       | Embedding + flat-file cosine retrieval               |
| `src/trauma_assessment/worker/prompts.py`   | Trauma-informed system prompt                        |
| `src/trauma_assessment/worker/llm.py`       | Vertex AI Gemini wrapper, schema-validated reply     |
| `src/trauma_assessment/worker/pii.py`       | Cloud DLP redaction + regex fallback                 |
| `src/trauma_assessment/worker/handoff.py`   | Escalation publisher + reply augmentation            |
| `src/trauma_assessment/worker/tts.py`       | Cloud TTS pt-BR-Chirp3-HD -> OGG/OPUS                |
| `src/trauma_assessment/storage/firestore_repo.py` | Idempotency + redacted turn log              |
| `src/trauma_assessment/storage/gcs.py`      | 1-day scratch audio uploader                         |
| `rag_corpus/*.md`                           | Seed retrieval corpus (Ligue 180, Disque 100, ...)   |
| `scripts/build_rag_index.py`                | Embeds the corpus into `vectors.json`                |
| `scripts/local_simulate.py`                 | End-to-end run from a local OGG file, no Meta        |
| `scripts/seed_firestore.py`                 | gcloud TTL enablement helper                         |
| `infra/bootstrap.sh`                        | One-time GCP setup                                   |
| `infra/Dockerfile.webhook`                  | Image for wa-webhook                                 |
| `infra/Dockerfile.worker`                   | Image for wa-worker (ffmpeg included)                |
| `infra/deploy_webhook.sh` / `deploy_worker.sh` | Cloud Run deploy + Pub/Sub wiring               |

## Going live: end-to-end checklist

1. `cp .env.example .env` and fill in `GCP_PROJECT`, `WA_PHONE_NUMBER_ID`,
   `WA_GRAPH_VERSION`.
2. `gcloud auth login` + `gcloud auth application-default login`.
3. `bash infra/bootstrap.sh` (creates topics, bucket, SAs, secret stubs,
   Firestore DB, TTL fields).
4. Populate the three real secrets:
   ```bash
   printf '%s' '<your verify token>' | gcloud secrets versions add WA_VERIFY_TOKEN --data-file=-
   printf '%s' '<your app secret>'   | gcloud secrets versions add WA_APP_SECRET   --data-file=-
   printf '%s' '<permanent token>'   | gcloud secrets versions add WA_ACCESS_TOKEN --data-file=-
   ```
5. `python scripts/build_rag_index.py` (writes `vectors.json` at repo root;
   committed nowhere but copied into the worker image at build time).
6. `bash infra/deploy_webhook.sh`
7. `bash infra/deploy_worker.sh`
8. In the Meta App dashboard, configure the webhook callback URL printed by
   `deploy_webhook.sh` and use the same verify token you stored in Secret
   Manager.
9. Subscribe the WhatsApp Business Account to the `messages` field.
10. Optional: emit a sample voice memo from a test number, then check
    `gcloud logging read` for `wa-worker` to confirm the pipeline closed the
    loop.
