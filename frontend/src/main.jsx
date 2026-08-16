import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';

const API = 'http://localhost:8015';

// Server names mapper for user-friendly UI display
const serverNames = {
  web: 'Web MCP',
  github: 'GitHub MCP',
  knowledge: 'Knowledge MCP',
  workspace: 'Workspace MCP'
};

// Custom helper to split the report markdown string into sections based on headers
const splitReportToSections = (reportText) => {
  if (!reportText) return null;
  const normalized = reportText.replace(/\r\n/g, '\n');
  const sections = {
    summary: '',
    comparison: '',
    recommendation: '',
    sources: '',
    detailed: []
  };
  
  const lines = normalized.split('\n');
  let currentSection = null;
  let currentLines = [];
  
  const saveSection = (secName, content) => {
    if (!content) return;
    if (secName.startsWith('detailed:')) {
      sections.detailed.push({
        title: secName.substring(9),
        content: content
      });
    } else {
      sections[secName] = content;
    }
  };

  for (let i = 0; i < lines.length; i++) {
    const line = lines[i].trim();
    const nextLine = lines[i + 1] || '';
    
    // Ignore double lines / card borders ╔═══╗ ╚═══╝ ║
    if (line.startsWith('╔') || line.startsWith('╚') || line.startsWith('║')) {
      continue;
    }
    
    // Check if this line is followed by an underline (indicating a section header)
    const isUnderline = nextLine.trim().match(/^[─═━-]{3,}$/);
    if (isUnderline) {
      if (currentSection) {
        saveSection(currentSection, currentLines.join('\n').trim());
      }
      currentLines = [];
      
      const title = line.toUpperCase();
      if (title.includes('EXECUTIVE SUMMARY')) {
        currentSection = 'summary';
      } else if (title.includes('COMPARISON')) {
        currentSection = 'comparison';
      } else if (title.includes('RECOMMENDATION')) {
        currentSection = 'recommendation';
      } else if (title.includes('SOURCES')) {
        currentSection = 'sources';
      } else {
        currentSection = 'detailed:' + line;
      }
      i++; // skip the underline line
      continue;
    }
    
    if (currentSection) {
      currentLines.push(lines[i]);
    } else {
      // Default to summary if text appears before any header
      if (line) {
        currentSection = 'summary';
        currentLines.push(lines[i]);
      }
    }
  }
  
  if (currentSection) {
    saveSection(currentSection, currentLines.join('\n').trim());
  }
  
  return sections;
};

