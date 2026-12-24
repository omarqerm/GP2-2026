// Small reusable UI pieces shared by the home, login and sign-up pages.
import { strings } from "./strings.js";

// ---------- Logo ----------
// Same drawing as assets/logo-icon.svg, inlined so the scan line can animate.
// Colors come from CSS (.logo__bg, .logo__ink...), so the logo follows the theme.
const LOGO_SVG = `
<svg class="logo__icon" viewBox="0 0 64 64" aria-hidden="true">
  <rect class="logo__bg" width="64" height="64" rx="15"/>
  <path class="logo__ink" d="M21 13h14l11 11v25a4 4 0 0 1-4 4H21a4 4 0 0 1-4-4V17a4 4 0 0 1 4-4z" stroke-width="3" stroke-linejoin="round"/>
  <path class="logo__ink" d="M35 13v8a3 3 0 0 0 3 3h8" stroke-width="3" stroke-linejoin="round"/>
  <path class="logo__ink" d="M23 29h12M23 36h16" stroke-opacity="0.55" stroke-width="3" stroke-linecap="round"/>
  <path class="logo__scan logo__accent" d="M11 41h42" stroke-width="3.5" stroke-linecap="round"/>
  <path class="logo__spark" d="M47 43.5l2.4 5.6 5.6 2.4-5.6 2.4-2.4 5.6-2.4-5.6-5.6-2.4 5.6-2.4z" stroke-width="3" stroke-linejoin="round"/>
</svg>`;

// <a data-logo data-size="40" data-variant="full|icon" data-tone="light|dark"></a>
export function renderLogo(el) {
  const { size = "40", variant = "full", tone = "light" } = el.dataset;
  el.classList.add("logo", `logo--${tone}`);
  el.style.setProperty("--logo-size", `${size}px`);
  el.innerHTML = LOGO_SVG + (variant === "full" ? `<span class="logo__word"><b>CV</b> Insight</span>` : "");
  el.setAttribute("aria-label", "CV Insight");
}

// ---------- Icons: one stroke style everywhere (paths from the Lucide set) ----------
export const icons = {
  file: '<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8zM14 3v5h5M9 13h6M9 17h4"/>',
  gauge: '<path d="M12 21a9 9 0 1 1 9-9M12 7v5l3 2M16 19l2 2 4-4"/>',
  shield: '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6zM9 12l2 2 4-4"/>',
  alert: '<circle cx="12" cy="12" r="9"/><path d="M12 8v5M12 16h.01"/>',
  check: '<path d="M20 6L9 17l-5-5"/>',
  copy: '<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1"/>',
  chevron: '<path d="M6 9l6 6 6-6"/>',
  download: '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4M7 10l5 5 5-5M12 15V3"/>',
  x: '<path d="M18 6L6 18M6 6l12 12"/>',
  trash: '<path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6"/>',
  retry: '<path d="M3 12a9 9 0 1 0 3-6.7L3 8M3 3v5h5"/>',
  mail: '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3 7l9 6 9-6"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21a8 8 0 0 1 16 0"/>',
  compass: '<circle cx="12" cy="12" r="9"/><path d="M15.5 8.5l-2 5-5 2 2-5z"/>',
  bulb: '<path d="M9 18h6M10 22h4M12 2a7 7 0 0 0-4 12.7c.6.5 1 1.3 1 2.3h6c0-1 .4-1.8 1-2.3A7 7 0 0 0 12 2z"/>',
  trend: '<path d="M22 7l-8.5 8.5-5-5L2 17M16 7h6v6"/>',
  hourglass: '<path d="M5 22h14M5 2h14M17 22v-4.2a2 2 0 0 0-.6-1.4L12 12l-4.4 4.4a2 2 0 0 0-.6 1.4V22M7 2v4.2a2 2 0 0 0 .6 1.4L12 12l4.4-4.4a2 2 0 0 0 .6-1.4V2"/>',
  chat: '<path d="M21 11.5a8.4 8.4 0 0 1-9 8.4 8.6 8.6 0 0 1-3.9-.9L3 21l1.9-5.1A8.4 8.4 0 0 1 12 3a8.4 8.4 0 0 1 9 8.5z"/>',
  bot: '<rect x="3" y="8" width="18" height="12" rx="2"/><path d="M12 8V4M8 14h.01M16 14h.01M9 18h6"/>',
  target: '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
  coins: '<ellipse cx="9" cy="6" rx="6" ry="3"/><path d="M3 6v4c0 1.7 2.7 3 6 3s6-1.3 6-3V6M3 10v4c0 1.7 2.7 3 6 3 1.1 0 2.1-.1 3-.4M15 13.5c3.3 0 6 1.3 6 3s-2.7 3-6 3-6-1.3-6-3M9 16.5V20c0 1.7 2.7 3 6 3s6-1.3 6-3v-3.5"/>',
  brain: '<path d="M12 5a3 3 0 1 0-6 .1 4 4 0 0 0-2.5 5.8 4 4 0 0 0 .6 6.6A4 4 0 1 0 12 18zM12 5a3 3 0 1 1 6 .1 4 4 0 0 1 2.5 5.8 4 4 0 0 1-.6 6.6A4 4 0 1 1 12 18zM12 5v13"/>',
};
export const icon = (name) => `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true">${icons[name] ?? ''}</svg>`;

