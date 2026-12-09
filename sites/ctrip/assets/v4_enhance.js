/* CSP-safe local interactive enhancer for Ctrip Web community & vertical pages */
(function () {
  "use strict";

  var toggleBtn = document.getElementById("toggle-ask-form-btn");
  var cancelBtn = document.getElementById("cancel-ask-form-btn");
  var panel = document.getElementById("ask-form-panel");

  if (toggleBtn && panel) {
    toggleBtn.addEventListener("click", function () {
      panel.classList.toggle("is-open");
      if (panel.classList.contains("is-open")) {
        var inp = panel.querySelector("input[name='title']");
        if (inp) inp.focus();
      }
    });
  }
  if (cancelBtn && panel) {
    cancelBtn.addEventListener("click", function () {
      panel.classList.remove("is-open");
    });
  }
})();
