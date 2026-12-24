// App settings. This plain JS frontend has no build step, so these act as the "env variables".

// Where the FastAPI backend lives. Empty string = same server that serves this page.
export const API_BASE_URL = "";

export const LOGIN_PATH = "/auth/login";       // body: { email, password, remember, code }
export const REGISTER_PATH = "/auth/register"; // body: { first_name, last_name, email, password, role, company_name }
export const LOGOUT_PATH = "/auth/logout";

// Where to go after signing in or creating an account.
export const DASHBOARD_URL = "/dashboard.html";