// ---------- ScanDemo: CV card + live ATS score ----------
export function renderScanDemo(el, score = 87) {
  el.classList.add("scan-demo");
  el.setAttribute("aria-hidden", "true");
  el.innerHTML = `
    <div class="cv-card">
      <div class="cv-card__head">
        <span class="cv-card__avatar"></span>
        <div class="cv-card__lines"><span class="bar bar--title"></span><span class="bar bar--short"></span></div>
      </div>
      <span class="bar"></span><span class="bar bar--long"></span><span class="bar"></span>
      <span class="bar bar--short"></span><span class="bar bar--long"></span><span class="bar"></span>
      <span class="cv-card__scan"></span>
    </div>
    <div class="score">
      <svg viewBox="0 0 80 80" class="score__ring">
        <circle cx="40" cy="40" r="34" class="score__track"/>
        <circle cx="40" cy="40" r="34" class="score__fill"/>
      </svg>
      <span class="score__value">0</span>
      <span class="score__label">${strings.atsScore}</span>
    </div>
    <ul class="tags"><li>Python</li><li>SQL</li><li>Data Analysis</li><li>Teamwork</li></ul>`;
  animateScore(el, score);
}

// Counts the number up from 0 and fills the ring at the same time.
function animateScore(el, target) {
  const value = el.querySelector(".score__value");
  const ring = el.querySelector(".score__fill");
  const RING_LENGTH = 213.6; // 2 x pi x 34
  const show = (n) => {
    value.textContent = n;
    ring.style.strokeDashoffset = RING_LENGTH * (1 - n / 100);
  };

  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return show(target);

  const duration = 1800;
  const delay = 400;
  const start = performance.now() + delay;
  function frame(now) {
    const t = Math.min(Math.max((now - start) / duration, 0), 1);
    show(Math.round(target * (1 - (1 - t) ** 3))); // ease-out: fast, then settles
    if (t < 1) requestAnimationFrame(frame);
  }
  requestAnimationFrame(frame);
}

// ---------- AuthLayout brand panel ----------
export function renderAuthBrand(el) {
  el.innerHTML = `
    <a href="/" data-logo data-size="40" data-tone="dark"></a>
    <div class="brand__body">
      <p class="brand__tagline">${strings.tagline}</p>
      <div data-scan-demo></div>
      <ul class="points">
        <li>${icon("file")}<span><strong>${strings.point1Title}</strong> ${strings.point1Text}</span></li>
        <li>${icon("gauge")}<span><strong>${strings.point2Title}</strong> ${strings.point2Text}</span></li>
        <li>${icon("shield")}<span><strong>${strings.point3Title}</strong> ${strings.point3Text}</span></li>
      </ul>
    </div>`;
  renderLogo(el.querySelector("[data-logo]"));
  // Only animate the demo when it is visible (desktop).
  if (matchMedia("(min-width: 961px)").matches) renderScanDemo(el.querySelector("[data-scan-demo]"));
}

// ---------- Role switch (Job seeker / Recruiter) ----------
// Reads ?role=recruiter from the URL so links can open the right tab.
// Calls onChange(role) now and whenever the user switches. Returns a getter.
export function setupRoleSwitch(fieldset, onChange) {
  const fromUrl = new URLSearchParams(location.search).get("role");
  const wanted = { recruiter: "hr_manager", developer: "integrator" }[fromUrl] || fromUrl;
  const match = wanted && fieldset.querySelector(`input[value="${CSS.escape(wanted)}"]`);
  if (match) match.checked = true;
  const current = () => fieldset.querySelector("input:checked").value;
  fieldset.addEventListener("change", () => onChange(current()));
  onChange(current());
  return current;
}

// ---------- PasswordInput ----------
export function setupPasswordToggle(button) {
  const input = document.getElementById(button.getAttribute("aria-controls"));
  function update(show) {
    input.type = show ? "text" : "password";
    button.setAttribute("aria-pressed", String(show));
    button.setAttribute("aria-label", show ? strings.hidePassword : strings.showPassword);
  }
  button.addEventListener("click", () => update(input.type === "password"));
  update(false);
}

// ---------- Button loading state ----------
export function setLoading(button, loading, text) {
  button.disabled = loading;
  button.classList.toggle("is-loading", loading);
  button.setAttribute("aria-busy", String(loading));
  button.querySelector(".btn__text").textContent = text;
}

// ---------- Form helpers ----------
export const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

// Show or clear the error message under a field.
export function setFieldError(input, message) {
  document.getElementById(`${input.id}-error`).textContent = message || "";
  input.setAttribute("aria-invalid", message ? "true" : "false");
  return !message;
}

// Check a field when the user leaves it, then again while they fix it.
export function watchField(input, validate) {
  input.addEventListener("blur", validate);
  input.addEventListener("input", () => {
    if (input.getAttribute("aria-invalid") === "true") validate();
  });
}

export function showBanner(message, type = "error") {
  const banner = document.getElementById("banner");
  banner.className = `banner banner--${type}`;
  banner.innerHTML = `${icon("alert")}<span></span>`;
  banner.querySelector("span").textContent = message;
  banner.hidden = false;
}

// ---------- Theme ----------
export function setupThemeToggle(button) {
  button.setAttribute("aria-label", strings.themeToggle);
  button.addEventListener("click", () => {
    const root = document.documentElement;
    const next = root.dataset.theme === "dark" ? "light" : "dark";
    root.dataset.theme = next;
    localStorage.setItem("theme", next);
  });
}
