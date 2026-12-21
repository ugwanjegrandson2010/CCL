"""CCL Python SDK (stdlib)."""
import hashlib, json, os, time, threading, urllib.request, urllib.error, urllib.parse

class Ledger:
    def __init__(self, base_url, api_key, scope, subject_salt, buffer_size=10000, flush_interval=5.0):
        self.base = base_url.rstrip("/")
        self.key = api_key
        self.scope = scope
        self.salt = subject_salt
        self.buf = []
        self.buffer_size = buffer_size
        self.flush_interval = flush_interval
        self._lock = threading.Lock()
        self._stop = False
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def hash_subject(self, raw):
        return hashlib.sha256((self.salt + ":" + raw).encode()).hexdigest()[:32]

    def emit(self, kind, attrs=None, ma=None, subject_raw=None, seq=None, trace=None, emitter_id="python-sdk", emitter_version="0.1"):
        import uuid
        subj = self.hash_subject(subject_raw) if subject_raw else None
        if subj is None:
            # placeholder pseudonymous subject; caller should pass subject_raw
            subj = hashlib.sha256((self.salt + ":anon").encode()).hexdigest()[:32]
        ev = {
            "schema_version": "0.1",
            "id": str(uuid.uuid4()),
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "scope": self.scope,
            "subject": subj,
            "emitter": {"id": emitter_id, "version": emitter_version},
            "kind": kind,
        }
        if ma is not None:
            ev["ma"] = ma
        if attrs:
            ev["attrs"] = attrs
        if seq is not None:
            ev["seq"] = seq
        if trace:
            ev["trace"] = trace
        with self._lock:
            self.buf.append(ev)
            if len(self.buf) >= self.buffer_size:
                self.buf = self.buf[-self.buffer_size:]  # drop oldest
        return ev["id"]

    def flush(self):
        with self._lock:
            batch = list(self.buf)
            self.buf.clear()
        if not batch:
            return 0
        data = json.dumps({"events": batch}).encode()
        req = urllib.request.Request(self.base + "/v1/events", data=data, headers={
            "Content-Type": "application/json", "X-API-Key": self.key})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return json.loads(resp.read()).get("accepted", 0)
        except urllib.error.URLError:
            # requeue
            with self._lock:
                self.buf = batch + self.buf
            return 0

    def gate(self, change_id, predicted_delta_ma, rationale=None, proposer=None):
        data = json.dumps({"scope": self.scope, "change_id": change_id,
                           "predicted_delta_ma": predicted_delta_ma,
                           "rationale": rationale, "proposer": proposer}).encode()
        req = urllib.request.Request(self.base + "/v1/gate", data=data, headers={
            "Content-Type": "application/json", "X-API-Key": self.key})
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read())

    def _request(self, method, path, data=None):
        body = json.dumps(data).encode() if data is not None else None
        req = urllib.request.Request(self.base + path, data=body, method=method, headers={
            "Content-Type": "application/json", "X-API-Key": self.key})
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"{e.code}: {e.read().decode()}")

    def goals(self, scope=None, status=None):
        qs = []
        if scope:
            qs.append("scope=" + urllib.parse.quote(scope, safe=""))
        if status:
            qs.append("status=" + urllib.parse.quote(status, safe=""))
        return self._request("GET", "/v1/goals" + ("?" + "&".join(qs) if qs else ""))

    def slos(self, scope=None, status=None, active=None):
        qs = []
        if scope:
            qs.append("scope=" + urllib.parse.quote(scope, safe=""))
        if status:
            qs.append("status=" + urllib.parse.quote(status, safe=""))
        if active is not None:
            qs.append("active=" + ("true" if active else "false"))
        return self._request("GET", "/v1/slos" + ("?" + "&".join(qs) if qs else ""))

    def goal(self, goal_id):
        return self._request("GET", "/v1/goals/" + goal_id)

    def slo(self, slo_id):
        return self._request("GET", "/v1/slos/" + slo_id)

    def create_goal(self, **fields):
        return self._request("POST", "/v1/goals", fields)

    def create_slo(self, **fields):
        return self._request("POST", "/v1/slos", fields)

    def _loop(self):
        while not self._stop:
            time.sleep(self.flush_interval)
            try:
                self.flush()
            except Exception:
                pass

    def close(self):
        self._stop = True
        self.flush()
