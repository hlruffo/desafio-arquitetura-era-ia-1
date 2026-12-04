import os

GATEWAY_URL = os.environ.get("GATEWAY_URL", "http://gateway:8091")
GATEWAY_API_KEY = os.environ["GATEWAY_API_KEY"]
GATEWAY_TIMEOUT_SECONDS = 14.0
GATEWAY_MAX_ATTEMPTS = 1
GATEWAY_BUDGET_KEY = os.environ.get("GATEWAY_BUDGET_KEY", "budget-app")
GATEWAY_RATE_KEY = os.environ.get("GATEWAY_RATE_KEY", "rate-app")

# Logical capabilities are stable application vocabulary, not provider models.
CLASSIFICATION_CAPABILITY = "ticket-classification"
EXTRACTION_CAPABILITY = "order-extraction"
SUGGESTION_CAPABILITY = "reply-suggestion"
REPORT_CAPABILITY = "topic-report"

MAX_OUTPUT_TOKENS = 2000
TICKETS_FILE = "/data/tickets.jsonl"
TICKETS_PER_CALL = 150
