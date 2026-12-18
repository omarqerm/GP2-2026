// Dashboard guard (loaded in <head> of dashboard.html): no login token means go to the sign-in page.
(function () {
  const KEY = "cvinsight_token";
  if (!sessionStorage.getItem(KEY) && !localStorage.getItem(KEY)) location.replace("login.html");
})();
