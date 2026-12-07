# The FinAI API for the server (built on the VM, linux/arm64 or amd64). Build context: the repo root.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app

# Core API, live voice (Pipecat + Gemini Live over WebRTC), and the light ML libraries the app uses at
# run time: the categoriser's TF-IDF model, the anomaly IsolationForest and the boosted forecasters.
COPY backend/requirements.txt backend/requirements-voice.txt backend/
RUN pip install -r backend/requirements-voice.txt numpy scikit-learn joblib xgboost lightgbm

COPY pakledger pakledger
RUN pip install ./pakledger
COPY backend backend
COPY models/README.md models/README.md

# Train the categoriser's text model on synthetic PakLedger data (deterministic, about a minute).
WORKDIR /app/backend
RUN python -m finai.cli train-categoriser

EXPOSE 8000
# Migrate, load reference data, then serve. Host networking: WebRTC voice needs the VM's UDP ports.
CMD ["sh", "-c", "python -m finai.cli init-db && exec uvicorn finai.main:app --host 127.0.0.1 --port 8000 --proxy-headers --forwarded-allow-ips=127.0.0.1"]
