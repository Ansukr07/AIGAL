import { FormEvent, useEffect, useMemo, useRef, useState } from 'react';
import { ArrowLeft, ArrowUp, Check, FolderOpen, Loader2, Menu, PanelLeft, PanelLeftClose, Plus, Scale, Search, X } from 'lucide-react';
import { api, ApiError } from './api';
import { currentSession, signOut } from './session';

type Matter = { id: string; title: string; client: string; domain: string; status: string };
type Source = { title?: string; citation?: string; court?: string; date?: string; url?: string; summary?: string };
type Research = { id: string; query: string; summary: string; steps: string[]; sources: Source[]; status: string; retrievalMode?: string; llmUsed?: boolean; matter_id?: string | null };
type Citation = { marker?: number; formatted?: string | null; link?: string; link_status?: string; source_id?: string };
type AgentOutcome = { text?: string; citations?: Citation[]; note?: string };
type AgentState = { __interrupt__?: { value?: { cited_outcome?: AgentOutcome } }[]; cited_outcome?: AgentOutcome; approval?: { status: string } };
type AgentResult = { thread_id: string; state: AgentState };
type AgentId = 'research' | 'drafting' | 'strategy' | 'similar_cases';

type Turn = {
  id: number;
  query: string;
  display: string;
  answer: Research | null;
  agentId: AgentId;
  agent: AgentResult | null;
  agentError: string;
  agentBusy: boolean;
};

const agents: { id: AgentId; name: string; detail: string }[] = [
  { id: 'research', name: 'Research', detail: 'A plan and the sources to check' },
  { id: 'drafting', name: 'Drafting', detail: 'Wording for a lawyer to review' },
  { id: 'strategy', name: 'Strategy', detail: 'Issues worth weighing' },
  { id: 'similar_cases', name: 'Similar cases', detail: 'Decisions to compare' },
];

const starters = [
  'Explore a consumer refund dispute',
  'Build a research plan for a delayed possession claim',
  'What limitation considerations apply to a consumer complaint?',
];

function agentName(id: AgentId) {
  return agents.find(item => item.id === id)?.name || 'Research';
}

function displayQuery(query: string) {
  if (!query.startsWith('Matter: ')) return query;
  const clientAt = query.indexOf('. Client: ');
  if (clientAt === -1) return query;
  const rest = query.slice(clientAt + '. Client: '.length);
  const split = rest.indexOf('. ');
  return split === -1 ? query : rest.slice(split + 2);
}

function researchBelongsToMatter(research: Research, matter: Matter) {
  if (research.matter_id) return research.matter_id === matter.id;
  // Older history predates explicit matter links; recover those associations
  // from the matter context that was embedded in the saved query.
  return research.query.startsWith(`Matter: ${matter.title}. Client: ${matter.client}.`);
}

function safeHttpUrl(url?: string) {
  if (!url) return '';
  try {
    const parsed = new URL(url);
    return parsed.protocol === 'http:' || parsed.protocol === 'https:' ? url : '';
  } catch {
    return '';
  }
}

function outcomeOf(result: AgentResult | null) {
  const paused = result?.state.__interrupt__?.[0]?.value?.cited_outcome;
  return paused || result?.state.cited_outcome || null;
}

function continuations(question: string) {
  return [
    { label: 'Limitation', prompt: `What limitation considerations apply to this question: ${question}` },
    { label: 'Comparable decisions', prompt: `Which decisions should be compared for this question: ${question}` },
    { label: 'Memo outline', prompt: `Outline the sources a lawyer should check before a memo on: ${question}` },
  ];
}

