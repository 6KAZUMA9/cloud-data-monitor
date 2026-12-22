"""Reproducible laboratory HTTP availability experiment; no external calls."""
from collections import Counter
import csv, hashlib, http.client, json, math, socket, statistics, threading, time
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from dataclasses import dataclass, asdict

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
CONTENT = (b"DATA-ECOLOGY-CONTROL\n" * 3277)[:65536]
assert len(CONTENT) == 65536
EXPECTED = hashlib.sha256(CONTENT).hexdigest()
DEADLINE = .35
TARGET_MS = 100
# All other attempts are OK; slow OK attempts use 180 ms; normal use 20 ms.
PROFILES = {
    "A": {7:"TIMEOUT", 19:"ERROR", 5:"SLOW", 15:"SLOW"},
    "B": {3:"ACCESS_DENIED", 8:"NOT_FOUND", 14:"TIMEOUT", 21:"ACCESS_DENIED", 27:"NOT_FOUND",
          **{n:"SLOW" for n in [2,6,9,12,16,20,23,26,29]}},
    "C": {11:"INTEGRITY_ERROR", 18:"INTEGRITY_ERROR", 25:"ERROR",
          4:"SLOW", 24:"SLOW", 30:"SLOW"},
}
class Fixture(BaseHTTPRequestHandler):
    def log_message(self, *args): pass
    def do_GET(self):
        try:
            _, service, attempt = self.path.split("/")
            scenario = PROFILES[service].get(int(attempt), "OK")
        except (ValueError, KeyError):
            self.send_error(404); return
        time.sleep({"TIMEOUT": .7, "SLOW": .18}.get(scenario, .02))
        code = {"ACCESS_DENIED":403,"NOT_FOUND":404,"ERROR":503}.get(scenario,200)
        body = CONTENT if code == 200 else b""
        if scenario == "INTEGRITY_ERROR":
            body = b"X" + CONTENT[1:]
        try:
            self.send_response(code)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError): pass

@dataclass
class Check:
    service: str
    attempt: int
    checked_at: str
    status: str
    http_status: int | None
    duration_ms: float
    downloaded_bytes: int
    actual_sha256: str | None

def probe(port: int, service: str, attempt: int) -> Check:
    """Only connects to local stand; no redirects, no secrets, maximum 64 KiB."""
    now = datetime.now(timezone.utc).isoformat()
    start = time.perf_counter()
    code, size, digest, status = None, 0, None, "ERROR"
    con = http.client.HTTPConnection("127.0.0.1", port, timeout=DEADLINE)
    try:
        con.request("GET", f"/{service}/{attempt}")
        response = con.getresponse()
        code = response.status
        if code in (401,403): status = "ACCESS_DENIED"
        elif code == 404: status = "NOT_FOUND"
        elif code == 200:
            h = hashlib.sha256()
            while True:
                remain = DEADLINE - (time.perf_counter() - start)
                if remain <= 0:
                    raise TimeoutError()
                if con.sock:
                    con.sock.settimeout(remain)
                chunk = response.read(8192)
                if not chunk: break
                size += len(chunk)
                if size > len(CONTENT): raise ValueError("Body too large")
                h.update(chunk)
            if time.perf_counter() - start > DEADLINE: raise TimeoutError()
            digest = h.hexdigest()
            status = "OK" if digest == EXPECTED else "INTEGRITY_ERROR"
    except (TimeoutError, socket.timeout):
        status = "TIMEOUT"
    except (OSError, http.client.HTTPException, ValueError):
        status = "ERROR"
    finally:
        con.close()
    return Check(service,attempt,now,status,code,round((time.perf_counter()-start)*1000,2),size,digest)

def summarize(rows):
    n=len(rows)
    counts=Counter(r.status for r in rows)
    ok=counts["OK"]
    delivered=ok+counts["INTEGRITY_ERROR"]
    times=sorted(r.duration_ms for r in rows if r.status=="OK")
    timely=sum(t<=TARGET_MS for t in times)
    D=delivered/n if n else None
    C=ok/delivered if delivered else None
    Q=timely/ok if ok else None
    E=100*(.5*D + .3*C + .2*Q) if None not in (D,C,Q) else None
    return dict(n=n,counts=dict(counts),availability=100*ok/n if n else None,
                D=D,C=C,Q=Q,E=E,timely=timely,delivered=delivered,
                mean=statistics.mean(times) if times else None,
                p95=times[math.ceil(.95*ok)-1] if times else None,
                minimum=min(times) if times else None, maximum=max(times) if times else None,
                downloaded_bytes=sum(r.downloaded_bytes for r in rows))

def run():
    DATA.mkdir(exist_ok=True)
    server=ThreadingHTTPServer(("127.0.0.1",0), Fixture)
    thread=threading.Thread(target=server.serve_forever, daemon=True); thread.start()
    try:
        rows=[probe(server.server_port,s,i) for i in range(1,31) for s in PROFILES]
    finally:
        server.shutdown(); server.server_close(); thread.join()
    assert len(rows)==90
    expected_status=lambda x: "OK" if x=="SLOW" else x
    for r in rows:
        assert r.status==expected_status(PROFILES[r.service].get(r.attempt,"OK")), r
    with (DATA/"checks.csv").open("w",encoding="utf-8",newline="") as f:
        writer=csv.DictWriter(f, fieldnames=asdict(rows[0])); writer.writeheader()
        writer.writerows(map(asdict,rows))
    result={s:summarize([r for r in rows if r.service==s]) for s in PROFILES}
    payload=dict(expected_sha256=EXPECTED,bytes=len(CONTENT),deadline_ms=DEADLINE*1000,
                 target_ms=TARGET_MS,results=result,overall=summarize(rows))
    (DATA/"summary.json").write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding="utf-8")
    print(json.dumps(payload,indent=2))
if __name__=="__main__":
    run()
