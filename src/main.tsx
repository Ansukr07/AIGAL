import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App';
import GuidedWorkspace from './GuidedWorkspace';
import Landing from './Landing';
import './styles.css';
import './landing.css';
import './guided.css';
import './guided-overrides.css';
import './lawyer-dashboard.css';
import './public-dashboard.css';
import './lawyer-readable.css';
import './typography.css';
const isWorkspace = window.location.pathname.startsWith('/app');
document.body.classList.toggle('landing-body', !isWorkspace);
const path = window.location.pathname.replace(/\/+$/, '') || '/';
if (path === '/app/lawyer/research' && (window.location.pathname !== path || new URLSearchParams(window.location.search).has('workflow'))) {
  window.history.replaceState({}, '', path);
}
const isGuidedWorkspace = path.startsWith('/app/user') || path.startsWith('/app/lawyer/research/');
ReactDOM.createRoot(document.getElementById('root')!).render(<React.StrictMode>{isGuidedWorkspace ? <GuidedWorkspace/> : isWorkspace ? <App/> : <Landing/>}</React.StrictMode>);
