// Home page: logos, theme switch and the live ATS demo.
import { renderLogo, renderScanDemo, setupThemeToggle } from "./components.js";
import { teamCards } from "./team.js";

document.querySelectorAll("[data-logo]").forEach(renderLogo);
setupThemeToggle(document.getElementById("theme-toggle"));
renderScanDemo(document.querySelector("[data-scan-demo]"));
document.querySelector("[data-team]").innerHTML = teamCards();
