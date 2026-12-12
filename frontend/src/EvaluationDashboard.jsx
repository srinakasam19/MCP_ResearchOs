import React, { useEffect, useMemo, useState } from 'react';

const isNum = (v) => typeof v === 'number' && !Number.isNaN(v);
const fmtMetric = (v) => (isNum(v) ? v.toFixed(4) : 'Unavailable');

const MetricCard = ({ label, value }) => (
  <div className="eval-metric-card">
    <div className="eval-metric-label">{label}</div>
    <div className={`eval-metric-value ${isNum(value) ? '' : 'is-unavailable'}`}>
      {fmtMetric(value)}
    </div>
    {!isNum(value) && typeof value === 'string' && value.startsWith('unavailable') && (
      <div className="eval-metric-reason" title={value}>{value}</div>
    )}
  </div>
);

export default function EvaluationDashboard({ apiBase }) {
  const [runs, setRuns] = useState([]);
  const [loadErrors, setLoadErrors] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const [selectedId, setSelectedId] = useState('');
  const [selectedRun, setSelectedRun] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [expandedSamples, setExpandedSamples] = useState({});

  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [dateFilter, setDateFilter] = useState('');
  const [minSamples, setMinSamples] = useState('');
  const [metricAvail, setMetricAvail] = useState('all');
  const [sortBy, setSortBy] = useState('newest');

  const [compareA, setCompareA] = useState('');
  const [compareB, setCompareB] = useState('');

  const fetchHistory = async () => {
    setLoading(true);
    setError('');
    try {
      const res = await fetch(`${apiBase}/api/evaluations`);
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      const list = data.runs || [];
      setRuns(list);
      setLoadErrors(data.errors || []);
      if (list.length > 0 && !selectedId) {
        setSelectedId(list[0].id);
      }
      if (list.length >= 2 && !compareA && !compareB) {
        setCompareA(list[0].id);
        setCompareB(list[1].id);
      }
    } catch (e) {
      setError(`Failed to load evaluation history: ${e.message}`);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchHistory();
  }, []);

  useEffect(() => {
    if (!selectedId) {
      setSelectedRun(null);
      return;
    }
    let cancelled = false;
    setDetailLoading(true);
    fetch(`${apiBase}/api/evaluations/${encodeURIComponent(selectedId)}`)
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then((data) => {
        if (!cancelled) {
          setSelectedRun(data);
          setExpandedSamples({});
        }
      })
      .catch((e) => {
        if (!cancelled) setError(`Failed to load run ${selectedId}: ${e.message}`);
      })
      .finally(() => {
        if (!cancelled) setDetailLoading(false);
      });
    return () => { cancelled = true; };
  }, [selectedId, apiBase]);

  const filteredRuns = useMemo(() => {
    const q = search.trim().toLowerCase();
    const minS = minSamples ? Number(minSamples) : 0;
    const out = runs.filter((r) => {
      if (q && !r.id.toLowerCase().includes(q) && !r.filename.toLowerCase().includes(q)) return false;
      if (statusFilter !== 'all' && r.status !== statusFilter) return false;
      if (dateFilter && !(r.timestamp || '').startsWith(dateFilter)) return false;
      if (minS > 0 && (r.dataset_size || 0) < minS) return false;
      if (metricAvail === 'ragas') {
        const ragas = r.metrics?.ragas || {};
        if (!Object.values(ragas).some(isNum)) return false;
      } else if (metricAvail === 'deepeval') {
        const deepeval = r.metrics?.deepeval || {};
        if (!Object.values(deepeval).some(isNum)) return false;
      }
      return true;
    });

    out.sort((a, b) => {
      if (sortBy === 'oldest') return (a.timestamp || '').localeCompare(b.timestamp || '');
      if (sortBy === 'hit_rate') return (b.metrics?.source_hit_rate ?? -1) - (a.metrics?.source_hit_rate ?? -1);
      if (sortBy === 'retrieval') return (b.metrics?.avg_retrieval_score ?? -1) - (a.metrics?.avg_retrieval_score ?? -1);
      return (b.timestamp || '').localeCompare(a.timestamp || '');
    });
    return out;
  }, [runs, search, statusFilter, dateFilter, minSamples, metricAvail, sortBy]);

  const clearFilters = () => {
    setSearch('');
    setStatusFilter('all');
    setDateFilter('');
    setMinSamples('');
    setMetricAvail('all');
    setSortBy('newest');
  };

  const overviewRun = selectedRun || runs[0] || null;
  const ovMetrics = overviewRun?.metrics || {};
  const ovRagas = ovMetrics.ragas || {};
  const ovDeep = ovMetrics.deepeval || {};

  const runA = runs.find((r) => r.id === compareA);
  const runB = runs.find((r) => r.id === compareB);

  const comparisonRows = useMemo(() => {
    if (!runA || !runB) return [];
    const pairs = [
      ['Sample Count', runA.dataset_size, runB.dataset_size],
      ['Source Hit Rate', runA.metrics?.source_hit_rate, runB.metrics?.source_hit_rate],
      ['Avg Retrieval Score', runA.metrics?.avg_retrieval_score, runB.metrics?.avg_retrieval_score],
      ['RAGAS Faithfulness', runA.metrics?.ragas?.faithfulness, runB.metrics?.ragas?.faithfulness],
      ['RAGAS Answer Relevancy', runA.metrics?.ragas?.answer_relevancy, runB.metrics?.ragas?.answer_relevancy],
      ['RAGAS Context Precision', runA.metrics?.ragas?.context_precision, runB.metrics?.ragas?.context_precision],
      ['RAGAS Context Recall', runA.metrics?.ragas?.context_recall, runB.metrics?.ragas?.context_recall],
      ['DeepEval Hallucination', runA.metrics?.deepeval?.hallucination, runB.metrics?.deepeval?.hallucination],
      ['DeepEval Answer Correctness', runA.metrics?.deepeval?.answer_correctness, runB.metrics?.deepeval?.answer_correctness],
      ['DeepEval Task Completion', runA.metrics?.deepeval?.task_completion, runB.metrics?.deepeval?.task_completion],
    ];
    return pairs.filter(([, a, b]) => isNum(a) && isNum(b));
  }, [runA, runB]);

  return (
    <div className="eval-dashboard">
      <div className="eval-header">
        <div>
          <h2>Evaluation Dashboard</h2>
          <p className="eval-subtitle">Read-only view of saved RAGAS, DeepEval, and retrieval evaluation runs.</p>
        </div>
        <button className="eval-btn" onClick={fetchHistory} disabled={loading}>
          {loading ? 'Refreshing...' : 'Refresh History'}
        </button>
      </div>

      {error && <div className="eval-alert">{error}</div>}
      {loadErrors.length > 0 && (
        <div className="eval-alert">
          Skipped {loadErrors.length} malformed evaluation file(s): {loadErrors.map((e) => e.filename).join(', ')}
        </div>
      )}

      {/* A. Evaluation Overview */}
      <section className="eval-section">
        <h3>Evaluation Overview {overviewRun ? `(${overviewRun.id})` : ''}</h3>
        {!overviewRun ? (
          <div className="eval-empty">No evaluation runs found in data/evaluations/.</div>
        ) : (
          <div className="eval-groups">
            <div className="eval-group">
              <h4>Retrieval Metrics</h4>
              <div className="eval-grid">
                <MetricCard label="Source Hit Rate" value={ovMetrics.source_hit_rate} />
                <MetricCard label="Avg Retrieval Score" value={ovMetrics.avg_retrieval_score} />
              </div>
            </div>
            <div className="eval-group">
              <h4>RAGAS Metrics</h4>
              <div className="eval-grid">
                <MetricCard label="Answer Relevancy" value={ovRagas.answer_relevancy} />
                <MetricCard label="Faithfulness" value={ovRagas.faithfulness} />
                <MetricCard label="Context Recall" value={ovRagas.context_recall} />
                <MetricCard label="Context Precision" value={ovRagas.context_precision} />
              </div>
            </div>
            <div className="eval-group">
              <h4>DeepEval Metrics</h4>
              <div className="eval-grid">
                <MetricCard label="Hallucination" value={ovDeep.hallucination} />
                <MetricCard label="Answer Correctness" value={ovDeep.answer_correctness} />
                <MetricCard label="Task Completion" value={ovDeep.task_completion} />
              </div>
            </div>
          </div>
        )}
      </section>

      {/* B. Experiment History */}
      <section className="eval-section">
        <div className="eval-row-between">
          <h3>Experiment History ({filteredRuns.length} of {runs.length})</h3>
          <button className="eval-btn-secondary" onClick={clearFilters}>Clear Filters</button>
        </div>

        <div className="eval-filters">
          <input placeholder="Search run ID or filename..." value={search} onChange={(e) => setSearch(e.target.value)} />
          <input type="date" value={dateFilter} onChange={(e) => setDateFilter(e.target.value)} title="Filter by date" />
          <input type="number" min="1" placeholder="Min samples" value={minSamples} onChange={(e) => setMinSamples(e.target.value)} />
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="all">All Statuses</option>
            <option value="complete">Complete</option>
            <option value="partial">Partial</option>
            <option value="unavailable">Unavailable</option>
          </select>
          <select value={metricAvail} onChange={(e) => setMetricAvail(e.target.value)}>
            <option value="all">Any Metrics</option>
            <option value="ragas">Has RAGAS</option>
            <option value="deepeval">Has DeepEval</option>
          </select>
          <select value={sortBy} onChange={(e) => setSortBy(e.target.value)}>
            <option value="newest">Sort: Newest</option>
            <option value="oldest">Sort: Oldest</option>
            <option value="hit_rate">Sort: Highest Source Hit Rate</option>
            <option value="retrieval">Sort: Highest Retrieval Score</option>
          </select>
        </div>

        {filteredRuns.length === 0 ? (
          <div className="eval-empty">No matching evaluation runs.</div>
        ) : (
          <div className="eval-table-wrap">
            <table className="eval-table">
              <thead>
                <tr>
                  <th>Run ID</th>
                  <th>Timestamp</th>
                  <th>Samples</th>
                  <th>Hit Rate</th>
                  <th>Avg Retrieval</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {filteredRuns.map((r) => (
                  <tr
                    key={r.id}
                    className={r.id === selectedId ? 'is-selected' : ''}
                    onClick={() => setSelectedId(r.id)}
                  >
                    <td>{r.id}</td>
                    <td>{r.timestamp ? new Date(r.timestamp).toLocaleString() : '—'}</td>
                    <td>{r.dataset_size}</td>
                    <td>{fmtMetric(r.metrics?.source_hit_rate)}</td>
                    <td>{fmtMetric(r.metrics?.avg_retrieval_score)}</td>
                    <td><span className={`eval-badge status-${r.status}`}>{r.status}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* C. Individual Run Details */}
      <section className="eval-section">
        <h3>Run Details {selectedRun ? `— ${selectedRun.id}` : ''}</h3>
        {detailLoading && <div className="eval-empty">Loading run details...</div>}
        {!detailLoading && !selectedRun && <div className="eval-empty">Select a run from the history table.</div>}
        {!detailLoading && selectedRun && (
          <div>
            <div className="eval-meta-bar">
              <span><strong>Model:</strong> {selectedRun.model || 'Unavailable'}</span>
              <span><strong>Embedding:</strong> {selectedRun.embedding_model || 'Unavailable'}</span>
              <span><strong>Samples:</strong> {selectedRun.dataset_size}</span>
              <span><strong>Status:</strong> {selectedRun.status}</span>
            </div>
            <div className="eval-samples">
              {(selectedRun.samples || []).map((s, idx) => {
                const open = !!expandedSamples[idx];
                return (
                  <div key={idx} className="eval-sample-card">
                    <div
                      className="eval-sample-header"
                      onClick={() => setExpandedSamples((p) => ({ ...p, [idx]: !p[idx] }))}
                    >
                      <span><strong>Sample {idx + 1}:</strong> {s.question}</span>
                      <span>{open ? '▲ Collapse' : '▼ Expand'}</span>
                    </div>
                    {open && (
                      <div className="eval-sample-body">
                        <p><strong>Reference Answer:</strong> {s.reference_answer || 'Unavailable'}</p>
                        <p><strong>Expected Sources:</strong> {(s.expected_sources || []).join(', ') || 'None'}</p>
                        <p><strong>Retrieved Sources:</strong> {(s.retrieved_sources || []).join(', ') || 'None'}</p>
                        <div>
                          <strong>Retrieved Contexts ({(s.contexts || []).length}):</strong>
                          {(s.contexts || []).length === 0 ? (
                            <p className="eval-muted">No contexts retrieved.</p>
                          ) : (
                            <ul>
                              {s.contexts.map((c, ci) => <li key={ci}>{c.slice(0, 300)}{c.length > 300 ? '...' : ''}</li>)}
                            </ul>
                          )}
                        </div>
                        <div>
                          <strong>Generated Answer:</strong>
                          <pre className="eval-answer-pre">{s.answer || 'Unavailable'}</pre>
                        </div>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        )}
      </section>

      {/* D. Run Comparison */}
      <section className="eval-section">
        <h3>Run Comparison</h3>
        {runs.length < 2 ? (
          <div className="eval-empty">At least two evaluation runs are required for comparison.</div>
        ) : (
          <div>
            <div className="eval-compare-selects">
              <select value={compareA} onChange={(e) => setCompareA(e.target.value)}>
                {runs.map((r) => <option key={r.id} value={r.id}>Run A: {r.id}</option>)}
              </select>
              <select value={compareB} onChange={(e) => setCompareB(e.target.value)}>
                {runs.map((r) => <option key={r.id} value={r.id}>Run B: {r.id}</option>)}
              </select>
            </div>
            {comparisonRows.length === 0 ? (
              <div className="eval-empty">No comparable numeric metrics available in both runs.</div>
            ) : (
              <table className="eval-table">
                <thead>
                  <tr>
                    <th>Metric</th>
                    <th>Run A</th>
                    <th>Run B</th>
                    <th>Diff (A - B)</th>
                    <th>Higher</th>
                  </tr>
                </thead>
                <tbody>
                  {comparisonRows.map(([label, a, b]) => {
                    const diff = a - b;
                    const higher = diff > 0 ? 'Run A' : diff < 0 ? 'Run B' : 'Tie';
                    return (
                      <tr key={label}>
                        <td>{label}</td>
                        <td>{a.toFixed(4)}</td>
                        <td>{b.toFixed(4)}</td>
                        <td>{diff >= 0 ? `+${diff.toFixed(4)}` : diff.toFixed(4)}</td>
                        <td>{higher}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
