// Sign-up page: validation, create account, then go straight to the dashboard.
import { strings, applyStrings } from "./strings.js";
import { register, saveSession } from "./auth-service.js";
import * as ui from "./components.js";
import { DASHBOARD_URL } from "./config.js";

const name = document.getElementById("name");
const company = document.getElementById("company");
const email = document.getElementById("email");
const password = document.getElementById("password");
const submit = document.getElementById("submit");

applyStrings();
ui.renderAuthBrand(document.querySelector("[data-auth-brand]"));
ui.setupPasswordToggle(document.querySelector(".password__toggle"));
ui.setupThemeToggle(document.getElementById("theme-toggle"));

// Job seeker / Recruiter switch: recruiters also give their company name.
const getRole = ui.setupRoleSwitch(document.querySelector(".role-switch"), (role) => {
  const recruiter = role === "recruiter";
  document.getElementById("company-field").hidden = !recruiter;
  document.getElementById("subtitle").textContent =
    recruiter ? strings.recruiterSignupSubtitle : strings.signupSubtitle;
  if (!recruiter) ui.setFieldError(company, "");
});

function validateName() {
  return ui.setFieldError(name, name.value.trim() ? "" : strings.errors.nameRequired);
}

function validateCompany() {
  if (getRole() !== "recruiter") return true;
  return ui.setFieldError(company, company.value.trim() ? "" : strings.errors.companyRequired);
}

function validateEmail() {
  const value = email.value.trim();
  if (!value) return ui.setFieldError(email, strings.errors.emailRequired);
  if (!ui.EMAIL_PATTERN.test(value)) return ui.setFieldError(email, strings.errors.emailInvalid);
  return ui.setFieldError(email, "");
}

function validatePassword() {
  if (!password.value) return ui.setFieldError(password, strings.errors.passwordRequired);
  if (password.value.length < 8) return ui.setFieldError(password, strings.errors.passwordShort);
  return ui.setFieldError(password, "");
}

const fields = [[name, validateName], [company, validateCompany], [email, validateEmail], [password, validatePassword]];
fields.forEach(([input, validate]) => ui.watchField(input, validate));

document.getElementById("signup-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  document.getElementById("banner").hidden = true;

  // Check every field, then focus the first one with a problem.
  const firstInvalid = fields.map(([input, validate]) => (validate() ? null : input)).find(Boolean);
  if (firstInvalid) return firstInvalid.focus();

  ui.setLoading(submit, true, strings.creatingAccount);
  try {
    const session = await register({
      fullName: name.value.trim(),
      email: email.value.trim(),
      password: password.value,
      role: getRole(),
      company: company.value.trim(),
    });
    saveSession(session, false);
    window.location.href = DASHBOARD_URL;
  } catch (error) {
    ui.showBanner(strings.errors[error.message] || strings.errors.server);
    ui.setLoading(submit, false, strings.createAccount);
  }
});

document.getElementById("google").addEventListener("click", () => {
  ui.showBanner(strings.errors.google, "info");
});
