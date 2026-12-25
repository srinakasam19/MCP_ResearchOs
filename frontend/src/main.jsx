import React, { useEffect, useMemo, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';
import EvaluationDashboard from './EvaluationDashboard.jsx';
import ResearchHistory from './ResearchHistory.jsx';

const API = import.meta.env.VITE_API_URL || (window.location.port === '5173' ? 'http://localhost:8015' : '');

const AGENTS = [
  ['planner', 'Planner Agent', 'Shapes the research plan and routes work.'],
  ['web', 'Web Research Agent', 'Finds live web sources through Web MCP.'],
  ['github', 'GitHub Research Agent', 'Analyses repositories and code through GitHub MCP.'],
  ['knowledge', 'Knowledge / RAG Agent', 'Retrieves grounded internal evidence.'],
  ['critic', 'Critic Agent', 'Checks coverage, gaps, and unsupported claims.'],
  ['synthesizer', 'Synthesizer Agent', 'Produces the final evidence-based report.'],
];

const SERVER_NAMES = { web: 'Web MCP', github: 'GitHub MCP', knowledge: 'Knowledge MCP', workspace: 'Workspace MCP' };

function statusLabel(status) {
  return { completed: 'Completed', error: 'Failed', running: 'Running', pending: 'Pending', skipped: 'Not selected' }[status] || 'Unknown';
}

function Markdown({ text }) {
  if (!text) return null;
  return (
    <div className="markdown">
      {text.split(/\r?\n/).map((line, index) => {
        const value = line.trim();
        if (!value) return <div className="markdown-gap" key={index} />;
        if (/^#{1,3} /.test(value)) {
          const level = value.match(/^#+/)[0].length;
          const Tag = level === 1 ? 'h2' : level === 2 ? 'h3' : 'h4';
          return <Tag key={index}>{value.replace(/^#+ /, '')}</Tag>;
        }
        if (/^[-*] /.test(value)) return <li key={index}>{value.slice(2)}</li>;
        if (/^\d+\. /.test(value)) return <li key={index}>{value.replace(/^\d+\. /, '')}</li>;
        if (/^```/.test(value)) return null;
        return <p key={index}>{value}</p>;
      })}
    </div>
  );
}

function Pill({ children, tone = 'neutral' }) {
  return <span className={`pill ${tone}`}>{children}</span>;
}

function App() {
  const [topic, setTopic] = useState('Compare LangGraph, CrewAI and AutoGen for building production multi-agent systems.');
  const [servers, setServers] = useState({});
  const [result, setResult] = useState(null);
  const [phase, setPhase] = useState('idle');
  const [error, setError] = useState('');
  const [serverError, setServerError] = useState('');
  const [showRaw, setShowRaw] = useState(false);
  const [expandedTrace, setExpandedTrace] = useState(null);

  useEffect(() => {
    fetch(`${API}/api/mcp/servers`)
      .then(async (response) => {
        if (!response.ok) throw new Error('MCP discovery failed');
        return response.json();
      })
      .then((data) => setServers(data.servers || {}))
      .catch((cause) => setServerError(cause.message));
  }, []);

  async function post(path, body) {
    const response = await fetch(`${API}${path}`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(body),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || 'Request failed');
    return data;
  }

  async function get(path) {
    const response = await fetch(`${API}${path}`);
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.detail || 'Request failed');
    return data;
  }

  function applyJobStatus(data) {
    setResult(data);
    if (data.status === 'completed') setPhase('completed');
    if (data.status === 'failed' || data.status === 'cancelled') {
      setPhase('failed');
      setError(data.error || `Research job ${data.status}.`);
    }
  }

  async function pollJob(jobId) {
    try {
      const data = await get(`/api/research/jobs/${jobId}`);
      applyJobStatus(data);
      if (data.status === 'pending' || data.status === 'running') {
        window.setTimeout(() => pollJob(jobId), 650);
      }
    } catch (cause) {
      setPhase('failed');
      setError(cause.message);
    }
  }

  async function startResearch(event) {
    event.preventDefault();
    if (topic.trim().length < 8) {
      setError('Enter a research question with at least 8 characters.');
      return;
    }
    setPhase('running');
    setResult(null);
    setError('');
    try {
      const data = await post('/api/research/jobs', { topic: topic.trim() });
      applyJobStatus(data);
      if (data.status === 'pending' || data.status === 'running') pollJob(data.id);
    } catch (cause) {
      setPhase('failed');
      setError(cause.message);
    }
  }

  async function decideApproval(approved) {
    if (!result?.id) return;
    setError('');
    try {
      const data = await post(`/api/research/${result.id}/approval`, { approved });
      setResult(data);
    } catch (cause) {
      setError(cause.message);
    }
  }

  const state = result?.state || {};
  const logs = state.agent_logs || [];
  const liveAgents = result?.progress?.agents || {};
  const selectedAgents = state.plan?.required_agents || [];
  const traces = result?.trace || [];
  const evidence = state.evidence || [];
  const successCalls = traces.filter((item) => item.status === 'success').length;
  const connectedServers = Object.values(servers).filter((item) => item.status === 'connected').length;

  const agentRows = useMemo(() => AGENTS.map(([key, name, description]) => {
    const entries = logs.filter((item) => item.agent === key);
    const latest = entries[entries.length - 1];
    const live = liveAgents[key];
    let status = live?.status || latest?.status || 'pending';
    if (status === 'running' && phase !== 'running') status = latest?.status || 'pending';
    else if (key !== 'planner' && key !== 'critic' && key !== 'synthesizer' && selectedAgents.length && !selectedAgents.includes(key)) status = 'skipped';
    return { key, name, description, status, latest: live || latest };
  }), [logs, liveAgents, phase, selectedAgents]);

  return (
    <main className="shell">
      <header className="topbar">
        <div className="brand"><span className="brand-mark">R</span><div><p className="eyebrow">MCP RESEARCHOS</p><h1>Research workspace</h1></div></div>
        <div className="topbar-meta"><span className="connection-dot" /> API {API.replace(/^https?:\/\//, '')}</div>
      </header>

      <section className="hero-panel">
        <div className="hero-copy"><Pill tone="accent">Agentic research</Pill><h2>Turn a question into an evidence trail.</h2><p>Coordinate your MCP research agents, inspect their work, and keep the final report grounded in sources.</p></div>
        <form className="query-form" onSubmit={startResearch}>
          <label htmlFor="research-query">Research question</label>
          <textarea id="research-query" value={topic} onChange={(event) => setTopic(event.target.value)} placeholder="Ask a research question…" disabled={phase === 'running'} />
          <div className="form-footer"><span className="muted">{topic.length}/2000 characters</span><button className="primary-button" disabled={phase === 'running'}>{phase === 'running' ? 'Research running…' : 'Start research'}</button></div>
        </form>
      </section>

      {(error || serverError) && <div className="alert error"><strong>{error ? 'Research failed' : 'MCP discovery unavailable'}</strong><span>{error || serverError}</span></div>}

      <section className="status-strip" aria-label="Research status">
        <div><span className={`status-orb ${phase}`} /><div><span className="eyebrow">SESSION STATUS</span><strong>{phase === 'idle' ? 'Ready' : phase === 'running' ? 'Running' : phase === 'completed' ? 'Completed' : 'Failed'}</strong>{result?.progress?.current_node && phase === 'running' && <small className="current-stage">Stage: {result.progress.current_node}</small>}</div></div>
        <div className="status-stat"><span className="eyebrow">MCP SERVERS</span><strong>{Object.keys(servers).length ? `${connectedServers}/${Object.keys(servers).length}` : '—'}</strong></div>
        <div className="status-stat"><span className="eyebrow">TOOL CALLS</span><strong>{result ? traces.length : '—'}</strong></div>
        <div className="status-stat"><span className="eyebrow">SUCCESS RATE</span><strong>{traces.length ? `${Math.round((successCalls / traces.length) * 100)}%` : '—'}</strong></div>
      </section>

      <div className="dashboard-grid">
        <section className="panel agents-panel"><div className="panel-heading"><div><span className="eyebrow">ORCHESTRATION</span><h2>Multi-agent activity</h2></div><Pill tone={phase === 'completed' ? 'success' : phase === 'failed' ? 'danger' : 'neutral'}>{phase === 'idle' ? 'Awaiting query' : phase === 'running' ? 'Backend executing' : statusLabel(state.execution_status) || phase}</Pill></div>
          {phase === 'running' && <p className="info-note">Updates are arriving from the active LangGraph job. Agent cards change when the backend emits an execution event.</p>}
          <div className="agent-list">{agentRows.map((agent) => <div className="agent-row" key={agent.key}><span className={`agent-icon ${agent.status}`}>{agent.status === 'completed' ? '✓' : agent.status === 'error' ? '!' : agent.status === 'running' ? '•' : '○'}</span><div className="agent-main"><strong>{agent.name}</strong><span>{agent.latest?.error || agent.description}</span></div><Pill tone={agent.status === 'completed' ? 'success' : agent.status === 'error' ? 'danger' : agent.status === 'running' ? 'accent' : 'neutral'}>{statusLabel(agent.status)}</Pill></div>)}</div>
        </section>

        <section className="panel servers-panel"><div className="panel-heading"><div><span className="eyebrow">CAPABILITIES</span><h2>MCP servers</h2></div></div><div className="server-list">{Object.entries(servers).length ? Object.entries(servers).map(([name, server]) => <div className="server-row" key={name}><span className={`server-dot ${server.status === 'connected' ? 'connected' : 'offline'}`} /><div><strong>{SERVER_NAMES[name] || name}</strong><span>{server.status === 'connected' ? `${server.tools?.length || 0} tools · ${server.resources?.length || 0} resources` : server.error || 'Unavailable'}</span></div><Pill tone={server.status === 'connected' ? 'success' : 'danger'}>{server.status === 'connected' ? 'Connected' : 'Offline'}</Pill></div>) : <div className="empty-block">Discovering available MCP servers…</div>}</div></section>
      </div>

      <div className="dashboard-grid lower-grid">
        <section className="panel evidence-panel"><div className="panel-heading"><div><span className="eyebrow">GROUNDED CONTEXT</span><h2>RAG evidence</h2></div><span className="count-badge">{evidence.length}</span></div>{evidence.length ? <div className="evidence-list">{evidence.map((item, index) => { const meta = item.metadata || {}; return <article className="evidence-card" key={`${meta.chunk_id || index}-${index}`}><div className="evidence-meta"><Pill tone="accent">{meta.filename || item.source || item.server || 'Source'}</Pill>{meta.page != null && <span>Page {meta.page}</span>}{meta.chunk_id && <span>Chunk {meta.chunk_id}</span>}{meta.score != null && <span>Score {Number(meta.score).toFixed(3)}</span>}</div><p>{item.output_summary || item.text || 'No content returned.'}</p>{item.source && <small>{item.source}</small>}</article>; })}</div> : <div className="empty-block">{phase === 'idle' ? 'Retrieved evidence will appear here.' : phase === 'running' ? 'Waiting for the research response…' : 'No evidence was returned by the selected agents.'}</div>}</section>

        <section className="panel trace-panel"><div className="panel-heading"><div><span className="eyebrow">OBSERVABILITY</span><h2>MCP tool traces</h2></div><span className="count-badge">{traces.length}</span></div>{traces.length ? <div className="trace-list">{traces.map((trace, index) => <button className="trace-row" key={`${trace.timestamp}-${index}`} onClick={() => setExpandedTrace(expandedTrace === index ? null : index)}><div className={`trace-status ${trace.status === 'success' ? 'success' : 'danger'}`}>{trace.status === 'success' ? '✓' : '!'}</div><div className="trace-main"><div><strong>{trace.tool}</strong><span>{SERVER_NAMES[trace.server] || trace.server}</span></div><small>{trace.duration_ms != null ? `${trace.duration_ms} ms` : 'duration unavailable'} · {trace.status}</small>{expandedTrace === index && <div className="trace-detail"><span>{trace.result_summary || trace.error || 'No result details returned.'}</span>{trace.arguments_summary && <code>{trace.arguments_summary}</code>}</div>}</div><span className="trace-chevron">{expandedTrace === index ? '−' : '+'}</span></button>)}</div> : <div className="empty-block">{phase === 'idle' ? 'Tool calls will appear after execution.' : 'No MCP tool traces returned.'}</div>}</section>
      </div>

      <section className="panel report-panel"><div className="panel-heading"><div><span className="eyebrow">DELIVERABLE</span><h2>Final research report</h2></div>{result?.approved === true ? <Pill tone="success">Saved to workspace</Pill> : result?.approved === false ? <Pill tone="neutral">Save declined</Pill> : state.report ? <Pill tone="accent">Ready for review</Pill> : null}</div>{state.report ? <><div className="report-body"><Markdown text={state.report} /></div><div className="report-actions"><button className="text-button" onClick={() => setShowRaw(!showRaw)}>{showRaw ? 'Hide raw report' : 'View raw report'}</button>{showRaw && <pre className="raw-report">{state.report}</pre>}</div></> : <div className="empty-block report-empty">{phase === 'failed' ? 'The research request failed before a report was returned.' : phase === 'running' ? 'The report will appear when the backend completes the workflow.' : 'Start a research session to generate a report.'}</div>}{state.report && result?.approved === null && <div className="approval-box"><div><strong>Approval required before saving</strong><span>This report will be written through the Workspace MCP server.</span></div><div className="approval-actions"><button className="secondary-button" onClick={() => decideApproval(false)}>Decline</button><button className="primary-button" onClick={() => decideApproval(true)}>Approve & save</button></div></div>}{state.errors?.length > 0 && <div className="alert warning"><strong>Workflow notes</strong><span>{state.errors.join(' · ')}</span></div>}</section>
    </main>
  );
}

function RootApp() {
  const [view, setView] = useState('research');
  const [uploadMsg, setUploadMsg] = useState('');
  const [uploading, setUploading] = useState(false);

  const handleUpload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploading(true);
    setUploadMsg('');
    try {
      const form = new FormData();
      form.append('file', file);
      const res = await fetch(`${API}/api/documents/upload`, { method: 'POST', body: form });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      setUploadMsg(`Indexed: ${data.filename}`);
    } catch (err) {
      setUploadMsg(`Upload failed: ${err.message}`);
    } finally {
      setUploading(false);
      e.target.value = '';
    }
  };

  return (
    <div>
      <div className="top-nav-bar" style={{ alignItems: 'center' }}>
        <button className={view === 'research' ? 'nav-tab active' : 'nav-tab'} onClick={() => setView('research')}>
          Research Workspace
        </button>
        <button className={view === 'history' ? 'nav-tab active' : 'nav-tab'} onClick={() => setView('history')}>
          Research History
        </button>
        <button className={view === 'evaluation' ? 'nav-tab active' : 'nav-tab'} onClick={() => setView('evaluation')}>
          Evaluation Dashboard
        </button>
        <label className="nav-tab" style={{ marginLeft: 'auto', cursor: 'pointer' }}>
          {uploading ? 'Indexing...' : 'Upload Doc (PDF/MD/TXT)'}
          <input type="file" accept=".pdf,.md,.txt" onChange={handleUpload} style={{ display: 'none' }} disabled={uploading} />
        </label>
        {uploadMsg && <span style={{ fontSize: '0.82rem', color: uploadMsg.startsWith('Indexed') ? '#6ee7b7' : '#fca5a5' }}>{uploadMsg}</span>}
      </div>
      {view === 'research' ? <App /> : view === 'history' ? <ResearchHistory apiBase={API} /> : <EvaluationDashboard apiBase={API} />}
    </div>
  );
}

createRoot(document.getElementById('root')).render(<RootApp />);
