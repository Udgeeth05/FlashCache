"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Activity, AlertTriangle, ArrowDownToLine, Boxes, CheckCircle2,
  Clock3, Database, Gauge, HardDrive, LayoutDashboard, Network,
  RefreshCw, Search, Server, Settings2, ShieldCheck, Terminal,
  Trash2, Zap
} from "lucide-react";

type RecordInfo = {
  version?: number;
  desired?: number;
  successful?: number;
  successful_nodes?: string[];
  failed_nodes?: string[];
  status?: string;
};

type Stats = {
  requests?: number;
  hits?: number;
  misses?: number;
  errors?: number;
  hit_ratio?: number;
  distributed_nodes?: string[];
  healthy_nodes?: string[];
  replication?: {
    tracked_keys?: number;
    under_replicated_keys?: number;
    records?: Record<string, RecordInfo>;
  };
  [key: string]: unknown;
};

type Snapshot = { time: string; requests: number; hits: number; misses: number };

const number = (value?: number) =>
  typeof value === "number" && Number.isFinite(value) ? value.toLocaleString() : "—";

function Metric({ label, value, note, icon: Icon, tone = "blue" }: {
  label: string; value: string; note: string;
  icon: React.ElementType; tone?: string;
}) {
  return (
    <article className="metric-card">
      <div className="metric-top">
        <span>{label}</span>
        <span className={`metric-icon ${tone}`}><Icon size={18} /></span>
      </div>
      <strong>{value}</strong>
      <small>{note}</small>
    </article>
  );
}

