// Loaded in <head>: shows the right links when someone is signed in.
(function () {
  const KEY = "cvinsight_token";
  if (sessionStorage.getItem(KEY) || localStorage.getItem(KEY)) document.documentElement.dataset.signedIn = "";
})();
