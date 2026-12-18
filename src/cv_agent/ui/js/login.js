// Login page: validation, submit, errors, redirect.
import { strings, applyStrings } from "./strings.js";
import { login, saveSession } from "./auth-service.js";
import * as ui from "./components.js";
import { DASHBOARD_URL } from "./config.js";

const email = document.getElementById("email");
const password = document.getElementById("password");
const submit = document.getElementById("submit");

applyStrings();
ui.renderAuthBrand(document.querySelector("[data-auth-brand]"));
ui.setupPasswordToggle(document.querySelector(".password__toggle"));
ui.setupThemeToggle(document.getElementById("theme-toggle"));

if (new URLSearchParams(location.search).get("expired")) ui.showBanner(strings.sessionExpired, "info");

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

  const remember = document.getElementById("remember").checked;
  ui.setLoading(submit, true, strings.signingIn);
  try {
    const session = await login(email.value.trim(), password.value, remember);
    saveSession(session, remember);
    window.location.href = DASHBOARD_URL;
  } catch (error) {
    ui.showBanner(strings.errors[error.message] || strings.errors.server);
    ui.setLoading(submit, false, strings.signIn);
  }
});

document.getElementById("forgot").addEventListener("click", (event) => {
  event.preventDefault();
  ui.showBanner(strings.forgotInfo, "info");
});

document.getElementById("google").addEventListener("click", () => {
  ui.showBanner(strings.errors.google, "info");
});
