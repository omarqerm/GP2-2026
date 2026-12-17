// App settings. This plain JS frontend has no build step, so these act as the "env variables".

// Where the FastAPI backend lives. Empty string = same server that serves this page.
export const API_BASE_URL = "";

// Auth endpoints. Both should answer with { "access_token": "...", "token_type": "bearer" }.
// role is "seeker" (job seeker / student) or "recruiter".
export const LOGIN_PATH = "/auth/login";       // body: { email, password, role }
export const REGISTER_PATH = "/auth/register"; // body: { full_name, email, password, role, company_name }

// true = fake auth in the browser, no backend needed (for demos).
// Set to false once the backend has the two endpoints above.
export const MOCK_MODE = true;

// Demo accounts that always work in mock mode, one per role.
export const MOCK_USERS = [
  { email: "demo@cvinsight.jo", password: "demo1234", role: "seeker" },
  { email: "recruiter@cvinsight.jo", password: "demo1234", role: "recruiter" },
];

// Where to go after signing in or creating an account.
export const DASHBOARD_URL = "/dashboard.html";