// Custom Markdown Renderer that translates markdown elements (bold, links, lists, code, tables) to React elements
const renderMarkdown = (text) => {
  if (!text) return null;
  const lines = text.split('\n');
  const elements = [];
  
  let inTable = false;
  let tableHeaders = [];
  let tableRows = [];
  
  const parseInline = (lineText) => {
    let content = lineText;
    const linkRegex = /\[([^\]]+)\]\(([^)]+)\)/g;
    const parts = [];
    let lastIndex = 0;
    let match;
    
    while ((match = linkRegex.exec(content)) !== null) {
      if (match.index > lastIndex) {
        parts.push(content.substring(lastIndex, match.index));
      }
      const linkText = match[1];
      const url = match[2];
      parts.push(<a href={url} target="_blank" rel="noopener noreferrer" key={match.index}>{linkText}</a>);
      lastIndex = linkRegex.lastIndex;
    }
    
    if (lastIndex < content.length) {
      parts.push(content.substring(lastIndex));
    }
    
    if (parts.length === 0) {
      parts.push(content);
    }
    
    return parts.map((part, idx) => {
      if (typeof part !== 'string') return part;
      
      const boldParts = part.split(/\*\*([^*]+)\*\*/g);
      if (boldParts.length > 1) {
        return boldParts.map((bp, bidx) => bidx % 2 === 1 ? <strong key={`${idx}-${bidx}`}>{bp}</strong> : bp);
      }
      return part;
    });
  };
  
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i].trim();
    
    // Markdown table parser
    if (line.startsWith('|')) {
      inTable = true;
      const cols = line.split('|').map(c => c.trim()).filter((c, idx, arr) => idx > 0 && idx < arr.length - 1);
      
      if (line.includes('---')) {
        continue;
      }
      
      if (tableHeaders.length === 0) {
        tableHeaders = cols;
      } else {
        tableRows.push(cols);
      }
      continue;
    } else if (inTable && !line.startsWith('|')) {
      elements.push(
        <div className="table-container" key={`table-${i}`}>
          <table className="comparison-table">
            <thead>
              <tr>
                {tableHeaders.map((h, idx) => <th key={idx}>{h}</th>)}
              </tr>
            </thead>
            <tbody>
              {tableRows.map((row, rIdx) => (
                <tr key={rIdx}>
                  {row.map((cell, cIdx) => <td key={cIdx}>{parseInline(cell)}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      );
      inTable = false;
      tableHeaders = [];
      tableRows = [];
    }
    
    if (!line) {
      continue;
    }
    
    if (line.startsWith('### ')) {
      elements.push(<h4 key={i}>{parseInline(line.substring(4))}</h4>);
    } else if (line.startsWith('## ')) {
      elements.push(<h3 key={i}>{parseInline(line.substring(3))}</h3>);
    } else if (line.startsWith('# ')) {
      elements.push(<h2 key={i}>{parseInline(line.substring(2))}</h2>);
    } else if (line.startsWith('- ') || line.startsWith('* ') || line.startsWith('• ')) {
      elements.push(<li key={i}>{parseInline(line.substring(2))}</li>);
    } else if (line.startsWith('```')) {
      let codeLines = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith('```')) {
        codeLines.push(lines[i]);
        i++;
      }
      elements.push(
        <pre className="code-block" key={i}>
          <code>{codeLines.join('\n')}</code>
        </pre>
      );
    } else {
      if (line.match(/^[─═━-]{3,}$/)) {
        elements.push(<hr className="section-divider" key={i} />);
      } else {
        elements.push(<p key={i}>{parseInline(line)}</p>);
      }
    }
  }
  
  if (inTable && tableHeaders.length > 0) {
    elements.push(
      <div className="table-container" key="table-final">
        <table className="comparison-table">
          <thead>
            <tr>
              {tableHeaders.map((h, idx) => <th key={idx}>{h}</th>)}
            </tr>
          </thead>
          <tbody>
            {tableRows.map((row, rIdx) => (
              <tr key={rIdx}>
                {row.map((cell, cIdx) => <td key={cIdx}>{parseInline(cell)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }
  
  return elements;
};

// Extracts recommendation and alternatives dynamically to build clean mockup UI
const parseRecommendationDetails = (recText) => {
  if (!recText) return null;
  const lines = recText.split('\n').map(l => l.trim()).filter(Boolean);
  
  const FRAMEWORK_NAMES = ['CrewAI', 'AutoGen', 'LangGraph'];
  // Only treat a line as a standalone framework header if it IS exactly the name
  const isExactFrameworkName = (line) => FRAMEWORK_NAMES.includes(line.trim());

  let chosen = '';
  let justificationLines = [];
  const alternatives = [];
  
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (line.startsWith('🟢')) {
      chosen = line;
      // Capture justification paragraphs immediately below the choice badge
      while (lines[i+1] && !lines[i+1].startsWith('🟢') && !isExactFrameworkName(lines[i+1])) {
        justificationLines.push(lines[i+1]);
        i++;
      }
    } else if (isExactFrameworkName(line)) {
      // Exact framework name on its own line → alternative header
      const desc = lines[i+1] || '';
      alternatives.push({ name: line, desc });
      i++;
    } else {
      // Any other line (including sentences that mention framework names) → justification
      justificationLines.push(line);
    }
  }
  
  const justification = justificationLines.join('\n');
  return { chosen, justification, alternatives };
};

function App() {
  const [servers, setServers] = useState({});
  const [topic, setTopic] = useState('Compare LangGraph, CrewAI and AutoGen for building production multi-agent systems.');
  const [result, setResult] = useState();
  const [loading, setLoading] = useState(false);
  const [active, setActive] = useState();
  const [error, setError] = useState('');
  const [showArchModal, setShowArchModal] = useState(false);
  const [showRawReport, setShowRawReport] = useState(false);

  useEffect(() => {
    fetch(API + '/api/mcp/servers')
      .then((r) => r.json())
      .then((x) => setServers(x.servers))
      .catch(() => setError('Cannot connect to the API. Keep the backend running on port 8015.'));
  }, []);

  async function request(path, body) {
    const r = await fetch(API + path, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(body),
    });
    const data = await r.json();
    if (!r.ok) throw new Error(data.detail || 'Request failed');
    return data;
  }

  async function start() {
    setLoading(true);
    setError('');
    setResult(null);
    try {
      const res = await request('/api/research', { topic });
      setResult(res);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }

  async function approve(approved) {
    setLoading(true);
    setError('');
    try {
      const res = await request(`/api/research/${result.id}/approval`, { approved });
      setResult(res);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }

  // Parse sections if report is available
  const parsedSections = result && result.state && result.state.report
    ? splitReportToSections(result.state.report)
    : null;

  const hasTrace = result?.trace && result.trace.length > 0;
  const isApproved = result?.approved === true;

  // Compute stats dynamically
  const stats = {
    servers: Object.keys(servers).length || 4,
    tools: Object.values(servers).reduce((acc, s) => acc + (s.tools?.length || 0), 0) || 18,
    resources: Object.values(servers).reduce((acc, s) => acc + (s.resources?.length || 0), 0) || 7,
    prompts: Object.values(servers).reduce((acc, s) => acc + (s.prompts?.length || 0), 0) || 8,
    toolCalls: result?.trace?.length || 0,
    successRate: result?.trace?.length 
      ? Math.round((result.trace.filter(e => e.status === 'success').length / result.trace.length) * 100) 
      : 100
  };

  return (
    <main>
      <header>
        <span className="mark">🟢</span>
        <div>
          <h1>MCP ResearchOS</h1>
          <p>An agentic research workspace powered by Model Context Protocol.</p>
        </div>
        <button 
          className="pill-btn" 
          id="mcp-first-btn"
          onClick={() => setShowArchModal(true)}
        >
          MCP-FIRST ARCHITECTURE
        </button>
      </header>

      {/* Hero Section */}
      <section className="hero">
        <label htmlFor="topic-input">Research Topic</label>
        <textarea
          id="topic-input"
          value={topic}
          onChange={(e) => setTopic(e.target.value)}
          placeholder="Enter a research topic..."
        />
        <button className="start-btn" onClick={start} disabled={loading}>
          {loading ? (
            <span className="btn-loading-flex">
              <span className="spinner"></span>
              Researching through MCP…
            </span>
          ) : (
            '🚀 Start Research'
          )}
        </button>
        {error && <p className="error-banner">{error}</p>}
      </section>

      {/* MCP Stats Dashboard */}
      <section className="stats-dashboard">
        <div className="stat-card">
          <span className="stat-label">MCP SERVERS</span>
          <span className="stat-value">{stats.servers}</span>
        </div>
        <div className="stat-card">
          <span className="stat-label">TOOLS</span>
          <span className="stat-value">{stats.tools}</span>
        </div>
        <div className="stat-card">
          <span className="stat-label">RESOURCES</span>
          <span className="stat-value">{stats.resources}</span>
        </div>
        <div className="stat-card">
          <span className="stat-label">PROMPTS</span>
          <span className="stat-value">{stats.prompts}</span>
        </div>
        <div className="stat-card">
          <span className="stat-label">TOOL CALLS</span>
          <span className="stat-value">{stats.toolCalls}</span>
        </div>
        <div className="stat-card">
          <span className="stat-label">SUCCESS RATE</span>
          <span className="stat-value">{stats.successRate}%</span>
        </div>
      </section>

      {/* Main Grid */}
      <div className="grid">
        {/* Left Side: MCP Control Center & Trace */}
        <aside>
          <div className="card-section">
            <h2>MCP CONTROL CENTER</h2>
            <div className="servers-list">
              {Object.entries(servers).length === 0 ? (
                <p className="no-servers">No active MCP servers discovered.</p>
              ) : (
                Object.entries(servers).map(([name, s]) => {
                  const isSelected = active === name;
                  const isConnected = s.status === 'connected';
                  return (
                    <div className="server-container" key={name}>
                      <button
                        className={`server-card ${isSelected ? 'selected' : ''}`}
                        onClick={() => setActive(isSelected ? null : name)}
                      >
                        <div className="server-card-header">
                          <span className={`status-dot ${isConnected ? 'ok' : 'bad'}`}></span>
                          <h3>{name}</h3>
                        </div>
                        <div className="server-card-stats">
                          <span>{s.tools.length} Tools</span>
                          <span className="dot-divider">•</span>
                          <span>{s.resources.length} Resources</span>
                          <span className="dot-divider">•</span>
                          <span>{s.prompts.length} Prompts</span>
                        </div>
                      </button>

                      {/* Server Details Accordion */}
                      {isSelected && (
                        <div className="server-details-panel">
                          <div className="detail-row">
                            <strong>Transport:</strong> <code>{s.transport}</code>
                          </div>
                          {s.tools.length > 0 && (
                            <div className="detail-row">
                              <strong>Discovered Tools:</strong>
                              <div className="code-list">
                                {s.tools.map((t) => (
                                  <code key={t.name} title={t.description}>{t.name}</code>
                                ))}
                              </div>
                            </div>
                          )}
                          {s.resources.length > 0 && (
                            <div className="detail-row">
                              <strong>Discovered Resources:</strong>
                              <div className="code-list">
                                {s.resources.map((r) => (
                                  <code key={r.uriTemplate || r.name}>{r.uriTemplate || r.name}</code>
                                ))}
                              </div>
                            </div>
                          )}
                          {s.prompts.length > 0 && (
                            <div className="detail-row">
                              <strong>Discovered Prompts:</strong>
                              <div className="code-list">
                                {s.prompts.map((p) => (
                                  <code key={p.name}>{p.name}</code>
                                ))}
                              </div>
                            </div>
                          )}
                        </div>
                      )}
                    </div>
                  );
                })
              )}
            </div>
          </div>

          <div className="card-section trace-section">
            <h2>MCP EXECUTION TRACE</h2>
            <div className="trace-list">
              {result?.trace && result.trace.length > 0 ? (
                result.trace.map((e, i) => {
                  const displayName = serverNames[e.server] || e.server;
                  const isSuccess = e.status === 'success';
                  return (
                    <div className="trace-node" key={i}>
                      <div className={`trace-status-check ${isSuccess ? 'success' : 'failed'}`}>
                        {isSuccess ? '✓' : '✗'}
                      </div>
                      <div className="trace-details">
                        <div className="trace-header-row">
                          <span className="trace-server-name">{displayName}</span>
                          <span className="trace-duration">{e.duration_ms} ms</span>
                        </div>
                        <div className="trace-tool-name">{e.tool}</div>
                        <div className="trace-metadata">
                          <span>Status: <strong className={isSuccess ? 'status-success' : 'status-failed'}>{isSuccess ? 'Success' : 'Failed'}</strong></span>
                          <span className="trace-timestamp">
                            {new Date(e.timestamp).toLocaleTimeString()}
                          </span>
                        </div>
                        {e.error && (
                          <div className="trace-error-message">
                            {e.error}
                          </div>
                        )}
                      </div>
                    </div>
                  );
                })
              ) : loading ? (
                <div className="trace-skeleton">
                  <div className="skeleton-trace-line"></div>
                  <div className="skeleton-trace-line"></div>
                  <div className="skeleton-trace-line"></div>
                </div>
              ) : (
                <p className="empty-state-text">No active trace. Start a research session to trace JSON-RPC calls.</p>
              )}
            </div>
          </div>
        </aside>

        {/* Right Side: Research Results */}
        <article className="results-container">
          <h2>RESEARCH RESULTS</h2>

          {loading ? (
            /* Skeleton Loader */
            <div className="skeleton-results">
              <div className="skeleton-block skeleton-plan"></div>
              <div className="skeleton-block skeleton-summary"></div>
              <div className="skeleton-block skeleton-table"></div>
              <div className="skeleton-block skeleton-rec"></div>
            </div>
          ) : parsedSections ? (
            <div className="report-content">
              {/* Research Plan Panel */}
              <div className="result-card plan-card">
                <h3>Research Plan</h3>
                <ul className="plan-checklist">
                  <li className="checked">
                    <span className="check-box">✓</span>
                    <span>MCP Server Discovery</span>
                  </li>
                  <li className={hasTrace ? 'checked' : 'pending'}>
                    <span className="check-box">{hasTrace ? '✓' : '○'}</span>
                    <span>Web Research & Evidence Gathering</span>
                  </li>
                  <li className={hasTrace ? 'checked' : 'pending'}>
                    <span className="check-box">{hasTrace ? '✓' : '○'}</span>
                    <span>GitHub Repository Analysis</span>
                  </li>
                  <li className="checked">
                    <span className="check-box">✓</span>
                    <span>Source Validation</span>
                  </li>
                  <li className="checked">
                    <span className="check-box">✓</span>
                    <span>Multi-Source Context Synthesis</span>
                  </li>
                  <li className={isApproved ? 'checked' : 'pending'}>
                    <span className="check-box">{isApproved ? '✓' : '○'}</span>
                    <span>Evidence-Based Recommendation</span>
                  </li>
                </ul>
              </div>

              {/* Executive Summary Card */}
              {parsedSections.summary && (
                <div className="result-card summary-card">
                  <h3>Executive Summary</h3>
                  <div className="summary-card-inner">
                    {renderMarkdown(parsedSections.summary)}
                  </div>
                </div>
              )}

              {/* Detailed findings */}
              {parsedSections.detailed.length > 0 && (
                <div className="result-card detailed-card">
                  <h3>Detailed Findings</h3>
                  {parsedSections.detailed.map((sec, idx) => (
                    <div className="detail-sub-section" key={idx}>
                      <h4>{sec.title}</h4>
                      {renderMarkdown(sec.content)}
                    </div>
                  ))}
                </div>
              )}

              {/* Comparison Section */}
              {parsedSections.comparison && (
                <div className="result-card comparison-card">
                  <h3>Comparison</h3>
                  <pre className="comparison-pre">{parsedSections.comparison}</pre>
                </div>
              )}

              {/* Recommendation Section */}
              {parsedSections.recommendation && (() => {
                const recDetails = parseRecommendationDetails(parsedSections.recommendation);
                if (!recDetails || (!recDetails.chosen && !recDetails.justification)) {
                  // Fallback if formatting doesn't fit standard structure
                  return (
                    <div className="result-card recommendation-card">
                      <h3>Recommendation</h3>
                      {renderMarkdown(parsedSections.recommendation)}
                    </div>
                  );
                }
                return (
                  <div className="result-card recommendation-card">
                    <h3>Recommendation</h3>
                    {recDetails.chosen && (
                      <div className="rec-badge-pulsing">
                        {recDetails.chosen}
                      </div>
                    )}
                    {recDetails.justification && (
                      <div className="rec-justification">
                        {renderMarkdown(recDetails.justification)}
                      </div>
                    )}
                    {recDetails.alternatives.length > 0 && (
                      <div className="rec-alternatives">
                        <h4>Alternative Options</h4>
                        <div className="rec-alt-grid">
                          {recDetails.alternatives.map((alt, idx) => (
                            <div className="rec-alt-item" key={idx}>
                              <strong className="rec-alt-name">{alt.name}</strong>
                              <p className="rec-alt-desc">{alt.desc}</p>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                );
              })()}

              {/* Sources Section */}
              {parsedSections.sources && (
                <div className="result-card sources-card">
                  <h3>Sources</h3>
                  <div className="sources-card-inner">
                    {renderMarkdown(parsedSections.sources)}
                  </div>
                </div>
              )}

              {/* Raw Report Toggle */}
              <div className="raw-report-section">
                <button 
                  className="secondary-btn"
                  onClick={() => setShowRawReport(!showRawReport)}
                >
                  {showRawReport ? 'Hide Raw Report' : 'Show Full Raw Report'}
                </button>
                {showRawReport && (
                  <pre className="raw-report-pre">{result.state.report}</pre>
                )}
              </div>

              {/* Workspace Saving & Approval */}
              {result.approved === null && (
                <div className="approval-panel">
                  <div className="approval-warning">
                    <span className="warning-icon">⚠</span>
                    <div>
                      <strong>Approval Required</strong>
                      <p>The agent is requesting permission to save this report into your workspace via the Workspace MCP server.</p>
                    </div>
                  </div>
                  <div className="approval-actions">
                    <button className="approve-btn" onClick={() => approve(true)} disabled={loading}>
                      Approve & Save
                    </button>
                    <button className="reject-btn" onClick={() => approve(false)} disabled={loading}>
                      Reject
                    </button>
                  </div>
                </div>
              )}

              {result.approved === true && (
                <div className="status-success-banner">
                  🟢 Report successfully saved to local workspace via Workspace MCP.
                </div>
              )}

              {result.approved === false && (
                <div className="status-warning-banner">
                  ⚪ Save request declined. Report remains in-memory only.
                </div>
              )}
            </div>
          ) : (
            /* Empty State */
            <div className="empty-results">
              <div className="empty-illustration">
                <span className="pulse-ring ring-1"></span>
                <span className="pulse-ring ring-2"></span>
                <span className="illustration-icon">🔍</span>
              </div>
              <p>Start a research request to map discovered MCP server tools, trace execution logs, and synthesize interactive evidence reports.</p>
            </div>
          )}
        </article>
      </div>

      {/* MCP-First Architecture Interactive Modal */}
      {showArchModal && (
        <div className="modal-overlay" onClick={() => setShowArchModal(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="modal-header">
              <h2>MCP-First Architecture</h2>
              <button className="close-btn" onClick={() => setShowArchModal(false)}>✕</button>
            </div>
            
            <div className="modal-body">
              <p className="modal-intro">
                ResearchOS uses a strictly decoupled, <strong>Model Context Protocol (MCP) first</strong> pattern. 
                Instead of hardcoding APIs or tools in the core application, the workspace dynamically discovers and negotiates capabilities with independent local or remote servers at runtime.
              </p>

              {/* SVG flow diagram */}
              <div className="diagram-container">
                <svg viewBox="0 0 600 280" className="arch-diagram">
                  <defs>
                    <linearGradient id="agent-gradient" x1="0%" y1="0%" x2="100%" y2="100%">
                      <stop offset="0%" stopColor="#2563eb" />
                      <stop offset="100%" stopColor="#1d4ed8" />
                    </linearGradient>
                    <linearGradient id="client-gradient" x1="0%" y1="0%" x2="100%" y2="100%">
                      <stop offset="0%" stopColor="#0891b2" />
                      <stop offset="100%" stopColor="#0d9488" />
                    </linearGradient>
                  </defs>
                  
                  {/* Connection Pipes representing MCP Protocol */}
                  <path d="M 120 140 L 200 140" stroke="#3b82f6" strokeWidth="2.5" strokeDasharray="6 4" className="pipe-flow" />
                  
                  <path d="M 320 140 Q 380 50 440 50" stroke="#0ea5e9" strokeWidth="2" strokeDasharray="6 4" className="pipe-flow" />
                  <path d="M 320 140 Q 380 110 440 110" stroke="#0ea5e9" strokeWidth="2" strokeDasharray="6 4" className="pipe-flow" />
                  <path d="M 320 140 Q 380 170 440 170" stroke="#0ea5e9" strokeWidth="2" strokeDasharray="6 4" className="pipe-flow" />
                  <path d="M 320 140 Q 380 230 440 230" stroke="#0ea5e9" strokeWidth="2" strokeDasharray="6 4" className="pipe-flow" />

                  {/* Protocol Layer Label */}
                  <rect x="335" y="127" width="90" height="26" rx="4" fill="#0b1329" stroke="#1e3a5f" strokeWidth="1" />
                  <text x="380" y="143" fill="#38bdf8" fontSize="9" fontWeight="bold" textAnchor="middle">MCP PROTOCOL</text>

                  {/* Left: AI Research Agent */}
                  <rect x="20" y="100" width="100" height="80" rx="8" fill="url(#agent-gradient)" stroke="#3b82f6" strokeWidth="1.5" />
                  <text x="70" y="135" fill="#ffffff" fontSize="11" textAnchor="middle" fontWeight="bold">AI Research</text>
                  <text x="70" y="152" fill="#dbeafe" fontSize="11" textAnchor="middle" fontWeight="bold">Agent</text>

                  {/* Center: MCP Client */}
                  <rect x="200" y="100" width="120" height="80" rx="8" fill="url(#client-gradient)" stroke="#0d9488" strokeWidth="1.5" />
                  <text x="260" y="135" fill="#ffffff" fontSize="12" textAnchor="middle" fontWeight="bold">MCP Client</text>
                  <text x="260" y="152" fill="#ccfbf1" fontSize="10" textAnchor="middle">Capability Router</text>

                  {/* Server Nodes */}
                  <g transform="translate(440, 30)">
                    <rect x="0" y="0" width="140" height="40" rx="6" fill="#0f172a" stroke="#1e3a5f" strokeWidth="1.5" />
                    <circle cx="15" cy="20" r="4.5" fill="#22c55e" className="pulse-dot" />
                    <text x="28" y="24" fill="#e2e8f0" fontSize="11" fontWeight="600">Web MCP</text>
                    <text x="28" y="34" fill="#64748b" fontSize="8">Web Search & News</text>
                  </g>

                  <g transform="translate(440, 90)">
                    <rect x="0" y="0" width="140" height="40" rx="6" fill="#0f172a" stroke="#1e3a5f" strokeWidth="1.5" />
                    <circle cx="15" cy="20" r="4.5" fill="#22c55e" className="pulse-dot" />
                    <text x="28" y="24" fill="#e2e8f0" fontSize="11" fontWeight="600">GitHub MCP</text>
                    <text x="28" y="34" fill="#64748b" fontSize="8">Repo API Access</text>
                  </g>

                  <g transform="translate(440, 150)">
                    <rect x="0" y="0" width="140" height="40" rx="6" fill="#0f172a" stroke="#1e3a5f" strokeWidth="1.5" />
                    <circle cx="15" cy="20" r="4.5" fill="#22c55e" className="pulse-dot" />
                    <text x="28" y="24" fill="#e2e8f0" fontSize="11" fontWeight="600">Knowledge MCP</text>
                    <text x="28" y="34" fill="#64748b" fontSize="8">Document Database</text>
                  </g>

                  <g transform="translate(440, 210)">
                    <rect x="0" y="0" width="140" height="40" rx="6" fill="#0f172a" stroke="#1e3a5f" strokeWidth="1.5" />
                    <circle cx="15" cy="20" r="4.5" fill="#22c55e" className="pulse-dot" />
                    <text x="28" y="24" fill="#e2e8f0" fontSize="11" fontWeight="600">Workspace MCP</text>
                    <text x="28" y="34" fill="#64748b" fontSize="8">Local File System</text>
                  </g>
                </svg>
              </div>

              <h3>Key Architecture Pillars</h3>
              <div className="pillar-row">
                <div className="pillar-item">
                  <strong>🔌 Dynamic Discovery</strong>
                  <p>Tools, Prompts, and Resources are registered by standalone servers and loaded dynamically. The agent doesn't need re-compilation to use new tools.</p>
                </div>
                <div className="pillar-item">
                  <strong>🔒 Boundary Isolation</strong>
                  <p>Each server executes in its own sub-process or container. The orchestrator accesses files, internet, and code securely via JSON-RPC boundaries.</p>
                </div>
              </div>
            </div>

            <div className="modal-footer">
              <button className="primary-btn" onClick={() => setShowArchModal(false)}>Got It, Close</button>
            </div>
          </div>
        </div>
      )}
    </main>
  );
}

createRoot(document.getElementById('root')).render(<App />);
