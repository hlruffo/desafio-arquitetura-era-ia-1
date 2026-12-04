import os

GATEWAY_URL = os.environ.get("GATEWAY_URL", "http://gateway:8091")
GATEWAY_API_KEY = os.environ["GATEWAY_API_KEY"]
GATEWAY_TIMEOUT_SECONDS = 20.0
GATEWAY_MAX_ATTEMPTS = 2

# Logical capabilities are stable application vocabulary, not provider models.
CLASSIFICATION_CAPABILITY = "ticket-classification"
EXTRACTION_CAPABILITY = "order-extraction"
SUGGESTION_CAPABILITY = "reply-suggestion"
REPORT_CAPABILITY = "topic-report"

MAX_OUTPUT_TOKENS = 2000
TICKETS_FILE = "/data/tickets.jsonl"
TICKETS_PER_CALL = 150
