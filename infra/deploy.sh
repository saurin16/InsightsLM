#!/bin/bash
set -euo pipefail

PROJECT_ID="${1:?Usage: ./infra/deploy.sh PROJECT_ID}"
REGION="${REGION:-us-central1}"
BACKEND_SERVICE="${BACKEND_SERVICE:-insightslm-backend}"
FRONTEND_SERVICE="${FRONTEND_SERVICE:-insightslm-frontend}"
GCS_BUCKET="${GCS_BUCKET:-insightslm-docs-${PROJECT_ID}}"

echo "=== Enabling APIs ==="
gcloud services enable \
  aiplatform.googleapis.com \
  speech.googleapis.com \
  texttospeech.googleapis.com \
  storage.googleapis.com \
  firestore.googleapis.com \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  secretmanager.googleapis.com \
  firebase.googleapis.com \
  --project="${PROJECT_ID}"

echo "=== Creating GCS bucket ==="
gsutil mb -p "${PROJECT_ID}" -l "${REGION}" "gs://${GCS_BUCKET}" || true

echo "=== Running Cloud Build deployment ==="
gcloud builds submit . \
  --config=infra/cloudbuild.yaml \
  --substitutions=_REGION="${REGION}",_BACKEND_SERVICE="${BACKEND_SERVICE}",_FRONTEND_SERVICE="${FRONTEND_SERVICE}",_GCS_BUCKET="${GCS_BUCKET}" \
  --project="${PROJECT_ID}"

echo "=== Done ==="
echo "Backend:  $(gcloud run services describe "${BACKEND_SERVICE}" --region="${REGION}" --format='value(status.url)' --project="${PROJECT_ID}")"
echo "Frontend: $(gcloud run services describe "${FRONTEND_SERVICE}" --region="${REGION}" --format='value(status.url)' --project="${PROJECT_ID}")"

