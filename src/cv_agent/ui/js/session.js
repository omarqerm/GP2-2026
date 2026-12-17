// Dashboard guard (loaded in <head> of dashboard.html): no login token means go to the sign-in page.
(function () {
  const KEY = "cvinsight_token";
  if (!sessionStorage.getItem(KEY) && !localStorage.getItem(KEY)) location.replace("login.html");

  // "Sign out" link: forget the token, then the link takes you to login.html.
  document.addEventListener("click", (event) => {
    if (event.target.id === "sign-out") {
      for (const k of [KEY, "cvinsight_role"]) {
        sessionStorage.removeItem(k);
        localStorage.removeItem(k);
      }
    }
  });
})();
