// All UI text for the login and sign-up pages lives here, so it can be translated (e.g. Arabic) later.

import { PASSWORD_RULE } from "./password.js";

export const strings = {
  // Brand panel
  tagline: "See your CV the way recruiters and ATS systems see it.",
  point1Title: "AI parsing.",
  point1Text: "Your PDF or Word CV becomes clear, structured data in seconds.",
  point2Title: "ATS score.",
  point2Text: "Know how well your CV passes automated screening, and how to improve it.",
  point3Title: "Private by design.",
  point3Text: "Analysis runs on our own servers with local AI. Your CV is never shared.",
  atsScore: "ATS score",

  // Shared form text
  emailLabel: "Email",
  emailPlaceholder: "you@example.com",
  passwordLabel: "Password",
  showPassword: "Show password",
  hidePassword: "Hide password",
  or: "or",
  google: "Continue with Google",
  themeToggle: "Switch light or dark theme",

  // Role switch
  roleLabel: "I am a",
  roleSeeker: "Job seeker",
  roleRecruiter: "HR manager",
  roleIntegrator: "Developer",
  recruiterSignupSubtitle: "Screen candidates against your job: match score, interview guide and salary benchmark.",
  integratorSignupSubtitle: "Get API keys to connect CV analysis to your own system.",
  companyLabel: "Company name",
  companyOptionalLabel: "Company name (optional)",
  companyPlaceholder: "e.g. Nour Software",

  // Login
  loginTitle: "Welcome back",
  loginSubtitle: "Sign in to continue to your CV insights.",
  sessionExpired: "You were signed out after a period of inactivity. Please sign in again.",
  forgotInfo: "Ask your administrator to reset your password.",
  passwordPlaceholder: "Enter your password",
  codeLabel: "Two-factor code",
  codeHint: "Open your authenticator app and type the 6-digit code. Lost your phone? Use a backup code.",
  remember: "Remember me",
  forgot: "Forgot password?",
  signIn: "Sign in",
  signingIn: "Signing in…",
  noAccount: "Don't have an account?",
  signUp: "Sign up",

  // Sign-up
  signupTitle: "Create your account",
  signupSubtitle: "See your ATS score, what to fix in your CV and what salary to expect.",
  firstNameLabel: "First name",
  firstNamePlaceholder: "e.g. Lina",
  lastNameLabel: "Last name",
  lastNamePlaceholder: "e.g. Haddad",
  newPasswordPlaceholder: "Create a password",
  passwordHint: PASSWORD_RULE,
  createAccount: "Create account",
  creatingAccount: "Creating account…",
  haveAccount: "Already have an account?",

  errors: {
    firstNameRequired: "Please enter your first name.",
    lastNameRequired: "Please enter your last name.",
    companyRequired: "Please enter your company name.",
    disabled: "This account has been disabled. Contact your administrator.",
    tooMany: "Too many attempts. Wait a minute and try again.",
    emailRequired: "Please enter your email address.",
    emailInvalid: "That doesn't look like a valid email, e.g. name@example.com.",
    passwordRequired: "Please enter your password.",
    passwordWeak: `Too weak. ${PASSWORD_RULE}`,
    signupInvalid: "Some details are not valid. Check the email and password and try again.",
    codeRequired: "Enter the code from your phone.",
    codeWrong: "That code is not right. Check the app and try the newest code.",
    locked: "Too many wrong attempts. For your safety this account is locked for 15 minutes.",
    credentials: "The email or password is incorrect. Please try again.",
    emailTaken: "An account with this email already exists. Sign in instead.",
    network: "We couldn't reach the server. Check your connection and try again.",
    server: "The server ran into a problem. Try again in a moment.",
    google: "Google sign-in is coming soon. Please use your email for now.",
  },
};

// Fill every element that has data-text / data-placeholder / data-label.
export function applyStrings(root = document) {
  root.querySelectorAll("[data-text]").forEach((el) => {
    el.textContent = strings[el.dataset.text];
  });
  root.querySelectorAll("[data-placeholder]").forEach((el) => {
    el.placeholder = strings[el.dataset.placeholder];
  });
  root.querySelectorAll("[data-label]").forEach((el) => {
    el.setAttribute("aria-label", strings[el.dataset.label]);
  });
}
