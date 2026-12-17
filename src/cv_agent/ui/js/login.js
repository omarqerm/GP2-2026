// Login page: validation, submit, errors, redirect.
import { strings, applyStrings } from "./strings.js";
import { login, saveSession } from "./auth-service.js";
import * as ui from "./components.js";
import { MOCK_MODE, DASHBOARD_URL } from "./config.js";

const email = document.getElementById("email");
const password = document.getElementById("password");
const submit = document.getElementById("submit");

applyStrings();
ui.renderAuthBrand(document.querySelector("[data-auth-brand]"));
ui.setupPasswordToggle(document.querySelector(".password__toggle"));
ui.setupThemeToggle(document.getElementById("theme-toggle"));

// Job seeker / Recruiter switch: only the subtitle changes on this page.
const getRole = ui.setupRoleSwitch(document.querySelector(".role-switch"), (role) => {
  document.getElementById("subtitle").textContent =
    role === "recruiter" ? strings.recruiterLoginSubtitle : strings.loginSubtitle;
});

if (MOCK_MODE) {
  const hint = document.getElementById("demo-hint");
  hint.textContent = strings.demoHint;
  hint.hidden = false;
}

function validateEmail() {
  const value = email.value.trim();
  if (!value) return ui.setFieldError(email, strings.errors.emailRequired);
  if (!ui.EMAIL_PATTERN.test(value)) return ui.setFieldError(email, strings.errors.emailInvalid);
  return ui.setFieldError(email, "");
}

function validatePassword() {
  return ui.setFieldError(password, password.value ? "" : strings.errors.passwordRequired);
}

ui.watchField(email, validateEmail);
ui.watchField(password, validatePassword);

document.getElementById("login-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  document.getElementById("banner").hidden = true;

  const emailOk = validateEmail();
  const passwordOk = validatePassword();
  if (!emailOk || !passwordOk) {
    (emailOk ? password : email).focus();
    return;
  }

  ui.setLoading(submit, true, strings.signingIn);
  try {
    const session = await login(email.value.trim(), password.value, getRole());
    saveSession(session, document.getElementById("remember").checked);
    window.location.href = DASHBOARD_URL;
  } catch (error) {
    ui.showBanner(strings.errors[error.message] || strings.errors.server);
    ui.setLoading(submit, false, strings.signIn);
  }
});

document.getElementById("google").addEventListener("click", () => {
  ui.showBanner(strings.errors.google, "info");
});
