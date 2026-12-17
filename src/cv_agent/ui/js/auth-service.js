// Talks to the backend for login and sign-up. Pages never call fetch() directly.
import { API_BASE_URL, LOGIN_PATH, REGISTER_PATH, MOCK_MODE, MOCK_USERS } from "./config.js";

const TOKEN_KEY = "cvinsight_token";
const ROLE_KEY = "cvinsight_role";
const MOCK_USERS_KEY = "cvinsight_mock_users";

// role is "seeker" (job seeker / student) or "recruiter".
// Both functions return { token, role }, or throw an Error whose message is a key in
// strings.errors: "credentials", "roleMismatch", "emailTaken", "network" or "server".

export async function login(email, password, role) {
  if (MOCK_MODE) return mockLogin(email, password, role);
  const res = await post(LOGIN_PATH, { email, password, role });
  if (res.status === 400 || res.status === 401) throw new Error("credentials");
  if (res.status === 403) throw new Error("roleMismatch");
  return readSession(res, role);
}

export async function register({ fullName, email, password, role, company }) {
  if (MOCK_MODE) return mockRegister({ fullName, email, password, role, company });
  const res = await post(REGISTER_PATH, { full_name: fullName, email, password, role, company_name: company || null });
  if (res.status === 409) throw new Error("emailTaken");
  return readSession(res, role);
}

async function post(path, body) {
  try {
    return await fetch(API_BASE_URL + path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch {
    throw new Error("network");
  }
}

async function readSession(res, role) {
  if (!res.ok) throw new Error("server");
  const data = await res.json();
  return { token: data.access_token, role: data.role || role };
}

// ---------- Mock mode: accounts are kept in this browser only ----------

const wait = () => new Promise((resolve) => setTimeout(resolve, 900));
const mockUsers = () => JSON.parse(localStorage.getItem(MOCK_USERS_KEY) || "[]");

async function mockLogin(email, password, role) {
  await wait();
  const user = [...MOCK_USERS, ...mockUsers()].find(
    (u) => u.email === email.toLowerCase() && u.password === password,
  );
  if (!user) throw new Error("credentials");
  if (user.role !== role) throw new Error("roleMismatch");
  return { token: "mock-jwt-token", role };
}

async function mockRegister({ fullName, email, password, role, company }) {
  await wait();
  const users = mockUsers();
  email = email.toLowerCase();
  if ([...MOCK_USERS, ...users].some((u) => u.email === email)) throw new Error("emailTaken");
  users.push({ fullName, email, password, role, company });
  localStorage.setItem(MOCK_USERS_KEY, JSON.stringify(users));
  return { token: "mock-jwt-token", role };
}

// ---------- Session storage ----------
// "Remember me" keeps the session after the browser closes (localStorage);
// otherwise it only lives for this tab (sessionStorage).

export function saveSession({ token, role }, remember) {
  const storage = remember ? localStorage : sessionStorage;
  storage.setItem(TOKEN_KEY, token);
  storage.setItem(ROLE_KEY, role);
}

export function getRole() {
  return sessionStorage.getItem(ROLE_KEY) || localStorage.getItem(ROLE_KEY) || "seeker";
}
