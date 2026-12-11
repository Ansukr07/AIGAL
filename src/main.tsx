import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App';
import GuidedWorkspace from './GuidedWorkspace';
import Landing from './Landing';
import AuthPage from './AuthPage';
import ResearchChat from './ResearchChat';
import { currentSession, safeNext } from './session';
import './styles.css';
import './landing.css';
import './guided.css';
import './guided-overrides.css';
import './lawyer-dashboard.css';
import './command-dashboard.css';
import './matters-reference.css';
import './research-reference.css';
import './contrast.css';
import './public-dashboard.css';
import './lawyer-readable.css';
import './typography.css';
import './motion.css';
import './auth.css';
import './lawyer-research.css';
import './research-chat.css';
const path = window.location.pathname.replace(/\/+$/, '') || '/';
const isAuth = path === '/login' || path === '/signin' || path === '/signup';
const isWorkspace = path.startsWith('/app');
const session = currentSession();
if (path === '/app/lawyer/research' && (window.location.pathname !== path || new URLSearchParams(window.location.search).has('workflow'))) {
  window.history.replaceState({}, '', path);
}
if (isAuth && session) {
  window.location.replace(safeNext(new URLSearchParams(window.location.search).get('next'), session.role));
} else if (isWorkspace && !session) {
  window.location.replace(`/login?next=${encodeURIComponent(window.location.pathname + window.location.search)}`);
} else {
  document.body.classList.toggle('landing-body', !isWorkspace && !isAuth);
  document.body.classList.toggle('auth-body', isAuth);
  const isResearchChat = path === '/app/lawyer/research';
  const isGuidedWorkspace = path.startsWith('/app/user') || (path.startsWith('/app/lawyer/research') && !isResearchChat);
  ReactDOM.createRoot(document.getElementById('root')!).render(<React.StrictMode>{isAuth ? <AuthPage mode={path === '/signup' ? 'signup' : 'signin'} /> : isResearchChat ? <ResearchChat/> : isGuidedWorkspace ? <GuidedWorkspace/> : isWorkspace ? <App/> : <Landing/>}</React.StrictMode>);
}
requestAnimationFrame(() => requestAnimationFrame(() => document.documentElement.classList.add('app-ready')));
