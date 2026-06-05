#!/usr/bin/env bash
# Build, deploy and wire up the wa-worker Cloud Run service.
#
# The worker is NOT publicly invokable. A Pub/Sub push subscription is bound
# to the service URL with OIDC auth so only Pub/Sub can wake it up.

set -euo pipefail

GCP_PROJECT="${GCP_PROJECT:?set GCP_PROJECT}"
GCP_REGION="${GCP_REGION:-southamerica-east1}"
PUBSUB_INBOUND_TOPIC="${PUBSUB_INBOUND_TOPIC:-wa-inbound}"
PUBSUB_HANDOFF_TOPIC="${PUBSUB_HANDOFF_TOPIC:-human-handoff}"
GCS_SCRATCH_BUCKET="${GCS_SCRATCH_BUCKET:-${GCP_PROJECT}-wa-scratch}"
WA_PHONE_NUMBER_ID="${WA_PHONE_NUMBER_ID:?set WA_PHONE_NUMBER_ID}"
VERTEX_LOCATION="${VERTEX_LOCATION:-us-central1}"
SERVICE="wa-worker"
SA_EMAIL="wa-worker-sa@${GCP_PROJECT}.iam.gserviceaccount.com"
IMAGE="${GCP_REGION}-docker.pkg.dev/${GCP_PROJECT}/cloud-run-source-deploy/${SERVICE}"
SUBSCRIPTION="${SERVICE}-sub"
REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"

if [ ! -f "${REPO_ROOT}/vectors.json" ]; then
  echo "vectors.json not found at repo root; run 'python scripts/build_rag_index.py' first." >&2
  exit 1
fi

echo "==> Building image with Cloud Build"
gcloud builds submit "${REPO_ROOT}" \
  --project="${GCP_PROJECT}" \
  --config=- <<YAML
steps:
  - name: gcr.io/cloud-builders/docker
    args: ["build", "-f", "infra/Dockerfile.worker", "-t", "${IMAGE}", "."]
  - name: gcr.io/cloud-builders/docker
    args: ["push", "${IMAGE}"]
images: ["${IMAGE}"]
YAML

echo "==> Deploying Cloud Run service ${SERVICE}"
gcloud run deploy "${SERVICE}" \
  --image="${IMAGE}" \
  --region="${GCP_REGION}" \
  --project="${GCP_PROJECT}" \
  --service-account="${SA_EMAIL}" \
  --no-allow-unauthenticated \
  --memory=2Gi \
  --cpu=2 \
  --concurrency=10 \
  --min-instances=0 \
  --max-instances=5 \
  --timeout=600s \
  --set-env-vars="GCP_PROJECT=${GCP_PROJECT},GCP_REGION=${GCP_REGION},PUBSUB_INBOUND_TOPIC=${PUBSUB_INBOUND_TOPIC},PUBSUB_HANDOFF_TOPIC=${PUBSUB_HANDOFF_TOPIC},GCS_SCRATCH_BUCKET=${GCS_SCRATCH_BUCKET},WA_PHONE_NUMBER_ID=${WA_PHONE_NUMBER_ID},VERTEX_LOCATION=${VERTEX_LOCATION},USE_ENV_SECRETS_ONLY=false" \
  --set-secrets="WA_ACCESS_TOKEN=WA_ACCESS_TOKEN:latest"

URL=$(gcloud run services describe "${SERVICE}" --region="${GCP_REGION}" --project="${GCP_PROJECT}" --format='value(status.url)')

echo "==> Granting Pub/Sub the right to invoke the worker"
INVOKER_SA="service-$(gcloud projects describe ${GCP_PROJECT} --format='value(projectNumber)')@gcp-sa-pubsub.iam.gserviceaccount.com"
gcloud run services add-iam-policy-binding "${SERVICE}" \
  --region="${GCP_REGION}" \
  --member="serviceAccount:${INVOKER_SA}" \
  --role="roles/run.invoker" --quiet

echo "==> Creating / updating Pub/Sub push subscription"
if gcloud pubsub subscriptions describe "${SUBSCRIPTION}" >/dev/null 2>&1; then
  gcloud pubsub subscriptions update "${SUBSCRIPTION}" \
    --push-endpoint="${URL}/" \
    --push-auth-service-account="${SA_EMAIL}" \
    --ack-deadline=600
else
  gcloud pubsub subscriptions create "${SUBSCRIPTION}" \
    --topic="${PUBSUB_INBOUND_TOPIC}" \
    --push-endpoint="${URL}/" \
    --push-auth-service-account="${SA_EMAIL}" \
    --ack-deadline=600 \
    --message-retention-duration=1d \
    --min-retry-delay=10s \
    --max-retry-delay=600s
fi

echo
echo "Worker deployed at ${URL}; Pub/Sub subscription ${SUBSCRIPTION} -> ${URL}/"
