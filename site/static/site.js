// On phones the menu is folded behind a "Menu" button (see .menu-toggle in style.css).
(function () {
  var button = document.querySelector(".menu-toggle"), menu = document.querySelector(".menu");
  if (!button || !menu) return;
  button.addEventListener("click", function () {
    var open = button.getAttribute("aria-expanded") !== "true";
    button.setAttribute("aria-expanded", String(open));
    menu.classList.toggle("open", open);
  });
})();

// Hover/focus tooltips for chart points, ranked bars, short citations and
// footnotes. The page works without it: charts have their tables, short
// citations are read out in full and listed under their table, and footnote
// numbers link to "Sources for this page".
(function () {
  var tip = document.getElementById("tip");
  if (!tip) return;
  var timer;
  function show(e) {
    var t = e.target.closest("[data-tip], [data-ref]");
    if (!t) return;
    clearTimeout(timer);
    var ref = t.getAttribute("data-ref") && document.getElementById(t.getAttribute("data-ref"));
    if (ref) {
      // a footnote: show the citation from "Sources for this page", with its link
      tip.innerHTML = ref.innerHTML;
    } else {
      tip.textContent = t.getAttribute("data-tip");
    }
    // a citation's pop-over stays open while the pointer is on it, so it can be read, selected and clicked
    tip.classList.toggle("hoverable", !!ref || t.classList.contains("cite-short"));
    tip.hidden = false;
    var r = t.getBoundingClientRect();
    var x = r.left + r.width / 2 + window.scrollX;
    var y = r.top + window.scrollY - 8;
    tip.style.left = Math.max(8, Math.min(x - tip.offsetWidth / 2, document.documentElement.clientWidth - tip.offsetWidth - 8)) + "px";
    // above the target, or below it when there isn't room above
    tip.style.top = (r.top - tip.offsetHeight - 8 < 0 ? r.bottom + window.scrollY + 8 : y - tip.offsetHeight) + "px";
  }
  function hide(e) {
    var t = e.target.closest && e.target.closest("[data-tip], [data-ref]");
    if (!t) return;
    if (e.type === "mouseout" && tip.classList.contains("hoverable")) {
      timer = setTimeout(function () { tip.hidden = true; }, 300);
    } else {
      tip.hidden = true;
    }
  }
  document.addEventListener("mouseover", show);
  document.addEventListener("mouseout", hide);
  document.addEventListener("focusin", show);
  document.addEventListener("focusout", hide);
  tip.addEventListener("mouseenter", function () { clearTimeout(timer); });
  tip.addEventListener("mouseleave", function () { tip.hidden = true; });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") tip.hidden = true; });
  // Strip native <title> tooltips once the custom one is active, to avoid doubles.
  document.querySelectorAll("[data-tip] > title").forEach(function (n) { n.remove(); });
  document.querySelectorAll("li[data-tip]").forEach(function (n) { n.removeAttribute("title"); n.tabIndex = 0; });
})();

// Tables that scroll sideways get a tab stop and a name, so keyboard users can scroll them.
(function () {
  // Name it after its caption, or the nearest heading above it; number repeats.
  var used = {};
  function name(w) {
    var cap = w.querySelector("caption"), n = "Data";
    if (cap) n = cap.textContent.trim();
    else {
      var all = document.querySelectorAll("h1, h2, h3, h4");
      for (var i = 0; i < all.length; i++) {
        if (all[i].compareDocumentPosition(w) & Node.DOCUMENT_POSITION_FOLLOWING) n = all[i].textContent.trim();
      }
    }
    used[n] = (used[n] || 0) + 1;
    return used[n] > 1 ? n + " (" + used[n] + ")" : n;
  }
  function mark() {
    document.querySelectorAll(".tablewrap").forEach(function (w) {
      if (w.scrollWidth > w.clientWidth + 1) {
        if (!w.hasAttribute("tabindex")) {
          w.tabIndex = 0;
          w.setAttribute("role", "region");
          w.setAttribute("aria-label", name(w) + ", table, scrolls sideways");
        }
      } else if (w.getAttribute("role") === "region" && document.activeElement !== w) {
        w.removeAttribute("tabindex"); w.removeAttribute("role"); w.removeAttribute("aria-label");
      }
    });
  }
  mark();
  window.addEventListener("resize", mark);
  document.addEventListener("toggle", mark, true);
})();

// Heading links: clicking one also copies the link, and says so.
(function () {
  var tip = document.getElementById("tip");
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest("a.anchor");
    if (!a || !navigator.clipboard) return;
    navigator.clipboard.writeText(a.href).then(function () {
      if (!tip) return;
      tip.textContent = "Link copied";
      tip.hidden = false;
      var r = a.getBoundingClientRect();
      tip.style.left = (r.left + window.scrollX) + "px";
      tip.style.top = (r.top + window.scrollY - tip.offsetHeight - 8) + "px";
      setTimeout(function () { tip.hidden = true; }, 1500);
    }, function () {});
  });
})();
