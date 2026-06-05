# LGPD compliance notes

This is **engineering documentation**, not legal advice. Real-world
deployment requires sign-off from a qualified Brazilian data-protection
lawyer (Encarregado de Dados / DPO).

## Why this system is "high-risk" under the LGPD

The Brazilian Lei Geral de Proteção de Dados (Law 13.709/2018) classifies
the following as **sensitive personal data** (Art. 5, II): biometric data,
data on health, sexual life, racial origin, and data of vulnerable groups
including children and adolescents.

Voice recordings of trafficking-related help-seeking inherently:

- Capture biometric voiceprints (speaker embedding is identifiable).
- Reveal data about violence, sexual exploitation, health, vulnerable
  status.

Combined with the criteria for high-risk processing published by the ANPD
(Resolução CD/ANPD 02/2022), this system meets **both** the specific
("sensitive data") and the general ("large-scale processing of vulnerable
populations") thresholds. The exemptions available to small-scale
processing agents do **not** apply.

Consequences (mandatory, not optional):

1. **DPO appointment** ("Encarregado pelo Tratamento de Dados Pessoais",
   Art. 41 LGPD). Name, contact, and CV must be published and registered
   with the ANPD.
2. **DPIA / RIPD** ("Relatório de Impacto à Proteção de Dados Pessoais",
   Art. 38). Template: see "DPIA outline" below.
3. **Incident response within 3 business days** (ANPD Resolução 15/2024).
4. **Records of processing activities** (Art. 37).
5. **Data subject rights handling** (Art. 18) — access, correction,
   anonymization, portability, deletion. Through which channel? Document
   it.

## Legal basis chosen

Voice notes from vulnerable users in crisis cannot be conditioned on a
multi-screen consent flow that they will skip while under surveillance.
The system therefore does **not** rely on Art. 11, II, "a" (consent) as the
legal basis. Instead:

- **Art. 11, II, "f" — protection of life or physical safety** of the data
  subject or a third party.
- **Art. 11, II, "c" — execution of public policies** in cases routed to
  Disque 100 / Ligue 180 / Polícia Federal, which are public-policy
  channels for tráfico de pessoas.

The DPIA must record this election explicitly, including why consent is
not feasible (Art. 11 §3).

## Data minimization, end to end

Implemented in code (citations refer to files in this repo):

| What is collected         | Where                                  | Retention                                       |
| ------------------------- | -------------------------------------- | ----------------------------------------------- |
| Raw OGG/OPUS bytes        | RAM only inside `wa-worker`            | discarded at end of request                     |
| Optional scratch copy     | `GCS_SCRATCH_BUCKET`                   | 1-day object lifecycle (`infra/bootstrap.sh`)   |
| Raw STT transcript        | RAM only                               | never written to disk                           |
| Redacted summary          | Firestore `conversations/.../turns`    | `expires_at = now + 30d` (TTL purge)            |
| User phone number         | **never stored raw** — only SHA-256    | derived in `storage/firestore_repo.hash_wa_id`  |
| Handoff event payload     | Pub/Sub `human-handoff` (transient)    | Pub/Sub default 7-day retention, override 1d    |
| Audit logs                | Cloud Audit Logs                       | per project default (configurable)              |

Code-enforced guarantees:

- `worker/pipeline.py` never logs `transcript.text` or `wav_bytes`.
- `storage/firestore_repo.append_turn` writes only `redacted_summary` plus
  metadata (crisis level, confidence, backends used). No raw transcript
  field exists in the schema.
- `worker/pii.redact` is invoked before `append_turn`; the DLP backend is
  preferred and the regex fallback is a defence-in-depth measure.
- `gcs.upload_scratch_audio` only writes if `GCS_SCRATCH_BUCKET` is set.
  Production deployments should set it to `""` once debugging is finished.

## Data residency

Pinning resources to `southamerica-east1` keeps personal-data processing
within Brazilian borders. The only exception is Vertex AI Gemini and
`text-embedding-005`, which currently default to `us-central1`. The
**only** data we send to the US region is:

- The redacted transcript (`redacted_summary` is generated **inside**
  Gemini, so a pre-redacted transcript is what goes across the wire).
- The RAG corpus passages.
- The bot's own reply.

The DPIA must document this international transfer and rely on Art. 33 LGPD
(international transfers) by either contractual safeguards (Cloud DPA) or
the protection-of-life basis again.

When Gemini becomes available in `southamerica-east1`, set
`VERTEX_LOCATION=southamerica-east1` and the transfer disappears.

## DPIA outline (Art. 38 + ANPD CD/ANPD 02/2022)

The DPIA document the partner organisation should file with the ANPD must
cover, at minimum:

1. **Identification of controller and operator** (the NGO and whichever
   GCP services they use; Google is the operator for Cloud).
2. **DPO contact** (Encarregado).
3. **Purpose** of the processing — humanitarian support and routing of
   trafficking-related help requests.
4. **Legal basis** — Art. 11 II "f" (life) and "c" (public policy).
5. **Data flow diagram** — see `docs/architecture.md`.
6. **Categories of data**:
   - Biometric (voice). Not persisted; discarded after STT.
   - Sensitive content of the message. Persisted only after PII redaction.
   - Pseudonymised user identifier (SHA-256 of WhatsApp number).
7. **International transfer assessment** — Vertex AI Gemini in us-central1
   per "Data residency" above.
8. **Retention** — 30 days for redacted conversation summaries; 7 days for
   idempotency markers; 1 day for any optional scratch audio.
9. **Risks identified**:
   - Voice biometric re-identification if audio leaks. Mitigation: audio
     never persisted; scratch bucket has 1-day TTL; access requires
     specific IAM role.
   - LLM hallucination of legal/medical advice. Mitigation:
     trauma-informed system prompt, RAG grounding, low-confidence STT
     fallback, structured JSON output, schema validation in
     `worker/llm._parse_reply`.
   - PII leakage in stored summary. Mitigation: Cloud DLP with pt-BR
     infoTypes + regex fallback; Gemini is also instructed in prompt to
     emit a redacted summary.
   - Retaliation against the data subject if account is compromised.
     Mitigation: pseudonymous storage; admin access logs.
10. **Security controls** — uniform bucket-level access, no public access
    on GCS, IAM least-privilege SAs (`wa-webhook-sa` cannot read Firestore;
    `wa-worker-sa` cannot deploy infra), HMAC verification on inbound,
    Pub/Sub OIDC on worker invocation, secrets in Secret Manager only.
11. **Data-subject rights** — channel for Art. 18 requests (email, web
    form, Ligue 180 partner). How to fulfil deletion when storage is
    pseudonymous: search by user_wa_id_hash.
12. **Periodic review** — at minimum annually and on every architectural
    change.

## Incident response

A breach involving any of the data above (biometric voice; sensitive
content) automatically meets the ANPD threshold of "relevant risk to data
subjects" and must be reported within three business days
(Resolução ANPD 15/2024, Art. 4).

Practical playbook:

1. Detect via Cloud Logging alerts on unusual access to:
   - Secret Manager secret versions
   - GCS scratch bucket reads
   - Firestore `conversations` exports
2. Revoke compromised credentials, rotate the WA access token, rotate
   `WA_APP_SECRET`.
3. Notify the DPO.
4. File ANPD notification.
5. Notify data subjects in plain pt-BR. With pseudonymised storage the
   organisation may need to publish a general notification rather than
   reach each user individually; document this in the DPIA.

## What is explicitly **not** done in the MVP

The plan deferred speaker anonymization. The MVP therefore relies on
**non-persistence** of audio (the strongest possible protection) rather
than transformed retention. If the organisation later wants to keep audio
for research, integrate VoicePAT-style speaker anonymization in front of
any persistence step — that work is a separate epic.
