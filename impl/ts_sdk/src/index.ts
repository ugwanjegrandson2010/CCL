import { randomUUID, createHash } from "node:crypto";

function sha256hex(salt: string, raw: string): string {
  return createHash("sha256").update(salt + ":" + raw).digest("hex").slice(0, 32);
}

export interface Emitter { id: string; version?: string; }
export interface EventLike { schema_version: "0.1"; id: string; timestamp: string; scope: string; subject: string; emitter: Emitter; kind: string; ma?: number; attrs?: Record<string, unknown>; seq?: number; trace?: unknown; }

export class Ledger {
  baseUrl: string;
  apiKey: string;
  scope: string;
  subjectSalt: string;
  buffer: number;
  flushIntervalMs: number;
  queue: EventLike[] = [];
  timer: ReturnType<typeof setInterval>;
  constructor(opts: { baseUrl: string; apiKey: string; scope: string; subjectSalt: string; buffer?: number; flushIntervalMs?: number; }) {
    this.baseUrl = opts.baseUrl.replace(/\/$/, "");
    this.apiKey = opts.apiKey;
    this.scope = opts.scope;
    this.subjectSalt = opts.subjectSalt;
    this.buffer = opts.buffer ?? 10000;
    this.flushIntervalMs = opts.flushIntervalMs ?? 5000;
    this.queue = [];
    this.timer = setInterval(() => { this.flush().catch(() => {}); }, this.flushIntervalMs);
  }
  hashSubject(raw: string): string { return sha256hex(this.subjectSalt, raw); }
  emit(kind: string, opts: { attrs?: Record<string,unknown>; ma?: number; subjectRaw?: string; seq?: number; trace?: unknown; } = {}): string {
    const id = randomUUID();
    const ev: EventLike = {
      schema_version: "0.1",
      id,
      timestamp: new Date().toISOString().replace(/\.\d+Z$/, "Z"),
      scope: this.scope,
      subject: (opts.subjectRaw ? sha256hex(this.subjectSalt, opts.subjectRaw) : sha256hex(this.subjectSalt, "anon")),
      emitter: { id: "ts-sdk", version: "0.1" },
      kind,
    };
    if (opts.ma !== undefined) ev.ma = opts.ma;
    if (opts.attrs) ev.attrs = opts.attrs;
    if (opts.seq !== undefined) ev.seq = opts.seq;
    if (opts.trace) ev.trace = opts.trace;
    this.queue.push(ev);
    if (this.queue.length >= this.buffer) this.queue = this.queue.slice(-this.buffer);
    return id;
  }
  async flush(): Promise<number> {
    if (this.queue.length === 0) return 0;
    const batch = this.queue.splice(0);
    const res = await fetch(this.baseUrl + "/v1/events", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-API-Key": this.apiKey },
      body: JSON.stringify({ events: batch }),
    });
    if (!res.ok) { this.queue = batch.concat(this.queue); return 0; }
    const j = await res.json();
    return j.accepted ?? 0;
  }
  async gate(changeId: string, predictedDeltaMa: number, rationale?: string, proposer?: string) {
    const res = await fetch(this.baseUrl + "/v1/gate", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-API-Key": this.apiKey },
      body: JSON.stringify({ scope: this.scope, change_id: changeId, predicted_delta_ma: predictedDeltaMa, rationale, proposer }),
    });
    return res.json();
  }
  close(): void { clearInterval(this.timer); }
}