export default function ResearchChat() {
  const session = currentSession();
  const requestRef = useRef(0);
  const [menu, setMenu] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [matters, setMatters] = useState<Matter[]>([]);
  const [mattersError, setMattersError] = useState('');
  const [mattersLoaded, setMattersLoaded] = useState(false);
  const [history, setHistory] = useState<Research[]>([]);
  const [historyError, setHistoryError] = useState('');
  const [historyLoaded, setHistoryLoaded] = useState(false);
  const [filter, setFilter] = useState('');
  const [matterId, setMatterId] = useState<string | null>(null);
  const [agent, setAgent] = useState<AgentId>('research');
  const [draft, setDraft] = useState(() => sessionStorage.getItem('aigal-research-seed') || '');
  const [turns, setTurns] = useState<Turn[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [agentAvailable, setAgentAvailable] = useState<boolean | null>(null);
  const [semantic, setSemantic] = useState(() => sessionStorage.getItem('aigal-semantic-consent') === 'true');
  const [aiAvailable, setAiAvailable] = useState<boolean | null>(null);
  const [aiConsent, setAiConsent] = useState(false);

  const matter = matters.find(item => item.id === matterId) || null;
  const agentMeta = agents.find(item => item.id === agent) || agents[0];
  const needle = filter.trim().toLowerCase();
  const visibleMatters = useMemo(
    () => matters.filter(item => `${item.title} ${item.client} ${item.status}`.toLowerCase().includes(needle)),
    [matters, needle],
  );
  const visibleHistory = useMemo(() => {
    const seen = new Set<string>();
    return history.filter(item => {
      const label = displayQuery(item.query).toLowerCase();
      if (!label.includes(needle) || seen.has(label)) return false;
      seen.add(label);
      return true;
    });
  }, [history, needle]);
  const matterHistory = useMemo(() => {
    const grouped = new Map<string, Research[]>();
    for (const item of history) {
      const linkedMatter = matters.find(candidate => researchBelongsToMatter(item, candidate));
      if (!linkedMatter) continue;
      grouped.set(linkedMatter.id, [...(grouped.get(linkedMatter.id) || []), item]);
    }
    return grouped;
  }, [history, matters]);
  const hasThread = turns.length > 0;

  function refreshHistory() {
    api<Research[]>('/research/history?role=lawyer&limit=100')
      .then(items => { setHistory(items); setHistoryError(''); })
      .catch(cause => setHistoryError(cause instanceof Error ? cause.message : 'Could not load recent research.'))
      .finally(() => setHistoryLoaded(true));
  }

  useEffect(() => {
    sessionStorage.removeItem('aigal-research-seed');
    document.title = 'Research — AIGAL';
    let active = true;
    api<Matter[]>('/matters')
      .then(items => { if (active) { setMatters(items); setMattersError(''); } })
      .catch(cause => { if (active) setMattersError(cause instanceof Error ? cause.message : 'Could not load matters.'); })
      .finally(() => { if (active) setMattersLoaded(true); });
    api<{ available: boolean }>('/agentic/status')
      .then(status => { if (active) setAgentAvailable(Boolean(status.available)); })
      .catch(() => { if (active) setAgentAvailable(false); });
    api<{ ai_connected: boolean }>('/health')
      .then(status => { if (active) setAiAvailable(Boolean(status.ai_connected)); })
      .catch(() => { if (active) setAiAvailable(false); });
    refreshHistory();
    return () => { active = false; };
  }, []);

  function cancelFlight() {
    requestRef.current += 1;
    setBusy(false);
  }

  function newChat() {
    cancelFlight();
    setMatterId(null);
    setDraft('');
    setTurns([]);
    setError('');
    setMenu(false);
  }

  function openMatter(next: Matter) {
    cancelFlight();
    setMatterId(next.id);
    setDraft('');
    setTurns([]);
    setError('');
    setMenu(false);
  }

  function openHistory(item: Research) {
    cancelFlight();
    const linkedMatter = matters.find(candidate => researchBelongsToMatter(item, candidate));
    setMatterId(linkedMatter?.id || null);
    setError('');
    setDraft('');
    setTurns([{
      id: requestRef.current,
      query: item.query,
      display: displayQuery(item.query),
      answer: item,
      agentId: 'research',
      agent: null,
      agentError: '',
      agentBusy: false,
    }]);
    setMenu(false);
  }

  function patchTurn(id: number, patch: Partial<Turn>) {
    setTurns(current => current.map(turn => turn.id === id ? { ...turn, ...patch } : turn));
  }

  async function attachAgent(turnId: number, scoped: string, intent: AgentId, epoch: number) {
    if (intent === 'research') return;
    if (agentAvailable === false) {
      patchTurn(turnId, { agentId: intent, agentBusy: false, agent: null, agentError: 'That agent is not available. The research plan is still here to review.' });
      return;
    }
    patchTurn(turnId, { agentId: intent, agentBusy: true, agent: null, agentError: '' });
    try {
      const agentResult = await api<AgentResult>('/agentic/run', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query: scoped, intent }),
      });
      if (requestRef.current !== epoch) return;
      patchTurn(turnId, { agent: agentResult, agentBusy: false, agentError: '' });
    } catch (cause) {
      if (requestRef.current !== epoch) return;
      patchTurn(turnId, { agentBusy: false, agentError: cause instanceof ApiError ? cause.message : 'The agent did not return an answer.' });
    }
  }

  async function ask(text = draft, consent = semantic) {
    const question = text.trim();
    if (question.length < 5) {
      setError('Ask with a little more detail, at least five characters.');
      return;
    }
    const epoch = ++requestRef.current;
    const scoped = matter ? `Matter: ${matter.title}. Client: ${matter.client}. ${question}` : question;
    const turnId = epoch;
    setBusy(true);
    setError('');
    setDraft('');
    setMenu(false);
    setSemantic(consent);
    sessionStorage.setItem('aigal-semantic-consent', String(consent));
    setTurns(current => [...current, {
      id: turnId,
      query: scoped,
      display: question,
      answer: null,
      agentId: agent,
      agent: null,
      agentError: '',
      agentBusy: false,
    }]);
    try {
      const research = await api<Research>('/research', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ query: scoped, role: 'lawyer', semanticConsent: consent, aiConsent, matterId: matter?.id || null }),
      });
      if (requestRef.current !== epoch) return;
      patchTurn(turnId, { answer: research });
      refreshHistory();
      if (agent !== 'research') await attachAgent(turnId, scoped, agent, epoch);
    } catch (cause) {
      if (requestRef.current !== epoch) return;
      setTurns(current => current.filter(turn => turn.id !== turnId));
      setDraft(question);
      setError(cause instanceof Error ? cause.message : 'Research did not run.');
    } finally {
      if (requestRef.current === epoch) setBusy(false);
    }
  }

  async function decide(turn: Turn, status: 'approved' | 'rejected') {
    if (!turn.agent) return;
    const epoch = requestRef.current;
    setBusy(true);
    try {
      const next = await api<AgentResult>('/agentic/decision', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ thread_id: turn.agent.thread_id, status }),
      });
      if (requestRef.current !== epoch) return;
      patchTurn(turn.id, { agent: next });
    } catch (cause) {
      if (requestRef.current !== epoch) return;
      setError(cause instanceof Error ? cause.message : 'Could not record that decision.');
    } finally {
      if (requestRef.current === epoch) setBusy(false);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void ask();
  }

  const latest = turns[turns.length - 1];
  const canRunAgent = Boolean(latest?.answer && agent !== 'research' && !latest.agentBusy && (latest.agentId !== agent || latest.agentError));

  return (
    <div className={'px-app' + (menu ? ' menu-open' : '') + (collapsed ? ' rail-collapsed' : '')}>
      <aside className="px-side" aria-label="Research">
        <div className="px-side-top">
          <a className="px-brand" href="/app/lawyer"><Scale size={16} /> AIGAL</a>
          <button className="px-icon" type="button" aria-label="Close sidebar" onClick={() => setMenu(false)}><X size={18} /></button>
        </div>
        <a className="px-dashboard-back" href="/app/lawyer"><ArrowLeft size={15} /> Back to dashboard</a>
        <button className="px-new" type="button" onClick={newChat}><Plus size={16} /> New chat</button>
        <label className="px-search">
          <Search size={15} />
          <input value={filter} onChange={event => setFilter(event.target.value)} placeholder="Search" aria-label="Search matters and recent research" />
          {filter && <button type="button" aria-label="Clear search" onClick={() => setFilter('')}><X size={14} /></button>}
        </label>
        <div className="px-scroll">
          <section>
            <h2>Recent</h2>
            {!historyLoaded && <p className="px-note">Loading recent research…</p>}
            {historyError && <p className="px-note" role="alert">{historyError}</p>}
            {historyLoaded && !historyError && visibleHistory.length === 0 && <p className="px-note">{history.length === 0 ? 'No research yet. A question you ask will stay here.' : 'No recent research matches that search.'}</p>}
            <ul>
              {visibleHistory.map(item => (
                <li key={item.id}>
                  <button type="button" className={turns.some(turn => turn.answer?.id === item.id) ? 'active' : ''} onClick={() => openHistory(item)}>
                    <span><strong className="px-clamp">{displayQuery(item.query)}</strong><small>{item.retrievalMode === 'hybrid' ? 'Semantic and keyword' : 'Keyword'} · {item.sources?.length || 0} sources</small></span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
          <section>
            <h2>Old matters</h2>
            {!mattersLoaded && <p className="px-note">Loading matters…</p>}
            {mattersError && <p className="px-note" role="alert">{mattersError}</p>}
            {mattersLoaded && !mattersError && visibleMatters.length === 0 && <p className="px-note">{matters.length === 0 ? 'No matters in this workspace yet.' : 'No matter matches that search.'}</p>}
            <ul>
              {visibleMatters.map(item => (
                <li key={item.id}>
                  <button type="button" className={item.id === matterId ? 'active' : ''} aria-current={item.id === matterId ? 'true' : undefined} onClick={() => openMatter(item)}>
                    <FolderOpen size={15} />
                    <span><strong>{item.title}</strong><small>{item.client} · {item.status}{matterHistory.get(item.id)?.length ? ` · ${matterHistory.get(item.id)?.length} chats` : ''}</small></span>
                  </button>
                  {(matterHistory.get(item.id) || []).length > 0 && (
                    <ul className="px-matter-history" aria-label={`Chat history for ${item.title}`}>
                      {matterHistory.get(item.id)!.map(chat => (
                        <li key={chat.id}>
                          <button type="button" className={turns.some(turn => turn.answer?.id === chat.id) ? 'active' : ''} onClick={() => openHistory(chat)}>
                            <span><strong className="px-clamp">{displayQuery(chat.query)}</strong><small>{chat.sources?.length || 0} sources</small></span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                </li>
              ))}
            </ul>
          </section>
          <section>
            <h2>Agents</h2>
            <ul>
              {agents.map(item => (
                <li key={item.id}>
                  <button type="button" className={item.id === agent ? 'active' : ''} aria-pressed={item.id === agent} onClick={() => setAgent(item.id)}>
                    <span><strong>{item.name}</strong><small>{item.detail}</small></span>
                  </button>
                </li>
              ))}
            </ul>
            {agentAvailable === false && <p className="px-note">The agent service is offline. Research plans still run.</p>}
          </section>
        </div>
        <div className="px-side-foot">
          <a href="/app/lawyer">Practice workspace</a>
          <div>
            <span>{(session?.name || 'You').slice(0, 1).toUpperCase()}</span>
            <strong>{session?.name || 'Signed in'}</strong>
            <button type="button" onClick={() => { signOut(); window.location.assign('/login'); }}>Sign out</button>
          </div>
        </div>
      </aside>
      {menu && <button className="px-backdrop" type="button" aria-label="Close sidebar" onClick={() => setMenu(false)} />}
      <main className={'px-main' + (hasThread ? ' has-thread' : '')}>
        <header className="px-top">
          <button className="px-icon px-open" type="button" aria-label="Open sidebar" onClick={() => setMenu(true)}><Menu size={18} /></button>
          <button className="px-icon px-collapse" type="button" aria-label="Hide sidebar" onClick={() => setCollapsed(true)}><PanelLeftClose size={18} /></button>
          <button className="px-icon px-reopen" type="button" aria-label="Show sidebar" onClick={() => setCollapsed(false)}><PanelLeft size={18} /></button>
          <p>{matter ? matter.title : 'New chat'} <span>· {agentMeta.name}</span></p>
        </header>
        <div className="px-stage">
          {!hasThread && (
            <section className="px-empty">
              <h1>{matter ? matter.title : 'What should we look up?'}</h1>
              {matter ? <><p>{matter.client} · {matter.domain || 'Matter'} · {matter.status}</p><p>A research plan for this matter, with sources to check. It is not a legal conclusion.</p></> : <p>A research plan with sources to check. It is not a legal conclusion.</p>}
              <div className="px-starters">
                {starters.map(item => <button key={item} type="button" onClick={() => void ask(item)}>{item}</button>)}
              </div>
            </section>
          )}
          {hasThread && (
            <div className="px-thread">
              {turns.map((turn, index) => {
                const Heading = index === 0 ? 'h1' : 'h2';
                const answer = turn.answer;
                const outcome = outcomeOf(turn.agent);
                const agentText = outcome?.text || '';
                const citations = Array.isArray(outcome?.citations) ? outcome.citations : [];
                const paused = Boolean(turn.agent?.state.__interrupt__?.[0]);
                const ranAgent = turn.agentId !== 'research';
                return (
                  <article key={turn.id} aria-busy={(!answer && busy) || turn.agentBusy}>
                    <Heading className="px-q">{turn.display}</Heading>
                    {index === 0 && matter && turn.query.startsWith(`Matter: ${matter.title}.`) && <p className="px-context">{matter.client} · {matter.domain || 'Matter'} · {matter.status}</p>}
                    {!answer && <div className="px-waiting" role="status"><Loader2 className="spin" size={16} /> Preparing the research plan</div>}
                    {answer && (
                      <div className="px-answer">
                        <p>{answer.summary}{answer.sources?.length > 0 && <span className="px-cites">{answer.sources.map((source, sourceIndex) => <a key={(source.url || source.title || 'source') + sourceIndex} href={`#source-${turn.id}-${sourceIndex}`}>[{sourceIndex + 1}]</a>)}</span>}</p>
                        {answer.steps?.length > 0 && <ol>{answer.steps.map(step => <li key={step}>{step}</li>)}</ol>}
                        <section className="px-sources" aria-label="Sources">
                          <h2>{answer.retrievalMode === 'hybrid' ? 'Semantic and keyword matches' : 'Keyword matches'}</h2>
                          {answer.llmUsed && <p className="px-note">AI research plan · Generated from your question and retrieved source leads.</p>}
                          {answer.status && <p className="px-note">{answer.status}</p>}
                          {answer.retrievalMode !== 'hybrid' && semantic && <p className="px-note">Semantic ranking was requested. This result used keyword search.</p>}
                          {answer.sources?.length ? answer.sources.map((source, sourceIndex) => {
                            const href = safeHttpUrl(source.url);
                            return (
                              <article id={`source-${turn.id}-${sourceIndex}`} key={(source.url || source.title || 'source') + sourceIndex}>
                                <span>[{sourceIndex + 1}]</span>
                                <div>
                                  <h3>{source.title || 'Untitled source'}</h3>
                                  <p>{[source.court, source.citation, source.date].filter(Boolean).join(' · ') || 'Citation details were not returned.'}</p>
                                  {source.summary && <p className="px-excerpt">{source.summary}</p>}
                                  {href && <a href={href} target="_blank" rel="noreferrer">Open source</a>}
                                </div>
                              </article>
                            );
                          }) : (
                            <div className="px-source-empty">
                              <p>No indexed source matched this question.</p>
                              {!semantic && <button type="button" onClick={() => void ask(turn.display, true)}>Ask again with semantic ranking</button>}
                            </div>
                          )}
                        </section>
                        {(ranAgent || turn.agentBusy || turn.agentError) && (
                          <section className="px-agent-out">
                            <h2>{agentName(turn.agentId)}</h2>
                            {turn.agentBusy && <p className="px-waiting" role="status"><Loader2 className="spin" size={16} /> Running {agentName(turn.agentId)}</p>}
                            {outcome?.note && <p className="px-note">{outcome.note}</p>}
                            {agentText && agentText.split(/\n+/).filter(Boolean).map((paragraph, paragraphIndex) => <p key={`${turn.id}-${paragraphIndex}`}>{paragraph}</p>)}
                            {citations.length > 0 && (
                              <ol className="px-agent-cites">
                                {citations.map((citation, citationIndex) => {
                                  const href = safeHttpUrl(citation.link);
                                  const label = citation.formatted || citation.source_id || 'Citation details were not returned.';
                                  return (
                                    <li key={`${citation.marker || citationIndex}-${label.slice(0, 24)}`}>
                                      <span>[{citation.marker || citationIndex + 1}]</span>
                                      {href ? <a href={href} target="_blank" rel="noreferrer">{label}</a> : <span>{label}</span>}
                                      {citation.link_status === 'dead' && <small>Link did not open</small>}
                                    </li>
                                  );
                                })}
                              </ol>
                            )}
                            {paused && (
                              <div>
                                <button type="button" disabled={busy} onClick={() => void decide(turn, 'approved')}><Check size={15} /> Approve as lawyer</button>
                                <button type="button" disabled={busy} onClick={() => void decide(turn, 'rejected')}>Reject</button>
                              </div>
                            )}
                            {turn.agent?.state.approval && <p>Decision recorded: {turn.agent.state.approval.status}.</p>}
                            {turn.agentError && <p className="px-note" role="status">{turn.agentError}</p>}
                          </section>
                        )}
                      </div>
                    )}
                  </article>
                );
              })}
              {latest?.answer && (
                <section className="px-related">
                  <h2>Ask a follow-up</h2>
                  <div>
                    {canRunAgent && <button className="px-run" type="button" disabled={busy} onClick={() => void attachAgent(latest.id, latest.query, agent, requestRef.current)}>Run {agentMeta.name} on this question</button>}
                    {continuations(latest.display).map(item => <button key={item.label} type="button" onClick={() => void ask(item.prompt)}>{item.label}</button>)}
                  </div>
                </section>
              )}
              {latest?.answer && <p className="px-disclaimer">Check every source against the original and current law before you rely on it.</p>}
            </div>
          )}
        </div>
        <form className="px-compose" onSubmit={submit}>
          {error && <p className="px-form-error" role="alert">{error}</p>}
          <textarea value={draft} onChange={event => setDraft(event.target.value)} onKeyDown={event => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); void ask(); } }} placeholder={matter ? `Ask about ${matter.title}` : 'Ask a legal question'} aria-label="Legal research question" rows={hasThread ? 2 : 3} />
          <label className="px-ai-consent"><input type="checkbox" checked={aiConsent} disabled={aiAvailable === false} onChange={event => setAiConsent(event.target.checked)} /> {aiAvailable === false ? 'AI provider unavailable; a local plan will be prepared.' : 'Send the question and retrieved source excerpts to the configured AI provider for an AI research plan.'}</label>
          <div>
            <label><input type="checkbox" checked={semantic} onChange={event => { setSemantic(event.target.checked); sessionStorage.setItem('aigal-semantic-consent', String(event.target.checked)); }} /> Search with semantic ranking</label>
            <div className="px-compose-actions">
              <label className="px-practice-select"><span>Practice</span>
                <select aria-label="Choose a practice" value={agent} onChange={event => setAgent(event.target.value as AgentId)}>
                  {agents.filter(item => item.id !== 'similar_cases').map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
                </select>
              </label>
              <button className="px-send" type="submit" aria-label="Ask" disabled={busy || aiAvailable === null || aiAvailable === false || !aiConsent}>{busy ? <Loader2 className="spin" size={16} /> : <ArrowUp size={18} />}</button>
            </div>
          </div>
        </form>
      </main>
    </div>
  );
}
