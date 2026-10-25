/* BuildingOS — رفتارهای سمت کاربر، بدون کتابخانه. همه‌چیز بدون JS هم کار می‌کند (فرم‌ها و لینک‌های معمولی). */
(function () {
  "use strict";
  var FA = "۰۱۲۳۴۵۶۷۸۹";
  function faD(s) { return String(s).replace(/\d/g, function (d) { return FA[d]; }); }
  function enD(s) { return String(s).replace(/[۰-۹]/g, function (d) { return FA.indexOf(d); }).replace(/[٠-٩]/g, function (d) { return "٠١٢٣٤٥٦٧٨٩".indexOf(d); }); }
  function fmt(n) { return faD(Number(n).toLocaleString("en-US")).replace(/,/g, "٬"); }
  function store(k, v) { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) { return null; } }
  function $(s, r) { return (r || document).querySelector(s); }
  function $$(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }

  /* ---------- نوار پیشرفت هنگام رفتن به صفحه‌ی دیگر (حالت «در حال بارگذاری») ---------- */
  var bar = document.createElement("div"); bar.className = "nav-progress"; bar.setAttribute("aria-hidden", "true");
  document.body.appendChild(bar);
  function busy() { bar.classList.add("on"); }
  document.addEventListener("click", function (e) {
    var a = e.target.closest("a[href]");
    if (a && !a.target && !a.hasAttribute("download") && a.origin === location.origin && !a.getAttribute("href").startsWith("#") && !e.ctrlKey && !e.metaKey) busy();
  });
  window.addEventListener("pageshow", function () { bar.classList.remove("on"); });

  /* ---------- پیام‌ها ---------- */
  $$(".toast").forEach(function (t) {
    var c = $(".icon-btn", t); if (c) c.addEventListener("click", function () { t.remove(); });
    if (t.classList.contains("success") || t.classList.contains("info")) setTimeout(function () { t.remove(); }, 7000);
  });

  /* ---------- برگه‌ی پایین؛ دکمه‌ی «برگشت» اندروید آن را می‌بندد ---------- */
  var openSheet = null;
  function showSheet(d, opener) {
    if (!d || d.open) return;
    d._opener = opener || document.activeElement; d.showModal(); openSheet = d;
    try { history.pushState({ sheet: d.id }, ""); } catch (e) {}
    var f = $("[autofocus]", d);
    if (f && !("ontouchstart" in window)) f.focus();
  }
  function hideSheet(d, fromHistory) {
    if (!d || !d.open) return;
    d.close(); openSheet = null;
    if (!fromHistory && history.state && history.state.sheet) { try { history.back(); } catch (e) {} }
    if (d._opener && d._opener.focus) d._opener.focus();
  }
  window.addEventListener("popstate", function () { if (openSheet) hideSheet(openSheet, true); });
  document.addEventListener("click", function (e) {
    var o = e.target.closest("[data-open]");
    if (o) { e.preventDefault(); var d = document.getElementById(o.getAttribute("data-open")); fillSheet(d, o); showSheet(d, o); return; }
    var c = e.target.closest("[data-close]");
    if (c) { e.preventDefault(); hideSheet(c.closest("dialog")); return; }
    if (e.target.tagName === "DIALOG") {
      var r = e.target.getBoundingClientRect();
      if (e.clientY < r.top || e.clientY > r.bottom || e.clientX < r.left || e.clientX > r.right) hideSheet(e.target);
    }
  });
  $$("dialog").forEach(function (d) { d.addEventListener("cancel", function (e) { e.preventDefault(); hideSheet(d); }); });
  /* data-fill='{"id":"value"}' روی دکمه‌ی بازکننده، فیلدهای برگه را پر می‌کند */
  function fillSheet(d, opener) {
    var raw = opener.getAttribute("data-fill"); if (!raw || !d) return;
    try {
      var data = JSON.parse(raw);
      Object.keys(data).forEach(function (k) {
        var el = d.querySelector("#" + k); if (!el) return;
        if (el.type === "checkbox") el.checked = !!data[k];
        else if ("value" in el && el.tagName !== "DIV" && el.tagName !== "SPAN") { el.value = data[k]; el.dispatchEvent(new Event("input")); }
        else el.textContent = data[k];
      });
    } catch (e) {}
  }

  /* ---------- مبلغ: جداکننده‌ی هزارگان و نمایش «… تومان» ---------- */
  $$("input.money").forEach(function (inp) {
    var out = inp.id ? document.querySelector('[data-words-for="' + inp.id + '"]') : null;
    function upd() {
      var raw = enD(inp.value).replace(/[^\d]/g, "").replace(/^0+(?=\d)/, "").slice(0, 13);
      inp.value = raw ? fmt(raw) : "";
      if (out) out.textContent = raw ? fmt(raw) + " تومان" : "";
    }
    inp.addEventListener("input", upd); if (inp.value) upd();
  });

  /* ---------- تأیید و جلوگیری از ارسال دوباره ---------- */
  document.addEventListener("submit", function (e) {
    var f = e.target, msg = f.getAttribute("data-confirm");
    if (msg && !window.confirm(msg)) { e.preventDefault(); return; }
    // getAttribute: اگر فرم فیلدی به نام method داشته باشد، f.method آن فیلد را برمی‌گرداند
    if ((f.getAttribute("method") || "get").toLowerCase() !== "post") { busy(); return; }
    if (f._busy) { e.preventDefault(); return; }
    f._busy = true; busy();
    var b = e.submitter || $("button[type=submit],button:not([type])", f);
    if (b) setTimeout(function () {
      b.disabled = true; b.setAttribute("aria-busy", "true");
      if (!b.classList.contains("icon-btn")) { b.dataset.label = b.innerHTML; b.textContent = "در حال ثبت…"; }
    }, 0);
  });
  window.addEventListener("pageshow", function () {
    $$("form").forEach(function (f) { f._busy = false; });
    $$("button[aria-busy]").forEach(function (b) { b.disabled = false; b.removeAttribute("aria-busy"); if (b.dataset.label) b.innerHTML = b.dataset.label; });
  });

  /* ---------- نمایش رمز ---------- */
  $$("[data-toggle-pw]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var i = document.getElementById(btn.getAttribute("data-toggle-pw")), show = i.type === "password";
      i.type = show ? "text" : "password"; btn.setAttribute("aria-pressed", show ? "true" : "false");
      btn.setAttribute("aria-label", show ? "پنهان کردن رمز" : "نمایش رمز");
    });
  });

  /* ---------- نوار کناری جمع‌شونده (دسکتاپ) ---------- */
  var shell = $(".shell");
  if (shell && store("sidebar") === "mini") shell.classList.add("mini");
  $$("[data-toggle-sidebar]").forEach(function (b) {
    b.addEventListener("click", function () {
      shell.classList.toggle("mini"); var mini = shell.classList.contains("mini");
      store("sidebar", mini ? "mini" : "full"); b.setAttribute("aria-expanded", mini ? "false" : "true");
    });
  });

  /* ---------- انتخاب ساختمان ---------- */
  $$("select[data-autosubmit]").forEach(function (s) { s.addEventListener("change", function () { s.form.requestSubmit ? s.form.requestSubmit() : s.form.submit(); }); });

  /* ---------- تنظیمات نمایش ---------- */
  $$("input[name=textsize]").forEach(function (r) {
    if ((store("textsize") || "md") === r.value) r.checked = true;
    r.addEventListener("change", function () { store("textsize", r.value); document.documentElement.setAttribute("data-size", r.value); });
  });
  $$("input[name=theme]").forEach(function (r) {
    if ((store("theme") || "auto") === r.value) r.checked = true;
    r.addEventListener("change", function () {
      store("theme", r.value);
      if (r.value === "auto") document.documentElement.removeAttribute("data-theme"); else document.documentElement.setAttribute("data-theme", r.value);
    });
  });

  /* ---------- کپی (لینک دعوت) و اشتراک ---------- */
  $$("[data-copy]").forEach(function (b) {
    b.addEventListener("click", function () {
      var t = b.getAttribute("data-copy");
      if (navigator.share && b.hasAttribute("data-share")) { navigator.share({ text: t }).catch(function () {}); return; }
      (navigator.clipboard ? navigator.clipboard.writeText(t) : Promise.reject()).then(function () {
        var o = b.textContent; b.textContent = "کپی شد ✓"; setTimeout(function () { b.textContent = o; }, 1800);
      }).catch(function () { window.prompt("لینک را کپی کنید:", t); });
    });
  });

  /* ---------- باز شدن برگه با لینک (#new) ---------- */
  window.addEventListener("load", function () {
    var h = location.hash.slice(1), el = h && document.querySelector('[data-hash="' + h + '"]');
    if (el) { try { history.replaceState(null, "", location.pathname + location.search); } catch (e) {} el.click(); }
  });

  /* ---------- نصب PWA ---------- */
  var deferred = null;
  window.addEventListener("beforeinstallprompt", function (e) {
    e.preventDefault(); deferred = e;
    $$("[data-install]").forEach(function (b) { b.classList.remove("hidden"); });
    $$("[data-install-help]").forEach(function (b) { b.classList.add("hidden"); });
  });
  document.addEventListener("click", function (e) {
    var b = e.target.closest("button[data-install]"); if (!b || !deferred) return;
    deferred.prompt(); deferred.userChoice.finally(function () { deferred = null; $$("[data-install]").forEach(function (x) { x.classList.add("hidden"); }); });
  });
  if (window.matchMedia("(display-mode: standalone)").matches) $$("[data-install-help]").forEach(function (b) { b.classList.add("hidden"); });
  if ("serviceWorker" in navigator) window.addEventListener("load", function () { navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(function () {}); });
})();
