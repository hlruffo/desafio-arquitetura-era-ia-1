import json
from concurrent.futures import ThreadPoolExecutor, as_completed

from fastapi import HTTPException

from . import config, tickets
from .ports import Gateway
from .schemas import PeriodInput, Topic, TopicsReport


def topics(period: PeriodInput, gateway: Gateway) -> TopicsReport:
    if period.start > period.end:
        raise HTTPException(status_code=422, detail="A data inicial é posterior à data final")

    selected = tickets.in_period(period.start, period.end)

    # O mês inteiro não cabe numa chamada; limita concorrência para concluir o
    # relatório sem prender a requisição HTTP que o aceitou.
    batches = [selected[first:first + config.TICKETS_PER_CALL]
               for first in range(0, len(selected), config.TICKETS_PER_CALL)]

    def summarize(batch: list[dict]) -> dict:
        content = "\n".join(f"[{t['id']}] {t['text']}" for t in batch)
        return json.loads(gateway.generate(config.REPORT_CAPABILITY, "topics", content))

    totals: dict[str, dict] = {}
    with ThreadPoolExecutor(max_workers=8, thread_name_prefix="topic-batch") as executor:
        futures = {executor.submit(summarize, batch): index for index, batch in enumerate(batches)}
        answers: list[dict | None] = [None] * len(batches)
        try:
            for future in as_completed(futures):
                answers[futures[future]] = future.result()
        except Exception:
            for future in futures:
                future.cancel()
            raise
        for answer in answers:
            if answer is None:
                raise RuntimeError("A report batch completed without a result")
            for item in answer["topics"]:
                current = totals.setdefault(item["topic"], {"count": 0, "examples": []})
                current["count"] += item["count"]
                current["examples"] = (current["examples"] + item["examples"])[:3]

    items = [Topic(topic=name, **data) for name, data in totals.items()]
    items.sort(key=lambda t: (-t.count, t.topic))
    return TopicsReport(start=period.start, end=period.end, total_tickets=len(selected), topics=items)