export default function Home() {
  const [stats, setStats] = useState<Stats | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [key, setKey] = useState("");
  const [value, setValue] = useState("");
  const [ttl, setTtl] = useState("300");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [snapshots, setSnapshots] = useState<Snapshot[]>([]);
  const [lastUpdated, setLastUpdated] = useState("");

  const loadStats = useCallback(async () => {
    setRefreshing(true);
    try {
      const response = await fetch("/api/stats", { cache: "no-store" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Stats unavailable");

      const next = data as Stats;
      setStats(next);
      setLastUpdated(new Date().toLocaleTimeString());

      setSnapshots((previous) => {
        const sample = {
          time: new Date().toLocaleTimeString(),
          requests: next.requests ?? 0,
          hits: next.hits ?? 0,
          misses: next.misses ?? 0,
        };
        return [...previous, sample].slice(-12);
      });
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "Could not load stats");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    loadStats();
    const timer = setInterval(loadStats, 15000);
    return () => clearInterval(timer);
  }, [loadStats]);

  async function operate(action: "get" | "put" | "delete") {
    if (!key.trim()) {
      setMessage("Enter a cache key first.");
      return;
    }
    if (action === "put" && !value.trim()) {
      setMessage("Enter a value for the PUT operation.");
      return;
    }

    setBusy(true);
    setMessage("");
    try {
      const response = await fetch("/api/cache", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action,
          key: key.trim(),
          value,
          ttl: Number(ttl),
        }),
      });
      const data = await response.json();
      setMessage(JSON.stringify(data, null, 2));
      await loadStats();
    } catch {
      setMessage("Cache operation failed. Check the API connection.");
    } finally {
      setBusy(false);
    }
  }

  const replication = stats?.replication;
  const records = replication?.records ?? {};
  const nodes = stats?.distributed_nodes ?? [];
  const healthyNodes = stats?.healthy_nodes ?? [];
  const hitRatio = stats?.hit_ratio;
  const onlineCount = nodes.length
    ? nodes.filter((node) => healthyNodes.includes(node)).length
    : null;

  const chart = useMemo(() => {
    const max = Math.max(
      1,
      ...snapshots.flatMap((s) => [s.requests, s.hits, s.misses])
    );
    return snapshots.map((s) => ({
      ...s,
      requestHeight: (s.requests / max) * 100,
      hitHeight: (s.hits / max) * 100,
      missHeight: (s.misses / max) * 100,
    }));
  }, [snapshots]);

  const advancedFields = [
    ["Evictions", "evictions"],
    ["Cache memory", "memory_bytes"],
    ["SingleFlight", "singleflight"],
    ["Circuit breaker", "circuit_breaker"],
    ["Cache policy", "cache_policy"],
    ["Average latency", "avg_latency_ms"],
    ["P95 latency", "p95_latency_ms"],
    ["P99 latency", "p99_latency_ms"],
  ];

  return (
    <main className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">F</div>
          <div><b>FlashCache</b><small>INFRASTRUCTURE</small></div>
        </div>

        <div className="nav-label">WORKSPACE</div>
        <nav>
          <a className="active" href="#overview"><LayoutDashboard size={17} /> Overview</a>
          <a href="#analytics"><Activity size={17} /> Performance</a>
          <a href="#nodes"><Server size={17} /> Cache Nodes</a>
          <a href="#replication"><Network size={17} /> Replication</a>
          <a href="#explorer"><Database size={17} /> Cache Explorer</a>
          <a href="#advanced"><Settings2 size={17} /> Advanced Metrics</a>
        </nav>

        <div className="sidebar-bottom">
          <div className="system-card">
            <span className="system-indicator" />
            <div><b>API Connection</b><small>Railway endpoint</small></div>
          </div>
          <div className="sidebar-foot">FLASHCACHE · v1.0</div>
        </div>
      </aside>

      <section className="main-area">
        <header className="topbar">
          <div className="breadcrumb">Workspace <span>/</span> Dashboard</div>
          <div className="top-actions">
            <span className="live-tag"><i /> LIVE MONITORING</span>
            <button className="icon-button" onClick={loadStats} title="Refresh data">
              <RefreshCw size={17} className={refreshing ? "spin" : ""} />
            </button>
          </div>
        </header>

        <div className="content">
          <section className="page-heading" id="overview">
            <div>
              <p className="eyebrow">DISTRIBUTED CACHE PLATFORM</p>
              <h1>Infrastructure Overview</h1>
              <p className="muted">Monitor your cache performance, nodes and replication health.</p>
            </div>
            <div className="updated"><Clock3 size={15} /> Updated {lastUpdated || "—"}</div>
          </section>

          {message && !busy && (
            <div className="notice"><AlertTriangle size={16} /> {message}</div>
          )}

          <div className="section-title">
            <div><h2>Performance at a glance</h2><p>Live metrics from your FlashCache API</p></div>
            <span className="refresh-note">Auto-refresh · 15 seconds</span>
          </div>

          <section className="metrics-grid">
            <Metric label="Total Requests" value={loading ? "..." : number(stats?.requests)}
              note="Requests recorded by API" icon={Activity} />
            <Metric label="Cache Hit Ratio" value={loading ? "..." : hitRatio != null ? `${hitRatio}%` : "—"}
              note="Reported by the API" icon={Gauge} tone="green" />
            <Metric label="Cache Hits" value={loading ? "..." : number(stats?.hits)}
              note="Successful cache reads" icon={Zap} tone="green" />
            <Metric label="Cache Misses" value={loading ? "..." : number(stats?.misses)}
              note="Requests not found in cache" icon={Search} tone="orange" />
            <Metric label="Tracked Keys" value={loading ? "..." : number(replication?.tracked_keys)}
              note="Keys tracked for replication" icon={Database} tone="purple" />
            <Metric label="Replication Issues" value={loading ? "..." : number(replication?.under_replicated_keys)}
              note="Keys below desired replication" icon={ShieldCheck}
              tone={replication?.under_replicated_keys ? "orange" : "green"} />
          </section>

          <section className="dashboard-grid" id="analytics">
            <article className="panel performance-panel">
              <div className="panel-heading">
                <div><p className="eyebrow">TELEMETRY</p><h2>Request Activity</h2></div>
                <span className="subtle-tag">Recent samples</span>
              </div>
              <p className="muted small">Snapshots collected while this dashboard is open. This is not persisted history.</p>
              <div className="chart-legend">
                <span><i className="legend-blue" /> Requests</span>
                <span><i className="legend-green" /> Hits</span>
                <span><i className="legend-orange" /> Misses</span>
              </div>
              <div className="chart">
                {chart.length === 0 ? (
                  <div className="chart-empty">Waiting for performance samples...</div>
                ) : chart.map((sample, index) => (
                  <div className="chart-column" key={`${sample.time}-${index}`}>
                    <div className="bar-group">
                      <div className="bar request-bar" style={{ height: `${Math.max(3, sample.requestHeight)}%` }} title={`Requests: ${sample.requests}`} />
                      <div className="bar hit-bar" style={{ height: `${Math.max(3, sample.hitHeight)}%` }} title={`Hits: ${sample.hits}`} />
                      <div className="bar miss-bar" style={{ height: `${Math.max(3, sample.missHeight)}%` }} title={`Misses: ${sample.misses}`} />
                    </div>
                    <small>{sample.time}</small>
                  </div>
                ))}
              </div>
            </article>

            <article className="panel health-panel">
              <div className="panel-heading">
                <div><p className="eyebrow">SYSTEM STATUS</p><h2>Infrastructure Health</h2></div>
                <ShieldCheck size={20} className="health-icon" />
              </div>
              <div className="health-row">
                <span>API metrics</span><b className={stats ? "good-text" : "warn-text"}>{stats ? "Receiving data" : "Unavailable"}</b>
              </div>
              <div className="health-row">
                <span>Replication</span><b className={replication?.under_replicated_keys === 0 ? "good-text" : "warn-text"}>
                  {replication ? (replication.under_replicated_keys === 0 ? "Healthy" : "Attention") : "Not reported"}
                </b>
              </div>
              <div className="health-row">
                <span>Cache nodes</span><b>{onlineCount == null ? "Not reported" : `${onlineCount}/${nodes.length} online`}</b>
              </div>
              <div className="health-row">
                <span>API errors</span><b>{number(stats?.errors)}</b>
              </div>
              <div className="health-foot"><span className="system-indicator" /> Status based on latest API response</div>
            </article>
          </section>

          <section className="panel" id="nodes">
            <div className="panel-heading">
              <div><p className="eyebrow">DISTRIBUTED INFRASTRUCTURE</p><h2>Cache Nodes</h2>
                <p className="muted small">Node health is shown only when the API reports node information.</p>
              </div>
              <span className="subtle-tag">{onlineCount == null ? "Status unavailable" : `${onlineCount} online`}</span>
            </div>
            {nodes.length === 0 ? (
              <div className="empty-state"><Server size={22} /><b>Node details not exposed</b><span>The current stats response does not include distributed node information.</span></div>
            ) : (
              <div className="node-grid">
                {nodes.map((node, index) => {
                  const healthy = healthyNodes.includes(node);
                  const name = node.match(/node-\d+/i)?.[0] ?? `Node ${index + 1}`;
                  return (
                    <div className="node-card" key={node}>
                      <div className="node-top"><div className="node-symbol"><Server size={19} /></div>
                        <span className={`status-pill ${healthy ? "online" : "offline"}`}><i /> {healthy ? "Online" : "Unhealthy"}</span>
                      </div>
                      <b>{name}</b><small>Distributed cache node</small>
                    </div>
                  );
                })}
              </div>
            )}
          </section>

          <section className="panel" id="replication">
            <div className="panel-heading">
              <div><p className="eyebrow">DATA CONSISTENCY</p><h2>Replication Monitor</h2></div>
              <span className="subtle-tag">{Object.keys(records).length} records</span>
            </div>
            <div className="table-wrap">
              <table>
                <thead><tr><th>Cache Key</th><th>Version</th><th>Successful</th><th>Desired</th><th>Failed Nodes</th><th>Status</th></tr></thead>
                <tbody>
                  {Object.entries(records).map(([recordKey, record]) => (
                    <tr key={recordKey}>
                      <td className="key-cell">{recordKey}</td>
                      <td>{record.version ?? "—"}</td>
                      <td>{record.successful ?? "—"}</td>
                      <td>{record.desired ?? "—"}</td>
                      <td>{record.failed_nodes?.length ?? "—"}</td>
                      <td><span className={`status-pill ${record.status === "replicated" ? "online" : "offline"}`}>
                        {record.status ?? "Unknown"}</span></td>
                    </tr>
                  ))}
                  {!loading && Object.keys(records).length === 0 && <tr><td colSpan={6} className="empty-cell">No replication records available.</td></tr>}
                </tbody>
              </table>
            </div>
          </section>

          <section className="panel explorer-panel" id="explorer">
            <div className="panel-heading">
              <div><p className="eyebrow">DEVELOPER TOOLS</p><h2>Cache Explorer</h2>
                <p className="muted small">Perform operations against your connected cache namespace.</p>
              </div>
              <Terminal size={20} className="muted-icon" />
            </div>
            <div className="explorer-form">
              <div className="field"><label>Cache Key</label><input value={key} onChange={(e) => setKey(e.target.value)} placeholder="e.g. product:1001" /></div>
              <div className="field"><label>TTL (seconds)</label><input type="number" min="1" value={ttl} onChange={(e) => setTtl(e.target.value)} /></div>
              <div className="field value-field"><label>Value (for PUT)</label><textarea value={value} onChange={(e) => setValue(e.target.value)} rows={3} placeholder="Enter the value to cache..." /></div>
            </div>
            <div className="operation-row">
              <div className="operation-buttons">
                <button disabled={busy} onClick={() => operate("get")} className="primary-button"><Search size={15} /> GET</button>
                <button disabled={busy} onClick={() => operate("put")} className="secondary-button"><Database size={15} /> PUT</button>
                <button disabled={busy} onClick={() => operate("delete")} className="danger-button"><Trash2 size={15} /> DELETE</button>
              </div>
              {busy && <span className="muted small">Processing operation...</span>}
            </div>
            {message && <pre className="result-output">{message}</pre>}
          </section>

          <section className="panel" id="advanced">
            <div className="panel-heading">
              <div><p className="eyebrow">DEEP OBSERVABILITY</p><h2>Advanced Metrics</h2>
                <p className="muted small">These measurements require explicit fields from the backend stats API.</p>
              </div>
              <Boxes size={20} className="muted-icon" />
            </div>
            <div className="advanced-grid">
              {advancedFields.map(([label, field]) => {
                const raw = stats?.[field];
                const available = raw !== undefined && raw !== null;
                return <div className="advanced-item" key={field}>
                  <span>{label}</span><b>{available ? (typeof raw === "object" ? "Available" : String(raw)) : "Not reported"}</b>
                </div>;
              })}
            </div>
            <p className="backend-note"><AlertTriangle size={15} /> P95/P99 latency, eviction history and policy-level statistics will appear once backend telemetry exposes them. No placeholder values are being presented as real measurements.</p>
          </section>

          <footer className="footer">
            <span>FlashCache · Distributed caching infrastructure</span>
            <span><HardDrive size={14} /> Connected to production API</span>
          </footer>
        </div>
      </section>
    </main>
  );
}