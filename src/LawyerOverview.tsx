import { ArrowRight, ArrowUpRight, BookOpen, FileText, FolderOpen, Plus, Search, ShieldCheck, Sparkles } from 'lucide-react';

type Matter = { id:string; title:string; client:string; domain:string; status:string };
type Document = { id:string; name:string; size:number };
type Research = { id:string; query:string };

type Props = {
  matters:Matter[];
  documents:Document[];
  savedResearch:Research[];
  savedSourceCount:number;
  query:string;
  onQueryChange:(value:string)=>void;
  onResearch:(question?:string)=>void;
  onOpenMatter:(matter:Matter)=>void;
  onOpenMatters:()=>void;
  onOpenDocuments:()=>void;
  onOpenLibrary:()=>void;
  onNewMatter:()=>void;
};

export default function LawyerOverview({matters,documents,savedResearch,savedSourceCount,query,onQueryChange,onResearch,onOpenMatter,onOpenMatters,onOpenDocuments,onOpenLibrary,onNewMatter}:Props){
  const focus = matters[0];
  return <div className="practice-overview">
    <div className="practice-heading"><div><h1>Practice overview</h1><p>Your matters, evidence, and research in one place.</p></div><button className="practice-primary" onClick={onNewMatter}><Plus size={16}/> New matter</button></div>

    <div className="practice-workspace">
      <section className="practice-matter" aria-label="Matter in focus">
        <div className="practice-matter-bar"><span className="practice-status-dot"/><span>{focus?.id.startsWith('demo')?'SAMPLE MATTER':`MATTER ${focus?.id.slice(0,8).toUpperCase()||''}`}</span><span className="practice-matter-state">{focus?.status||'No matter selected'}</span></div>
        {focus?<div className="practice-matter-content"><span className="practice-overline">Matter in focus</span><h2>{focus.title}</h2><p className="practice-matter-intro">{focus.client} <span>·</span> {focus.domain} <span>·</span> India</p><div className="practice-matter-actions"><button onClick={()=>onOpenMatter(focus)}>Open matter <ArrowRight size={16}/></button><button onClick={()=>onResearch(`Prepare a research plan for ${focus.title}`)}>Start research <ArrowUpRight size={16}/></button></div><div className="practice-activity"><h3>Next steps</h3><div><span className="practice-activity-icon"><FolderOpen size={16}/></span><p><strong>Review the matter details</strong><small>Keep the client context together before researching.</small></p></div><div><span className="practice-activity-icon"><FileText size={16}/></span><p><strong>Add supporting documents</strong><small>Agreements, notices, and receipts can be stored locally.</small></p></div><div><span className="practice-activity-icon"><ShieldCheck size={16}/></span><p><strong>Check each legal source</strong><small>Research plans are previews until an advocate verifies sources.</small></p></div></div></div>:<div className="practice-matter-content"><span className="practice-overline">Get started</span><h2>Create your first matter</h2><p className="practice-matter-intro">Keep a client’s context, documents, and research together.</p><button className="practice-inline-action" onClick={onNewMatter}>Create a matter <ArrowRight size={16}/></button></div>}
      </section>

      <aside className="practice-assistant" aria-label="Research assistant"><div className="practice-assistant-head"><span className="practice-assistant-mark"><Sparkles size={17}/></span><div><strong>AIGAL Research</strong><small>Planning preview</small></div></div><div className="practice-assistant-body"><span className="practice-overline">Ask about a matter</span><h2>What should we look into?</h2><p>Describe an issue to prepare research steps. Legal conclusions and citations need advocate review.</p><label className="practice-prompt"><span className="sr-only">Research question</span><textarea value={query} onChange={event=>onQueryChange(event.target.value)} placeholder="e.g. What provisions apply to a delayed possession claim?"/></label><button className="practice-primary practice-research-button" onClick={()=>onResearch(query)}>Open research <ArrowUpRight size={16}/></button></div><div className="practice-assistant-foot"><ShieldCheck size={15}/> Preview only · Verify sources before use</div></aside>
    </div>

    <div className="practice-summary" aria-label="Workspace summary"><button onClick={onOpenMatters}><span><FolderOpen size={17}/> Matters</span><strong>{matters.length}</strong><ArrowRight size={15}/></button><button onClick={onOpenDocuments}><span><FileText size={17}/> Documents</span><strong>{documents.length}</strong><ArrowRight size={15}/></button><button onClick={onOpenLibrary}><span><BookOpen size={17}/> Saved items</span><strong>{savedResearch.length+savedSourceCount}</strong><ArrowRight size={15}/></button></div>

    <div className="practice-lower"><section className="practice-list"><div className="practice-section-head"><div><h2>Recent matters</h2><p>Open a workspace and continue where you left off.</p></div><button onClick={onOpenMatters}>View all <ArrowRight size={15}/></button></div>{matters.slice(0,4).map(matter=><button className="practice-matter-row" key={matter.id} onClick={()=>onOpenMatter(matter)}><span className="practice-row-symbol"><FolderOpen size={18}/></span><span className="practice-row-copy"><strong>{matter.title}</strong><small>{matter.client} · {matter.domain}</small></span><span className="practice-row-status">{matter.status}</span><ArrowUpRight size={16}/></button>)}{matters.length===0&&<div className="practice-list-empty">No matters yet. <button onClick={onNewMatter}>Create your first matter</button></div>}</section><section className="practice-shortcuts"><div className="practice-section-head"><div><h2>Workspace tools</h2><p>Pick up the next piece of work.</p></div></div><button onClick={onOpenDocuments}><FileText size={19}/><span><strong>Document library</strong><small>Upload and organize case files</small></span><ArrowUpRight size={16}/></button><button onClick={onOpenLibrary}><BookOpen size={19}/><span><strong>Saved library</strong><small>Research plans and source entries</small></span><ArrowUpRight size={16}/></button><button onClick={()=>onResearch()}><Search size={19}/><span><strong>New research</strong><small>Turn a question into a review plan</small></span><ArrowUpRight size={16}/></button></section></div>
  </div>;
}
