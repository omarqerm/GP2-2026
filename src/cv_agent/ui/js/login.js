// Login page: validation, submit, errors, redirect.
import { strings, applyStrings } from "./strings.js";
import { login, saveSession } from "./auth-service.js";
import * as ui from "./components.js";
import { DASHBOARD_URL } from "./config.js";

const email = document.getElementById("email");
const password = document.getElementById("password");
const codeField = document.getElementById("code-field");
const code = document.getElementById("code");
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

// The code field only appears for accounts that use two-factor login.
function askForCode() {
  codeField.hidden = false;
  code.focus();
}

function forgetCode() {
  codeField.hidden = true;
  code.value = "";
  ui.setFieldError(code, "");
}

ui.watchField(email, validateEmail);
email.addEventListener("input", forgetCode); // another account may not need a code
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

  if (!codeField.hidden && !code.value.trim()) {
    ui.setFieldError(code, strings.errors.codeRequired);
    return code.focus();
  }

  const remember = document.getElementById("remember").checked;
  ui.setLoading(submit, true, strings.signingIn);
  try {
    const session = await login(email.value.trim(), password.value, remember, code.value.trim());
    saveSession(session, remember);
    window.location.href = DASHBOARD_URL;
  } catch (error) {
    ui.setLoading(submit, false, strings.signIn);
    if (error.message === "codeRequired") return askForCode();
    if (error.message === "codeWrong") {
      ui.setFieldError(code, strings.errors.codeWrong);
      return code.select();
    }
    ui.showBanner(strings.errors[error.message] || strings.errors.server);
  }
});

document.getElementById("forgot").addEventListener("click", (event) => {
  event.preventDefault();
  ui.showBanner(strings.forgotInfo, "info");
});

document.getElementById("google").addEventListener("click", () => {
  ui.showBanner(strings.errors.google, "info");
});
