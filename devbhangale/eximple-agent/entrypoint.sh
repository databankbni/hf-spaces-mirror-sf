#!/bin/bash
set -e

# If GCP service credentials are provided as an environment variable, write them to /tmp/gcp.json at runtime
if [ -n "$GCP_CREDENTIALS_JSON" ]; then
    echo "$GCP_CREDENTIALS_JSON" > /tmp/gcp.json
    export GOOGLE_APPLICATION_CREDENTIALS=/tmp/gcp.json
    echo "[ENTRYPOINT] GCP service account credentials written to /tmp/gcp.json"
fi

# Execute the main container CMD (supervisord)
exec "$@"
