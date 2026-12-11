import { ArrowRight, ArrowUpRight, BookOpen, Calendar, FileText, FolderOpen, Plus, Search, Sparkles, Users } from 'lucide-react';

type Matter = { id:string; title:string; client:string; domain:string; status:string; created_at?:string };
type Document = { id:string; name:string; size:number; matter_id?:string|null };
type Research = { id:string; query:string };
type Semantic = { indexedPages:number; totalPages:number; providerConfigured:boolean };

type Props = {
  matters:Matter[];
  documents:Document[];
  savedResearch:Research[];
  savedSourceCount:number;
  leadCount:number;
  loaded:boolean;
  semantic:Semantic|null;
  aiConnected:boolean;
  query:string;
  onQueryChange:(value:string)=>void;
  onResearch:(question?:string)=>void;
  onOpenMatter:(matter:Matter)=>void;
  onOpenMatters:()=>void;
  onOpenDocuments:()=>void;
  onOpenLibrary:()=>void;
  onOpenLeads:()=>void;
  onNewMatter:()=>void;
};

function activity(matters:Matter[]){
  const counts = Array.from({length:30}, () => 0);
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  for (const matter of matters) {
    if (!matter.created_at) continue;
    const created = new Date(matter.created_at);
    if (Number.isNaN(created.getTime())) continue;
    const diff = Math.floor((today.getTime() - created.getTime()) / 86400000);
    if (diff >= 0 && diff < 30) counts[29 - diff] += 1;
  }
  const max = Math.max(1, ...counts);
  return {heights: counts.map(count => Math.round((count / max) * 93)), max: Math.max(...counts)};
}

