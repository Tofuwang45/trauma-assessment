#!/usr/bin/env bash
# Build and deploy the wa-webhook Cloud Run service.
#
# Public, no-auth (Meta does the auth via signed HMAC headers); minimum CPU
# always-on=0 with concurrency=80 - the webhook is purely I/O bound.

set -euo pipefail

GCP_PROJECT="${GCP_PROJECT:?set GCP_PROJECT}"
GCP_REGION="${GCP_REGION:-southamerica-east1}"
PUBSUB_INBOUND_TOPIC="${PUBSUB_INBOUND_TOPIC:-wa-inbound}"
SERVICE="wa-webhook"
SA_EMAIL="wa-webhook-sa@${GCP_PROJECT}.iam.gserviceaccount.com"
IMAGE="${GCP_REGION}-docker.pkg.dev/${GCP_PROJECT}/cloud-run-source-deploy/${SERVICE}"
REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"

echo "==> Building image with Cloud Build: ${IMAGE}"
gcloud builds submit "${REPO_ROOT}" \
  --tag="${IMAGE}" \
  --project="${GCP_PROJECT}" \
  --substitutions=_DOCKERFILE=infra/Dockerfile.webhook \
  --config=- <<'YAML'
steps:
  - name: gcr.io/cloud-builders/docker
    args:
      - build
      - "-f"
      - "infra/Dockerfile.webhook"
      - "-t"
      - "$_IMAGE"
      - "."
  - name: gcr.io/cloud-builders/docker
    args: ["push", "$_IMAGE"]
substitutions:
  _IMAGE: ""
images: ["$_IMAGE"]
YAML

echo "==> Deploying Cloud Run service ${SERVICE}"
gcloud run deploy "${SERVICE}" \
  --image="${IMAGE}" \
  --region="${GCP_REGION}" \
  --project="${GCP_PROJECT}" \
  --service-account="${SA_EMAIL}" \
  --allow-unauthenticated \
  --memory=512Mi \
  --cpu=1 \
  --concurrency=80 \
  --min-instances=0 \
  --max-instances=10 \
  --timeout=10s \
  --set-env-vars="GCP_PROJECT=${GCP_PROJECT},GCP_REGION=${GCP_REGION},PUBSUB_INBOUND_TOPIC=${PUBSUB_INBOUND_TOPIC},USE_ENV_SECRETS_ONLY=false" \
  --set-secrets="WA_VERIFY_TOKEN=WA_VERIFY_TOKEN:latest,WA_APP_SECRET=WA_APP_SECRET:latest"

URL=$(gcloud run services describe "${SERVICE}" --region="${GCP_REGION}" --project="${GCP_PROJECT}" --format='value(status.url)')
echo
echo "Webhook URL: ${URL}/webhook"
echo "Configure this URL plus the WA_VERIFY_TOKEN in the Meta App dashboard."
