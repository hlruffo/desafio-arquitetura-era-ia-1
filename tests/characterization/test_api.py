"""Characterization tests for the running helpdesk API.

With compose running, execute from the repository root:
    python -m unittest discover -s tests/characterization -v
"""

import json
import os
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen


BASE_URL = os.environ.get("HELPDESK_BASE_URL", "http://localhost:8000").rstrip("/")
TICKET_ID = "TK-CHAR-002"

EXPECTED_SUGGESTION = """Olá! Lamento muito que o produto tenha apresentado problema.

A coleta do produto é agendada por nossa conta, sem custo para você.

Enquanto isso, evite novas tentativas de uso para não agravar o problema.

Para agilizar, peço que envie uma foto ou um vídeo curto mostrando o problema.

Com as imagens, a análise técnica é concluída em até três dias úteis.

Confirmado o defeito, você escolhe entre a troca por um novo ou o reembolso.

Reforçando o ponto 1: a coleta do produto é agendada por nossa conta, sem custo para você.

Reforçando o ponto 2: enquanto isso, evite novas tentativas de uso para não agravar o problema.

Reforçando o ponto 3: para agilizar, peço que envie uma foto ou um vídeo curto mostrando o problema.

Reforçando o ponto 4: com as imagens, a análise técnica é concluída em até três dias úteis.

Reforçando o ponto 5: confirmado o defeito, você escolhe entre a troca por um novo ou o reembolso.

Reforçando o ponto 1: a coleta do produto é agendada por nossa conta, sem custo para você.

Reforçando o ponto 2: enquanto isso, evite novas tentativas de uso para não agravar o problema.

Reforçando o ponto 3: para agilizar, peço que envie uma foto ou um vídeo curto mostrando o problema.

Reforçando o ponto 4: com as imagens, a análise técnica é concluída em até três dias úteis.

Reforçando o ponto 5: confirmado o defeito, você escolhe entre a troca por um novo ou o reembolso.

Reforçando o ponto 1: a coleta do produto é agendada por nossa conta, sem custo para você.

Reforçando o ponto 2: enquanto isso, evite novas tentativas de uso para não agravar o problema.

Reforçando o ponto 3: para agilizar, peço que envie uma foto ou um vídeo curto mostrando o problema.

Reforçando o ponto 4: com as imagens, a análise técnica é concluída em até três dias úteis.

Reforçando o ponto 5: confirmado o defeito, você escolhe entre a troca por um novo ou o reembolso.

Reforçando o ponto 1: a coleta do produto é agendada por nossa conta, sem custo para você.

Reforçando o ponto 2: enquanto isso, evite novas tentativas de uso para não agravar o problema.

Reforçando o ponto 3: para agilizar, peço que envie uma foto ou um vídeo curto mostrando o problema.

Reforçando o ponto 4: com as imagens, a análise técnica é concluída em até três dias úteis.

Reforçando o ponto 5: confirmado o defeito, você escolhe entre a troca por um novo ou o reembolso.

Fico à disposição para qualquer outra dúvida. Um abraço, equipe de atendimento."""


class HelpdeskCharacterizationTests(unittest.TestCase):
    def post_json(self, path, payload):
        request = Request(
            f"{BASE_URL}{path}",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            response = urlopen(request, timeout=60)
        except HTTPError as error:
            response = error
        with response:
            return response.code, json.loads(response.read().decode("utf-8"))

    def assert_invalid_ticket(self, path):
        status, body = self.post_json(
            path, {"ticket_id": TICKET_ID, "text": ""}
        )
        self.assertEqual(status, 422)
        self.assertEqual(
            body,
            {
                "detail": [
                    {
                        "type": "string_too_short",
                        "loc": ["body", "text"],
                        "msg": "String should have at least 1 character",
                        "input": "",
                        "ctx": {"min_length": 1},
                    }
                ]
            },
        )

    def test_classification_response_and_invalid_input(self):
        status, body = self.post_json(
            "/tickets/classification",
            {"ticket_id": TICKET_ID, "text": "Produto veio quebrado"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(
            body,
            {"ticket_id": TICKET_ID, "category": "product_defect", "priority": "medium"},
        )
        self.assert_invalid_ticket("/tickets/classification")

    def test_reply_suggestion_response_and_invalid_input(self):
        status, body = self.post_json(
            "/tickets/reply-suggestion",
            {"ticket_id": TICKET_ID, "text": "Produto veio quebrado"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(
            body, {"ticket_id": TICKET_ID, "suggestion": EXPECTED_SUGGESTION}
        )
        self.assert_invalid_ticket("/tickets/reply-suggestion")

    def test_extraction_response_and_invalid_input(self):
        status, body = self.post_json(
            "/tickets/extraction",
            {"ticket_id": TICKET_ID, "text": "Produto veio quebrado"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(
            body, {"ticket_id": TICKET_ID, "order_number": None, "product": None}
        )
        self.assert_invalid_ticket("/tickets/extraction")

    def test_topics_report_response_and_invalid_input(self):
        status, body = self.post_json(
            "/reports/topics", {"start": "2026-09-01", "end": "2026-09-30"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(
            body,
            {
                "start": "2026-09-01",
                "end": "2026-09-30",
                "total_tickets": 0,
                "topics": [],
            },
        )

        status, body = self.post_json(
            "/reports/topics", {"start": "2026-08-02", "end": "2026-08-01"}
        )
        self.assertEqual(status, 422)
        self.assertEqual(
            body, {"detail": "A data inicial é posterior à data final"}
        )


if __name__ == "__main__":
    unittest.main()