export default function LawyerOverview({matters,documents,savedResearch,savedSourceCount,leadCount,loaded,semantic,aiConnected,query,onQueryChange,onResearch,onOpenMatter,onOpenMatters,onOpenDocuments,onOpenLibrary,onOpenLeads,onNewMatter}:Props){
  const chart = activity(matters);
  const bars = chart.heights;
  const hasActivity = chart.max > 0;
  const review = matters.filter(matter => matter.status === 'In review');
  const unlinked = documents.filter(document => !document.matter_id);
  const count = (value:number) => loaded ? String(value) : '—';
  const today = new Date().toLocaleDateString(undefined, {day:'numeric', month:'short', year:'numeric'});
  return <div className="command-dashboard">
    <div className="command-heading"><div><h1>Practice overview</h1><p>Matters, documents, and research from this workspace.</p></div><div className="command-heading-actions"><span className="command-date"><Calendar size={14}/>{today}</span><button className="command-black-button" onClick={onNewMatter}><Plus size={15}/> New matter</button></div></div>
    <div className="command-metrics">
      <button className="command-metric" onClick={onOpenMatters}><span className="command-metric-title"><span className="command-metric-icon"><FolderOpen size={14}/></span> Matters</span><strong>{count(matters.length)}</strong><small>{loaded ? `${matters.filter(matter => matter.status === 'Active').length} active` : 'Waiting for the workspace'}</small></button>
      <button className="command-metric" onClick={onOpenDocuments}><span className="command-metric-title"><span className="command-metric-icon"><FileText size={14}/></span> Documents</span><strong>{count(documents.length)}</strong><small>{loaded ? `${unlinked.length} not linked to a matter` : 'Waiting for the workspace'}</small></button>
      <button className="command-metric" onClick={onOpenLibrary}><span className="command-metric-title"><span className="command-metric-icon"><BookOpen size={14}/></span> Saved items</span><strong>{count(savedResearch.length + savedSourceCount)}</strong><small>{semantic ? `Semantic index ${semantic.indexedPages}/${semantic.totalPages}` : 'Semantic index not loaded'}</small></button>
      <button className="command-metric" onClick={onOpenLeads}><span className="command-metric-title"><span className="command-metric-icon"><Users size={14}/></span> Leads</span><strong>{count(leadCount)}</strong><small>{aiConnected ? 'Text model configured' : 'Text model not configured'}</small></button>
    </div>
    <div className="command-primary-grid">
      <section className="command-panel command-activity-panel"><div className="command-panel-heading"><div><h2>Matter activity</h2><p>Matters created in the last 30 days</p></div><span className="command-panel-chip">Local records</span></div>{hasActivity ? <><div className="command-chart-legend"><span><i/> Earlier</span><span><i/> Latest day with a matter</span></div><div className="command-chart"><div className="command-chart-axis"><span>{chart.max}</span><span>0</span></div><div className="command-chart-plot"><div className="command-chart-bars">{bars.map((height, index) => <span key={index} style={{height:`${Math.max(height, 8)}%`}}>{height > 0 && <i style={{height:'100%'}}/>}</span>)}</div><div className="command-chart-days"><span>30d</span><span>Today</span></div></div></div><p className="command-chart-caption">Each bar is a day. Height follows how many matters were created.</p></> : <div className="command-chart-empty"><div><strong>No matter history yet</strong><p>Create a matter and it will show up here.</p><button onClick={onNewMatter}>Create a matter</button></div></div>}</section>
      <section className="command-panel command-attention-panel"><div className="command-panel-heading"><div><h2>Needs a look</h2><p>Items waiting in this workspace</p></div><button onClick={onOpenMatters}>View matters <ArrowRight size={13}/></button></div><div className="command-attention-list">{review.map(matter => <div className="command-attention-item" key={matter.id}><span className="command-item-icon"><FolderOpen size={15}/></span><span><strong>{matter.title}</strong><small>{matter.client} · In review</small></span><button onClick={() => onOpenMatter(matter)}>Open</button></div>)}{unlinked.slice(0, 3).map(document => <div className="command-attention-item" key={document.id}><span className="command-item-icon"><FileText size={15}/></span><span><strong>{document.name}</strong><small>Not linked to a matter</small></span><button onClick={onOpenDocuments}>Open</button></div>)}{loaded && review.length === 0 && unlinked.length === 0 && <p className="command-empty">Nothing is waiting. New matters and unlinked documents will appear here.</p>}{!loaded && <p className="command-empty">Loading workspace records…</p>}</div></section>
    </div>
    <div className="command-secondary-grid">
      <section className="command-panel"><div className="command-panel-heading"><div><h2>Recent research</h2><p>Saved plans from this workspace</p></div><button onClick={onOpenLibrary}>Library <ArrowRight size={13}/></button></div><div className="command-recent-list">{savedResearch.slice(0, 4).map(item => <button key={item.id} onClick={() => onResearch(item.query)}><span className="command-item-icon"><Search size={15}/></span><span><strong>{item.query}</strong><small>Research plan · unverified</small></span><ArrowUpRight size={15}/></button>)}{loaded && savedResearch.length === 0 && <p className="command-empty">No saved research yet. <button onClick={() => onResearch()}>Start a plan</button></p>}</div></section>
      <section className="command-panel"><div className="command-panel-heading"><div><h2>Recent matters</h2><p>Open a workspace and continue</p></div><button onClick={onOpenMatters}>View all <ArrowRight size={13}/></button></div>{matters.length ? <div className="command-matter-table"><div className="command-table-head"><span>Matter</span><span>Client</span><span>Status</span></div>{matters.slice(0, 5).map(matter => <button key={matter.id} onClick={() => onOpenMatter(matter)}><span><FolderOpen size={14}/><strong>{matter.title}</strong></span><span>{matter.client}</span><span className="command-status">{matter.status}</span></button>)}</div> : <p className="command-empty">{loaded ? 'No matters yet. ' : 'Loading matters… '}{loaded && <button onClick={onNewMatter}>Create your first matter</button>}</p>}</section>
    </div>
    <form className="command-research-strip" onSubmit={event => {event.preventDefault(); onResearch(query);}}><div className="command-research-copy"><span className="command-research-symbol"><Sparkles size={16}/></span><div><h2>Research</h2><p>{semantic?.providerConfigured ? 'Keyword search is local. Semantic ranking needs your consent in research.' : 'Keyword search is local. Add an embedding key to enable semantic ranking.'}</p></div></div><label><Search size={14}/><input value={query} onChange={event => onQueryChange(event.target.value)} placeholder="Describe an issue to research" aria-label="Research question"/></label><button className="command-black-button" type="submit">Open research <ArrowUpRight size={14}/></button></form>
  </div>;
}
