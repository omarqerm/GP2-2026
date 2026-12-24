// Home page (loaded in <head>): marks the page when someone is signed in, so it shows their links.
(function () {
  const KEY = "cvinsight_token";
  if (sessionStorage.getItem(KEY) || localStorage.getItem(KEY)) document.documentElement.dataset.signedIn = "";
})();
