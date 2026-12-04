from concurrent.futures import ThreadPoolExecutor
import json
from threading import Lock
from uuid import uuid4

from fastapi import FastAPI
from fastapi.responses import JSONResponse, RedirectResponse, StreamingResponse

from . import classification, extraction, report, suggestion
from .adapters.gateway import GatewayHTTPClient
from .schemas import Classification, OrderData, PeriodInput, TicketInput

app = FastAPI(title="Helpdesk")
gateway = GatewayHTTPClient()
report_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="topic-report")
report_jobs: dict[str, dict] = {}
report_lock = Lock()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/tickets/classification")
def classify_ticket(ticket: TicketInput) -> Classification:
    return classification.classify(ticket, gateway)


@app.post("/tickets/reply-suggestion")
def suggest_reply(ticket: TicketInput):
    def events():
        try:
            for event, data in gateway.stream("reply-suggestion", "suggest", ticket.text):
                if event == "chunk":
                    yield f"data: {json.dumps({'chunk': data['chunk']}, ensure_ascii=False)}\n\n"
                elif event == "error":
                    message = "A geração foi interrompida"
                    payload = json.dumps({"ticket_id": ticket.ticket_id, "message": message}, ensure_ascii=False)
                    yield f"event: error\ndata: {payload}\n\n"
                    return
                elif event == "end":
                    yield f"event: end\ndata: {json.dumps({'ticket_id': ticket.ticket_id}, ensure_ascii=False)}\n\n"
                    return
        except Exception:
            payload = json.dumps({"ticket_id": ticket.ticket_id, "message": "A geração foi interrompida"}, ensure_ascii=False)
            yield f"event: error\ndata: {payload}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/tickets/extraction")
def extract_order_data(ticket: TicketInput) -> OrderData:
    return extraction.extract(ticket, gateway)


@app.post("/reports/topics")
def topics_report(period: PeriodInput):
    job_id = uuid4().hex
    with report_lock:
        report_jobs[job_id] = {"state": "pending"}
    report_executor.submit(run_report, job_id, period)
    return JSONResponse(
        {"job_id": job_id, "state": "pending"}, status_code=202,
        headers={"Location": f"/reports/topics/status/{job_id}", "Retry-After": "1"},
    )


def run_report(job_id: str, period: PeriodInput) -> None:
    with report_lock:
        report_jobs[job_id]["state"] = "running"
    try:
        result = report.topics(period, gateway)
        with report_lock:
            report_jobs[job_id].update(state="done", result=result.model_dump(mode="json"))
    except Exception as error:
        with report_lock:
            report_jobs[job_id].update(state="failed", reason=f"{type(error).__name__}: {error}")


@app.get("/reports/topics/status/{job_id}")
def report_status(job_id: str):
    with report_lock:
        job = report_jobs.get(job_id)
        if job is None:
            return JSONResponse({"state": "failed", "reason": "Relatório não encontrado"}, status_code=404)
        if job["state"] == "done":
            return RedirectResponse(f"/reports/topics/{job_id}", status_code=303)
        if job["state"] == "failed":
            return {"state": "failed", "reason": job["reason"]}
        return {"state": job["state"]}


@app.get("/reports/topics/{job_id}")
def report_result(job_id: str):
    with report_lock:
        job = report_jobs.get(job_id)
        if job is None or job["state"] != "done":
            return JSONResponse({"detail": "Relatório ainda não está disponível"}, status_code=404)
        return job["result"]
