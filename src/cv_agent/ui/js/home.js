// Home page: logos, theme switch and the live ATS demo.
import { getUser, logout } from "./auth-service.js";
import { renderLogo, renderScanDemo, setupThemeToggle } from "./components.js";
import { teamCards } from "./team.js";

document.querySelectorAll("[data-logo]").forEach(renderLogo);
setupThemeToggle(document.getElementById("theme-toggle"));
renderScanDemo(document.querySelector("[data-scan-demo]"));
document.querySelector("[data-team]").innerHTML = teamCards();

const user = getUser();
if (user) document.getElementById("home-user").textContent = `${user.first_name} ${user.last_name}`;
document.getElementById("home-sign-out").addEventListener("click", async () => {
  await logout();
  location.reload();
});
