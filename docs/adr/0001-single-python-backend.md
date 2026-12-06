# 1. One Python FastAPI backend

Status: accepted (2026-12-06)

The proposal had a Node.js gateway in front of a Python AI service. Every intelligent part (parsers, models, agent, voice pipeline) is Python, so the gateway added a second language and a network hop without adding a function. One FastAPI app serves the REST API, the voice endpoint and the WhatsApp webhook.
