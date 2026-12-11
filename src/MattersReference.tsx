import { ArrowRight, FolderOpen } from 'lucide-react';

type Matter = { id:string; title:string; client:string; domain:string; status:string; updated_at?:string; created_at?:string };

type Props = {
  matters:Matter[];
  loaded:boolean;
  error:string;
  filter:string;
  tab:'All'|'Active'|'In review'|'Closed';
  onTab:(tab:Props['tab'])=>void;
  onFilter:(value:string)=>void;
  onSelect:(matter:Matter)=>void;
  onRetry:()=>void;
};

export default function MattersReference({matters,loaded,error,filter,tab,onTab,onFilter,onSelect,onRetry}:Props){
  const query = filter.toLowerCase().trim();
  const visible = matters.filter(matter => (tab === 'All' || matter.status === tab) && `${matter.title} ${matter.client} ${matter.domain}`.toLowerCase().includes(query));
  const recent = matters.slice(0, 4);
  return <div className="reference-content">
    <div className="reference-tabs" role="tablist" aria-label="Matter status">{(['All','Active','In review','Closed'] as const).map(item => <button key={item} role="tab" aria-selected={tab===item} className={tab===item?'active':''} onClick={() => onTab(item)}>{item}</button>)}</div>
    {error && <p className="reference-empty">{error} {matters.length ? 'Showing the last loaded list.' : ''}<button onClick={onRetry}>Retry</button></p>}
    <section className="reference-recent"><div className="reference-section-head"><div><h2>Recent matters</h2><p>{loaded ? 'Pick up a workspace' : 'Loading matters…'}</p></div></div><div className="reference-card-grid">{recent.map((matter, index) => <button className="reference-card" key={matter.id} onClick={() => onSelect(matter)}><span className={'reference-art art-'+(index%4)}><span><FolderOpen size={22}/></span></span><span className="reference-card-body"><small><FolderOpen size={12}/> {matter.domain}</small><strong>{matter.title}</strong><em>{matter.client}</em></span><span className="reference-card-foot"><span className="reference-avatar">{matter.client.slice(0,1).toUpperCase()}</span><span><strong>{matter.status}</strong><small>{matter.updated_at ? new Date(matter.updated_at).toLocaleDateString() : 'Local matter'}</small></span></span></button>)}{loaded && !recent.length && <p className="reference-empty">No matters yet.</p>}</div></section>
    <section className="reference-projects"><div className="reference-section-head"><div><h2>All matters</h2><p>{loaded ? `${visible.length} in this view` : 'Loading matters…'}</p></div></div><div className="reference-table-scroll"><table><thead><tr><th>Matter</th><th>Client</th><th>Status</th><th>Updated</th></tr></thead><tbody>{visible.map(matter => <tr key={matter.id} tabIndex={0} role="button" aria-label={`Open ${matter.title}`} onClick={() => onSelect(matter)} onKeyDown={event => { if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); onSelect(matter); } }}><td><FolderOpen size={16}/><strong>{matter.title}</strong></td><td>{matter.client}</td><td><span className="reference-status">{matter.status}</span></td><td>{matter.updated_at ? new Date(matter.updated_at).toLocaleDateString() : '—'}</td></tr>)}</tbody></table>{loaded && !visible.length && <p className="reference-empty">{query || tab !== 'All' ? 'No matters match this view.' : 'Create a matter to start a workspace.'}</p>}</div></section>
    <p className="reference-empty"><ArrowRight size={14}/> Open a matter to edit it, link documents, or start research.</p>
  </div>;
}
