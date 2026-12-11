export type WorkspaceRole = 'advocate' | 'public';

export type Session = {
  name: string;
  email: string;
  role: WorkspaceRole;
};

type StoredAccount = Session & {
  salt: string;
  hash: string;
};

const ACCOUNTS_KEY = 'aigal-accounts';
const SESSION_KEY = 'aigal-session';

export class AuthError extends Error {
  constructor(message: string) {
    super(message);
    this.name = 'AuthError';
  }
}

function readAccounts(): StoredAccount[] {
  try {
    const parsed = JSON.parse(localStorage.getItem(ACCOUNTS_KEY) || '[]') as unknown;
    if (!Array.isArray(parsed)) return [];
    return parsed.filter((item): item is StoredAccount => {
      if (!item || typeof item !== 'object') return false;
      const account = item as StoredAccount;
      return typeof account.email === 'string' && typeof account.hash === 'string' && typeof account.salt === 'string' && typeof account.name === 'string' && (account.role === 'advocate' || account.role === 'public');
    });
  } catch {
    return [];
  }
}

function writeAccounts(accounts: StoredAccount[]) {
  localStorage.setItem(ACCOUNTS_KEY, JSON.stringify(accounts));
}

export function currentSession(): Session | null {
  try {
    const parsed = JSON.parse(localStorage.getItem(SESSION_KEY) || 'null') as Session | null;
    if (!parsed || typeof parsed.email !== 'string' || typeof parsed.name !== 'string') return null;
    if (parsed.role !== 'advocate' && parsed.role !== 'public') return null;
    return { name: parsed.name, email: parsed.email, role: parsed.role };
  } catch {
    return null;
  }
}

export function signOut() {
  localStorage.removeItem(SESSION_KEY);
}

export function homeFor(role: WorkspaceRole) {
  return role === 'advocate' ? '/app/lawyer' : '/app/user';
}

export type DemoAccount = Session & { password: string };

const DEMO_SALT = 'aigal-demo-account';

export const demoAccounts: DemoAccount[] = [
  { name: 'Adv. Meera Iyer', email: 'advocate@aigal.demo', password: 'Advocate1', role: 'advocate' },
  { name: 'Arun Das', email: 'visitor@aigal.demo', password: 'Visitor1', role: 'public' },
];

export async function ensureDemoAccounts() {
  const preserved = readAccounts().filter(account => !demoAccounts.some(demo => demo.email === account.email));
  const seeded = await Promise.all(demoAccounts.map(async demo => ({
    name: demo.name,
    email: demo.email,
    role: demo.role,
    salt: DEMO_SALT,
    hash: await digest(DEMO_SALT, demo.password),
  })));
  writeAccounts([...seeded, ...preserved]);
}

export async function signInDemo(email: string) {
  const demo = demoAccounts.find(account => account.email === email);
  if (!demo) throw new AuthError('That demo account is not available.');
  await ensureDemoAccounts();
  return signIn(demo.email, demo.password);
}

export function safeNext(value: string | null, role: WorkspaceRole) {
  if (!value || value.includes('\\') || value.includes('://') || value.startsWith('//')) return homeFor(role);
  if (value !== '/app' && !value.startsWith('/app/')) return homeFor(role);
  return value;
}

function remember(account: StoredAccount) {
  const session: Session = { name: account.name, email: account.email, role: account.role };
  localStorage.setItem(SESSION_KEY, JSON.stringify(session));
  return session;
}

async function digest(salt: string, password: string) {
  const bytes = new TextEncoder().encode(`${salt}:${password}`);
  const hash = await crypto.subtle.digest('SHA-256', bytes);
  return [...new Uint8Array(hash)].map(part => part.toString(16).padStart(2, '0')).join('');
}

function sameSecret(left: string, right: string) {
  if (left.length !== right.length) return false;
  let mismatch = 0;
  for (let index = 0; index < left.length; index += 1) mismatch |= left.charCodeAt(index) ^ right.charCodeAt(index);
  return mismatch === 0;
}

function salt() {
  const bytes = new Uint8Array(16);
  crypto.getRandomValues(bytes);
  return [...bytes].map(part => part.toString(16).padStart(2, '0')).join('');
}

export async function signIn(email: string, password: string) {
  const account = readAccounts().find(item => item.email === email.trim().toLowerCase());
  const hash = account ? await digest(account.salt, password) : await digest('missing', password);
  if (!account || !sameSecret(account.hash, hash)) throw new AuthError('That email and password do not match an account on this device.');
  return remember(account);
}

export async function signUp(input: { name: string; email: string; password: string; role: WorkspaceRole }) {
  const email = input.email.trim().toLowerCase();
  const accounts = readAccounts();
  if (accounts.some(item => item.email === email)) throw new AuthError('An account with this email already exists on this device. Sign in instead.');
  const accountSalt = salt();
  const account: StoredAccount = {
    name: input.name.trim(),
    email,
    role: input.role,
    salt: accountSalt,
    hash: await digest(accountSalt, input.password),
  };
  writeAccounts([account, ...accounts]);
  return remember(account);
}
