import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App';
import Landing from './Landing';
import './styles.css';
import './landing.css';
const isWorkspace = window.location.pathname.startsWith('/app');
document.body.classList.toggle('landing-body', !isWorkspace);
ReactDOM.createRoot(document.getElementById('root')!).render(<React.StrictMode>{isWorkspace ? <App/> : <Landing/>}</React.StrictMode>);
