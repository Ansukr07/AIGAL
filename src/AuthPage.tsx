import { FormEvent, useEffect, useId, useState } from 'react';
import { Eye, EyeOff, Loader2 } from 'lucide-react';
import { AigalMark } from './Landing';
import { AuthError, demoAccounts, ensureDemoAccounts, safeNext, signIn, signInDemo, signUp, type WorkspaceRole } from './session';

type Mode = 'signin' | 'signup';

const emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export default function AuthPage({ mode }: { mode: Mode }) {
  const formId = useId();
  const signingIn = mode === 'signin';
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [role, setRole] = useState<WorkspaceRole>('advocate');
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [demoBusy, setDemoBusy] = useState('');

  useEffect(() => {
    document.title = signingIn ? 'Sign in — AIGAL' : 'Create account — AIGAL';
    if (signingIn) void ensureDemoAccounts();
  }, [signingIn]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmedName = name.trim();
    const trimmedEmail = email.trim();
    if (!signingIn && trimmedName.length < 2) {
      setError('Enter the name you want on this workspace.');
      return;
    }
    if (!emailPattern.test(trimmedEmail)) {
      setError('Enter a valid email address.');
      return;
    }
    if (password.length < 8) {
      setError('Use a password of at least 8 characters.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      const session = signingIn
        ? await signIn(trimmedEmail, password)
        : await signUp({ name: trimmedName, email: trimmedEmail, password, role });
      const next = safeNext(new URLSearchParams(window.location.search).get('next'), session.role);
      window.location.assign(next);
    } catch (cause) {
      setError(cause instanceof AuthError ? cause.message : 'Could not save this account in the browser.');
      setBusy(false);
    }
  }

  async function enterDemo(email: string) {
    setDemoBusy(email);
    setError('');
    try {
      const session = await signInDemo(email);
      window.location.assign(safeNext(null, session.role));
    } catch (cause) {
      setError(cause instanceof AuthError ? cause.message : 'Could not open the demo account.');
      setDemoBusy('');
    }
  }

  return (
    <div className="auth-page">
      <aside className="auth-aside">
        <a className="auth-brand" href="/"><AigalMark />AIGAL</a>
        <div className="auth-aside-copy">
          <h1>{signingIn ? 'Return to the work.' : 'Open a workspace on this device.'}</h1>
          <span className="auth-rule" aria-hidden="true" />
          <p>Purpose-built for understanding and practicing law. Your account stays in this browser and opens the workspace you choose.</p>
        </div>
        <dl className="auth-points">
          <div>
            <dt>Advocate</dt>
            <dd>Matters, research, and the documents that belong with them.</dd>
          </div>
          <div>
            <dt>Public guidance</dt>
            <dd>A clearer starting point for a legal question.</dd>
          </div>
        </dl>
      </aside>
      <main className="auth-panel">
        <form className="auth-form" onSubmit={submit} noValidate>
          <h2>{signingIn ? 'Sign in' : 'Create an account'}</h2>
          <p>{signingIn ? 'Use the email and password saved on this device.' : 'Choose the workspace this account should open.'}</p>
          {!signingIn && (
            <label htmlFor={`${formId}-name`}>
              Full name
              <input id={`${formId}-name`} name="name" autoComplete="name" value={name} onChange={event => setName(event.target.value)} required minLength={2} maxLength={80} />
            </label>
          )}
          <label htmlFor={`${formId}-email`}>
            Email
            <input id={`${formId}-email`} name="email" type="email" autoComplete={signingIn ? 'username' : 'email'} inputMode="email" value={email} onChange={event => setEmail(event.target.value)} required maxLength={120} />
          </label>
          <label htmlFor={`${formId}-password`}>
            Password
            <span className="auth-password">
              <input id={`${formId}-password`} name="password" type={showPassword ? 'text' : 'password'} autoComplete={signingIn ? 'current-password' : 'new-password'} value={password} onChange={event => setPassword(event.target.value)} required minLength={8} maxLength={128} />
              <button type="button" aria-label={showPassword ? 'Hide password' : 'Show password'} aria-pressed={showPassword} onClick={() => setShowPassword(value => !value)}>
                {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
              </button>
            </span>
          </label>
          {!signingIn && (
            <fieldset className="auth-role">
              <legend>Workspace</legend>
              <label className={role === 'advocate' ? 'selected' : ''}>
                <input type="radio" name="role" value="advocate" checked={role === 'advocate'} onChange={() => setRole('advocate')} />
                Advocate
              </label>
              <label className={role === 'public' ? 'selected' : ''}>
                <input type="radio" name="role" value="public" checked={role === 'public'} onChange={() => setRole('public')} />
                Public guidance
              </label>
            </fieldset>
          )}
          {error && <p className="auth-error" role="alert">{error}</p>}
          <button className="auth-submit" type="submit" disabled={busy || !!demoBusy}>
            {busy && <Loader2 size={16} className="spin" aria-hidden="true" />}
            {busy ? (signingIn ? 'Signing in…' : 'Creating account…') : (signingIn ? 'Sign in' : 'Create account')}
          </button>
          {signingIn && (
            <div className="auth-demos">
              <p>Open a demo workspace</p>
              {demoAccounts.map(account => (
                <button key={account.email} type="button" className="auth-demo" disabled={busy || !!demoBusy} onClick={() => enterDemo(account.email)}>
                  <strong>{demoBusy === account.email ? 'Opening…' : account.role === 'advocate' ? 'Advocate' : 'Public guidance'}</strong>
                  <span>{account.name}</span>
                  <span>{account.email} · {account.password}</span>
                </button>
              ))}
            </div>
          )}
          <p className="auth-switch">
            {signingIn ? 'New to AIGAL?' : 'Already have an account?'}{' '}
            <a href={signingIn ? `/signup${window.location.search}` : `/login${window.location.search}`}>{signingIn ? 'Create an account' : 'Sign in'}</a>
          </p>
        </form>
      </main>
    </div>
  );
}
