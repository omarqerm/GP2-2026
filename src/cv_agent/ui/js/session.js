// Loaded in <head>: without a login token, go to the sign-in page.
(function () {
  const KEY = "cvinsight_token";
  if (!sessionStorage.getItem(KEY) && !localStorage.getItem(KEY)) location.replace("login.html");
})();
