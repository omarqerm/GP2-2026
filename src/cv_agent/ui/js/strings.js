// All UI text for the login and sign-up pages lives here, so it can be translated (e.g. Arabic) later.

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
  demoHint: "Demo mode: job seeker demo@cvinsight.jo, recruiter recruiter@cvinsight.jo (password demo1234 for both), or create your own account.",

  // Role switch
  roleLabel: "I am a",
  roleSeeker: "Job seeker / Student",
  roleRecruiter: "Recruiter",
  recruiterLoginSubtitle: "Sign in to analyse and compare your candidates' CVs.",
  recruiterSignupSubtitle: "Set up your team account to review candidates faster.",
  companyLabel: "Company name",
  companyPlaceholder: "e.g. Nour Software",

  // Login
  loginTitle: "Welcome back",
  loginSubtitle: "Sign in to continue to your CV insights.",
  passwordPlaceholder: "Enter your password",
  remember: "Remember me",
  forgot: "Forgot password?",
  signIn: "Sign in",
  signingIn: "Signing in…",
  noAccount: "Don't have an account?",
  signUp: "Sign up",

  // Sign-up
  signupTitle: "Create your account",
  signupSubtitle: "Get your first ATS score in a few minutes.",
  nameLabel: "Full name",
  namePlaceholder: "e.g. Lina Haddad",
  newPasswordPlaceholder: "Create a password",
  passwordHint: "At least 8 characters.",
  createAccount: "Create account",
  creatingAccount: "Creating account…",
  haveAccount: "Already have an account?",

  errors: {
    nameRequired: "Please enter your name.",
    companyRequired: "Please enter your company name.",
    roleMismatch: "This account is registered with the other role. Switch the tab above and sign in again.",
    emailRequired: "Please enter your email address.",
    emailInvalid: "That doesn't look like a valid email, e.g. name@example.com.",
    passwordRequired: "Please enter your password.",
    passwordShort: "Use at least 8 characters.",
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
