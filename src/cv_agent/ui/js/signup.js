// Sign-up page: validation, create account, then go straight to the dashboard.
import { strings, applyStrings } from "./strings.js";
import { register, saveSession } from "./auth-service.js";
import * as ui from "./components.js";
import { DASHBOARD_URL } from "./config.js";
import { passwordIsStrong } from "./password.js";

const firstName = document.getElementById("first-name");
const lastName = document.getElementById("last-name");
const company = document.getElementById("company");
const email = document.getElementById("email");
const password = document.getElementById("password");
const submit = document.getElementById("submit");

applyStrings();
ui.renderAuthBrand(document.querySelector("[data-auth-brand]"));
ui.setupPasswordToggle(document.querySelector(".password__toggle"));
ui.setupThemeToggle(document.getElementById("theme-toggle"));

const SUBTITLES = {
  job_seeker: strings.signupSubtitle,
  hr_manager: strings.recruiterSignupSubtitle,
  integrator: strings.integratorSignupSubtitle,
};

// HR managers must give their company; developers may.
const getRole = ui.setupRoleSwitch(document.querySelector(".role-switch"), (role) => {
  document.getElementById("company-field").hidden = role === "job_seeker";
  document.querySelector('label[for="company"]').textContent =
    role === "hr_manager" ? strings.companyLabel : strings.companyOptionalLabel;
  document.getElementById("subtitle").textContent = SUBTITLES[role];
  ui.setFieldError(company, "");
});

const required = (input, message) => () => ui.setFieldError(input, input.value.trim() ? "" : message);
const validateFirst = required(firstName, strings.errors.firstNameRequired);
const validateLast = required(lastName, strings.errors.lastNameRequired);

function validateCompany() {
  if (getRole() !== "hr_manager") return true;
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
  if (!passwordIsStrong(password.value)) return ui.setFieldError(password, strings.errors.passwordWeak);
  return ui.setFieldError(password, "");
}

const fields = [
  [firstName, validateFirst],
  [lastName, validateLast],
  [company, validateCompany],
  [email, validateEmail],
  [password, validatePassword],
];
fields.forEach(([input, validate]) => ui.watchField(input, validate));

document.getElementById("signup-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  document.getElementById("banner").hidden = true;

  const firstInvalid = fields.map(([input, validate]) => (validate() ? null : input)).find(Boolean);
  if (firstInvalid) return firstInvalid.focus();

  ui.setLoading(submit, true, strings.creatingAccount);
  try {
    const role = getRole();
    const session = await register({
      firstName: firstName.value.trim(),
      lastName: lastName.value.trim(),
      email: email.value.trim(),
      password: password.value,
      role,
      company: role === "job_seeker" ? "" : company.value.trim(),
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
