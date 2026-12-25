import React, { useEffect, useMemo, useRef, useState } from 'react';

export default function ResearchHistory({ apiBase }) {
  const [sessions, setSessions] = useState([]);
  const [errors, setErrors] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [search, setSearch] = useState('');
  const [selected, setSelected] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const reportRef = useRef(null);

  const loadHistory = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await fetch(`${apiBase}/api/research/history`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      setSessions(data.sessions || []);
      setErrors(data.errors || []);
    } catch (e) {
      setError(`Failed to load research history: ${e.message}`);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadHistory();
  }, []);

  const openSession = async (id) => {
    setDetailLoading(true);
    setError('');
    try {
      const res = await fetch(`${apiBase}/api/research/${encodeURIComponent(id)}`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setSelected(await res.json());
      setTimeout(() => reportRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 50);
    } catch (e) {
      setError(`Failed to load research ${id}: ${e.message}`);
    } finally {
      setDetailLoading(false);
    }
  };

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    if (!q) return sessions;
    return sessions.filter((s) => (s.topic || '').toLowerCase().includes(q) || (s.id || '').toLowerCase().includes(q));
  }, [sessions, search]);

  return (
    <div className="eval-dashboard">
      <div className="eval-header">
        <div>
          <h2>Research History</h2>
          <p className="eval-subtitle">Persisted research sessions with PDF report export.</p>
        </div>
        <button className="eval-btn" onClick={loadHistory} disabled={loading}>
          {loading ? 'Refreshing...' : 'Refresh History'}
        </button>
      </div>

      {error && <div className="eval-alert">{error}</div>}
      {errors.length > 0 && (
        <div className="eval-alert">
          Skipped {errors.length} malformed record(s): {errors.map((e) => e.filename).join(', ')}
        </div>
      )}

      <section className="eval-section" ref={reportRef}>
        <div className="eval-filters">
          <input
            placeholder="Search by research topic or ID..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            style={{ minWidth: '280px' }}
          />
        </div>

        {filtered.length === 0 ? (
          <div className="eval-empty">No saved research sessions found.</div>
        ) : (
          <div className="eval-table-wrap">
            <table className="eval-table">
              <thead>
                <tr>
                  <th>Topic</th>
                  <th>Timestamp</th>
                  <th>Status</th>
                  <th>Evidence</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((s) => (
                  <tr key={s.id} className={selected?.id === s.id ? 'is-selected' : ''}>
                    <td onClick={() => openSession(s.id)}>{s.topic}</td>
                    <td onClick={() => openSession(s.id)}>
                      {s.timestamp ? new Date(s.timestamp).toLocaleString() : '—'}
                    </td>
                    <td><span className={`eval-badge status-${s.status === 'completed' ? 'complete' : 'partial'}`}>{s.status}</span></td>
                    <td>{s.coverage ?? 0}</td>
                    <td style={{ display: 'flex', gap: '8px' }}>
                      <button className="eval-btn-secondary" onClick={() => openSession(s.id)}>Open</button>
                      <a
                        className="eval-btn"
                        href={`${apiBase}/api/research/${encodeURIComponent(s.id)}/pdf`}
                        target="_blank"
                        rel="noreferrer"
                        style={{ textDecoration: 'none', fontSize: '0.8rem' }}
                      >
                        Export PDF
                      </a>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      <section className="eval-section" ref={reportRef}>
        <div className="eval-row-between">
          <h3>{selected ? `Report: ${selected.topic}` : 'Selected Research Report'}</h3>
          {selected && (
            <a
              className="eval-btn"
              href={`${apiBase}/api/research/${encodeURIComponent(selected.id)}/pdf`}
              target="_blank"
              rel="noreferrer"
              style={{ textDecoration: 'none' }}
            >
              Export PDF
            </a>
          )}
        </div>
        {detailLoading && <div className="eval-empty">Loading report...</div>}
        {!detailLoading && !selected && <div className="eval-empty">Select a research session above to view its report.</div>}
        {!detailLoading && selected && (
          <div>
            <div className="eval-meta-bar">
              <span><strong>ID:</strong> {selected.id}</span>
              <span><strong>Status:</strong> {selected.execution_status || selected.status}</span>
              <span><strong>Evidence:</strong> {(selected.state?.evidence || []).length}</span>
            </div>
            <pre className="eval-answer-pre" style={{ maxHeight: '420px' }}>
              {selected.state?.report || 'No report content.'}
            </pre>
          </div>
        )}
      </section>
    </div>
  );
}
