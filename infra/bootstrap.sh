#!/usr/bin/env bash
# One-time GCP bootstrap for the trauma_assessment MVP.
#
# Idempotent: re-runs are safe; existing resources are left alone. Requires
# `gcloud` authenticated as a user with Owner or equivalent IAM on the project.
#
# Variables (override via env or arguments):
#   GCP_PROJECT             - target project id (required)
#   GCP_REGION              - default: southamerica-east1 (LGPD residency)
#   PUBSUB_INBOUND_TOPIC    - default: wa-inbound
#   PUBSUB_HANDOFF_TOPIC    - default: human-handoff
#   GCS_SCRATCH_BUCKET      - default: ${GCP_PROJECT}-wa-scratch
#
# Reads the WhatsApp secrets from stdin via `gcloud secrets create --data-file=-`
# when --secrets is passed; otherwise just prints the commands you should run.

set -euo pipefail

GCP_PROJECT="${GCP_PROJECT:?set GCP_PROJECT in your env or .env}"
GCP_REGION="${GCP_REGION:-southamerica-east1}"
PUBSUB_INBOUND_TOPIC="${PUBSUB_INBOUND_TOPIC:-wa-inbound}"
PUBSUB_HANDOFF_TOPIC="${PUBSUB_HANDOFF_TOPIC:-human-handoff}"
GCS_SCRATCH_BUCKET="${GCS_SCRATCH_BUCKET:-${GCP_PROJECT}-wa-scratch}"

WEBHOOK_SA="wa-webhook-sa"
WORKER_SA="wa-worker-sa"

echo "==> Project: ${GCP_PROJECT}"
echo "==> Region:  ${GCP_REGION}"

gcloud config set project "${GCP_PROJECT}" >/dev/null

echo "==> Enabling APIs"
gcloud services enable \
  run.googleapis.com \
  pubsub.googleapis.com \
  speech.googleapis.com \
  texttospeech.googleapis.com \
  aiplatform.googleapis.com \
  dlp.googleapis.com \
  firestore.googleapis.com \
  storage.googleapis.com \
  secretmanager.googleapis.com \
  artifactregistry.googleapis.com \
  cloudbuild.googleapis.com

echo "==> Creating Pub/Sub topics (if missing)"
for topic in "${PUBSUB_INBOUND_TOPIC}" "${PUBSUB_HANDOFF_TOPIC}"; do
  if ! gcloud pubsub topics describe "${topic}" >/dev/null 2>&1; then
    gcloud pubsub topics create "${topic}"
  else
    echo "    topic ${topic} already exists"
  fi
done

echo "==> Creating GCS scratch bucket (1-day lifecycle) in ${GCP_REGION}"
if ! gcloud storage buckets describe "gs://${GCS_SCRATCH_BUCKET}" >/dev/null 2>&1; then
  gcloud storage buckets create "gs://${GCS_SCRATCH_BUCKET}" \
    --location="${GCP_REGION}" \
    --uniform-bucket-level-access \
    --public-access-prevention
fi
LIFECYCLE_TMP=$(mktemp)
cat >"${LIFECYCLE_TMP}" <<'JSON'
{
  "rule": [
    { "action": {"type": "Delete"}, "condition": {"age": 1} }
  ]
}
JSON
gcloud storage buckets update "gs://${GCS_SCRATCH_BUCKET}" --lifecycle-file="${LIFECYCLE_TMP}"
rm -f "${LIFECYCLE_TMP}"

echo "==> Creating service accounts"
for sa in "${WEBHOOK_SA}" "${WORKER_SA}"; do
  if ! gcloud iam service-accounts describe "${sa}@${GCP_PROJECT}.iam.gserviceaccount.com" >/dev/null 2>&1; then
    gcloud iam service-accounts create "${sa}"
  fi
done

WEBHOOK_SA_EMAIL="${WEBHOOK_SA}@${GCP_PROJECT}.iam.gserviceaccount.com"
WORKER_SA_EMAIL="${WORKER_SA}@${GCP_PROJECT}.iam.gserviceaccount.com"

echo "==> IAM bindings for webhook SA"
gcloud projects add-iam-policy-binding "${GCP_PROJECT}" \
  --member="serviceAccount:${WEBHOOK_SA_EMAIL}" --role="roles/pubsub.publisher" --quiet

gcloud projects add-iam-policy-binding "${GCP_PROJECT}" \
  --member="serviceAccount:${WEBHOOK_SA_EMAIL}" --role="roles/secretmanager.secretAccessor" --quiet

echo "==> IAM bindings for worker SA"
for role in \
  roles/pubsub.publisher \
  roles/pubsub.subscriber \
  roles/datastore.user \
  roles/storage.objectAdmin \
  roles/aiplatform.user \
  roles/dlp.user \
  roles/speech.client \
  roles/secretmanager.secretAccessor; do
  gcloud projects add-iam-policy-binding "${GCP_PROJECT}" \
    --member="serviceAccount:${WORKER_SA_EMAIL}" --role="${role}" --quiet
done

echo "==> Secret stubs (create empty if missing; populate manually)"
for secret in WA_VERIFY_TOKEN WA_APP_SECRET WA_ACCESS_TOKEN; do
  if ! gcloud secrets describe "${secret}" >/dev/null 2>&1; then
    echo "PLACEHOLDER_${secret}" | gcloud secrets create "${secret}" \
      --replication-policy=user-managed \
      --locations="${GCP_REGION}" \
      --data-file=-
    echo "    created ${secret} with placeholder; update it with:"
    echo "      printf '%s' '<real value>' | gcloud secrets versions add ${secret} --data-file=-"
  fi
done

echo "==> Firestore (Native mode) database (skip if it already exists)"
if ! gcloud firestore databases describe --database='(default)' >/dev/null 2>&1; then
  gcloud firestore databases create --location="${GCP_REGION}" --type=firestore-native
fi

echo "==> Enabling TTL on expires_at fields"
for collection in conversations turns processed_messages; do
  gcloud firestore fields ttls update expires_at \
    --collection-group="${collection}" --enable-ttl --quiet || true
done

echo
echo "Bootstrap complete."
echo "Next: bash infra/deploy_webhook.sh && bash infra/deploy_worker.sh"
