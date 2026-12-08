#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Deploy Showscalendar to Google Cloud (Cloud Run + Cloud Scheduler).
#
# Prerequisites (one time):
#   gcloud auth login
#   gcloud config set project YOUR_PROJECT_ID
#   gcloud services enable run.googleapis.com cloudscheduler.googleapis.com \
#                           artifactregistry.googleapis.com cloudbuild.googleapis.com
#
# Usage:
#   PROJECT_ID=my-project ADMIN_TOKEN=some-secret ./deploy/gcloud.sh
#
# Cloud Scheduler then POSTs /admin/refresh every 10 minutes, which runs all
# scrapers and keeps the calendar feeds fresh.
# ---------------------------------------------------------------------------
set -euo pipefail

PROJECT_ID="${PROJECT_ID:?set PROJECT_ID}"
REGION="${REGION:-southamerica-east1}"          # São Paulo
SERVICE="${SERVICE:-showscalendar}"
ADMIN_TOKEN="${ADMIN_TOKEN:?set ADMIN_TOKEN — the value Cloud Scheduler sends as X-Admin-Token}"
IMAGE="${REGION}-docker.pkg.dev/${PROJECT_ID}/showscalendar/app"

echo ">> Building and pushing image ${IMAGE}"
gcloud builds submit --tag "${IMAGE}" .

echo ">> Deploying Cloud Run service '${SERVICE}'"
# NOTE (in progress): SQLite on Cloud Run is ephemeral. For a persistent
# database, create a GCS bucket and uncomment the volume lines below:
#   gcloud storage buckets create gs://showscalendar-data --location=${REGION}
gcloud run deploy "${SERVICE}" \
  --image "${IMAGE}" \
  --region "${REGION}" \
  --platform managed \
  --allow-unauthenticated \
  --memory 512Mi \
  --cpu 1 \
  --max-instances 2 \
  --set-env-vars "ADMIN_TOKEN=${ADMIN_TOKEN},DB_PATH=/data/shows.db,MUSICBRAINZ_USER_AGENT=showscalendar/0.1 (personal calendar project)" \
  # --add-volume name=showdata,type=cloud-storage,bucket=showscalendar-data \
  # --add-volume-mount volume=showdata,mount-path=/data

URL="$(gcloud run services describe "${SERVICE}" --region "${REGION}" --format='value(status.url)')"
echo ">> Service URL: ${URL}"

echo ">> Creating Cloud Scheduler job 'showscalendar-refresh' (every 10 minutes)"
# The service is public, but /admin/refresh still requires the ADMIN_TOKEN
# header, so only the scheduler can trigger scrapes.
if gcloud scheduler jobs create http showscalendar-refresh \
  --location "${REGION}" \
  --schedule "*/10 * * * *" \
  --time-zone "America/Sao_Paulo" \
  --uri "${URL}/admin/refresh" \
  --http-method POST \
  --headers "X-Admin-Token=${ADMIN_TOKEN}"; then
  echo ">> Scheduler job created."
else
  echo ">> Job may already exist — updating instead."
  gcloud scheduler jobs update http showscalendar-refresh \
    --location "${REGION}" \
    --schedule "*/10 * * * *" \
    --time-zone "America/Sao_Paulo" \
    --uri "${URL}/admin/refresh" \
    --http-method POST \
    --headers "X-Admin-Token=${ADMIN_TOKEN}"
fi

echo ""
echo "✅ Done."
echo "   Portal:  ${URL}"
echo "   All feed: ${URL}/calendar.ics"
echo "   Korean:   ${URL}/calendar.ics?origin=korea"
echo "   Then subscribe those URLs in Google Calendar / Apple Calendar."
