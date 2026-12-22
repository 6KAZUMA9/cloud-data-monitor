"""Read-only FastAPI dashboard for the lab experiment. Run on loopback only."""
import csv, json
from pathlib import Path
from fastapi import FastAPI, Query
from fastapi.responses import FileResponse
from experiment import DATA
app=FastAPI(title="Контроль доступности данных", version="0.1.0")
@app.get("/")
def index():
    return FileResponse(Path(__file__).with_name("index.html"))
@app.get("/api/summary")
def summary():
    return json.loads((DATA/"summary.json").read_text(encoding="utf-8"))
@app.get("/api/checks")
def checks(service: str|None=None, status: str|None=None, limit: int=Query(90,ge=1,le=500)):
    with (DATA/"checks.csv").open(encoding="utf-8",newline="") as f:
        rows=list(csv.DictReader(f))
    return [r for r in reversed(rows) if (not service or r["service"]==service)
            and (not status or r["status"]==status)][:limit]
