import { API_BASE_URL, LOGIN_PATH, LOGOUT_PATH, REGISTER_PATH } from "./config.js";

const TOKEN_KEY = "cvinsight_token";
const USER_KEY = "cvinsight_user";

// Errors carry a key from strings.errors. "codeRequired" means the account uses two-factor.
const LOGIN_ERRORS = {
  two_factor_required: "codeRequired",
  invalid_two_factor_code: "codeWrong",
  account_locked: "locked",
};

export async function login(email, password, remember, code) {
  const res = await post(LOGIN_PATH, { email, password, remember, code: code || null });
  if (!res.ok) {
    const problem = (await res.clone().json().catch(() => null))?.error?.code;
    if (LOGIN_ERRORS[problem]) throw new Error(LOGIN_ERRORS[problem]);
  }
  if (res.status === 400 || res.status === 401 || res.status === 422) throw new Error("credentials");
  if (res.status === 403) throw new Error("disabled");
  return readSession(res);
}

export async function register({ firstName, lastName, email, password, role, company }) {
  const res = await post(REGISTER_PATH, {
    first_name: firstName,
    last_name: lastName,
    email,
    password,
    role,
    company_name: company || null,
  });
  if (res.status === 409) throw new Error("emailTaken");
  if (res.status === 422) throw new Error("signupInvalid");
  if (res.status === 429) throw new Error("tooMany");
  return readSession(res);
}

export async function logout() {
  const token = getToken();
  clearSession();
  if (!token) return;
  try {
    await fetch(API_BASE_URL + LOGOUT_PATH, { method: "POST", headers: { Authorization: `Bearer ${token}` } });
  } catch {
    // already signed out on this side
  }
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

async function readSession(res) {
  if (res.status === 429) throw new Error("tooMany");
  if (!res.ok) throw new Error("server");
  const data = await res.json();
  return { token: data.access_token, user: data.user };
}

// "Remember me" uses localStorage; otherwise the session ends with the tab.
export function saveSession({ token, user }, remember) {
  clearSession();
  const storage = remember ? localStorage : sessionStorage;
  storage.setItem(TOKEN_KEY, token);
  storage.setItem(USER_KEY, JSON.stringify(user));
}

export function getToken() {
  return sessionStorage.getItem(TOKEN_KEY) || localStorage.getItem(TOKEN_KEY) || "";
}

export function getUser() {
  try {
    return JSON.parse(sessionStorage.getItem(USER_KEY) || localStorage.getItem(USER_KEY) || "null");
  } catch {
    return null;
  }
}

export function updateUser(user) {
  const storage = sessionStorage.getItem(TOKEN_KEY) ? sessionStorage : localStorage;
  storage.setItem(USER_KEY, JSON.stringify(user));
}

export function getRole() {
  return getUser()?.role || "job_seeker";
}

export function clearSession() {
  for (const storage of [sessionStorage, localStorage]) {
    storage.removeItem(TOKEN_KEY);
    storage.removeItem(USER_KEY);
  }
}
