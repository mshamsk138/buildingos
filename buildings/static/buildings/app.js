/* مدیریت شارژ ساختمان — رفتارهای سمت کاربر (بدون کتابخانه‌ی خارجی) */
(function () {
  "use strict";
  var FA = "۰۱۲۳۴۵۶۷۸۹";
  function faDigits(s) { return String(s).replace(/\d/g, function (d) { return FA[d]; }); }
  function enDigits(s) { return String(s).replace(/[۰-۹]/g, function (d) { return FA.indexOf(d); }).replace(/[٠-٩]/g, function (d) { return "٠١٢٣٤٥٦٧٨٩".indexOf(d); }); }
  function fmt(n) { return faDigits(Number(n).toLocaleString("en-US")).replace(/,/g, "٬"); }
  function store(k, v) { try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) { return null; } }
  function $(s, r) { return (r || document).querySelector(s); }
  function $$(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }

  /* ---------- پیام‌ها: موفقیت خودکار بسته می‌شود، خطا تا بستن می‌ماند ---------- */
  $$(".toast").forEach(function (t) {
    var close = $(".icon-btn", t);
    if (close) close.addEventListener("click", function () { t.remove(); });
    if (t.classList.contains("success") || t.classList.contains("info")) setTimeout(function () { t.remove(); }, 6000);
  });

  /* ---------- برگه‌ی پایین: با دکمه‌ی «برگشت» اندروید هم بسته می‌شود ---------- */
  var openSheet = null;
  function showSheet(d, opener) {
    if (!d || d.open) return;
    d._opener = opener || document.activeElement;
    d.showModal();
    openSheet = d;
    try { history.pushState({ sheet: d.id }, ""); } catch (e) {}
    var f = $("[autofocus]", d) || $("input:not([type=hidden]),select,textarea,button", d);
    if (f && !("ontouchstart" in window && f.matches("input,textarea"))) f.focus();
  }
  function hideSheet(d, fromHistory) {
    if (!d || !d.open) return;
    d.close();
    openSheet = null;
    if (!fromHistory && history.state && history.state.sheet) { try { history.back(); } catch (e) {} }
    if (d._opener && d._opener.focus) d._opener.focus();
  }
  window.addEventListener("popstate", function () { if (openSheet) hideSheet(openSheet, true); });
  document.addEventListener("click", function (e) {
    var o = e.target.closest("[data-open]");
    if (o) { e.preventDefault(); showSheet(document.getElementById(o.getAttribute("data-open")), o); return; }
    var c = e.target.closest("[data-close]");
    if (c) { e.preventDefault(); hideSheet(c.closest("dialog")); return; }
    if (e.target.tagName === "DIALOG" && e.target.classList.contains("sheet")) {
      var r = e.target.getBoundingClientRect();
      if (e.clientY < r.top || e.clientY > r.bottom || e.clientX < r.left || e.clientX > r.right) hideSheet(e.target);
    }
  });
  $$("dialog.sheet").forEach(function (d) {
    d.addEventListener("cancel", function (e) { e.preventDefault(); hideSheet(d); });
  });

  /* ---------- مبلغ‌ها: جداکننده‌ی هزارگان هنگام تایپ + نمایش به تومان ---------- */
  function bindMoney(inp) {
    var out = inp.id ? document.querySelector('[data-words-for="' + inp.id + '"]') : null;
    function upd() {
      var raw = enDigits(inp.value).replace(/[^\d]/g, "").replace(/^0+(?=\d)/, "");
      inp.value = raw ? fmt(raw) : "";
      if (out) out.textContent = raw ? fmt(raw) + " تومان" : "";
    }
    inp.addEventListener("input", upd);
    if (inp.value) upd();
  }
  $$("input.money").forEach(bindMoney);

  /* ---------- جلوگیری از ثبت دوباره با دو بار لمس ---------- */
  document.addEventListener("submit", function (e) {
    var f = e.target;
    var msg = f.getAttribute("data-confirm");
    if (msg && !window.confirm(msg)) { e.preventDefault(); return; }
    if (f.method.toLowerCase() !== "post") return;
    var b = e.submitter || $("button[type=submit],button:not([type])", f);
    if (f._busy) { e.preventDefault(); return; }
    f._busy = true;
    if (b) {
      // بعد از ساخته شدن داده‌های فرم غیرفعال می‌شود تا مقدار دکمه هم ارسال شود
      setTimeout(function () {
        b.disabled = true;
        b.setAttribute("aria-busy", "true");
        if (!b.classList.contains("icon-btn")) { b.dataset.label = b.textContent; b.textContent = "در حال ثبت…"; }
      }, 0);
    }
  });
  window.addEventListener("pageshow", function () {
    $$("form").forEach(function (f) { f._busy = false; });
    $$("button[aria-busy]").forEach(function (b) { b.disabled = false; b.removeAttribute("aria-busy"); if (b.dataset.label) b.textContent = b.dataset.label; });
  });

  /* ---------- نمایش/مخفی رمز ---------- */
  $$("[data-toggle-pw]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var i = document.getElementById(btn.getAttribute("data-toggle-pw"));
      var show = i.type === "password";
      i.type = show ? "text" : "password";
      btn.setAttribute("aria-pressed", show ? "true" : "false");
      btn.setAttribute("aria-label", show ? "پنهان کردن رمز" : "نمایش رمز");
    });
  });

  /* ---------- داشبورد: فیلتر و جستجوی واحدها ---------- */
  var unitsBox = $("#units");
  if (unitsBox) {
    var q = $("#unit-q"), filter = "all";
    function apply() {
      var term = enDigits((q && q.value) || "").trim().toLowerCase(), shown = 0;
      $$(".unit", unitsBox).forEach(function (u) {
        var ok = (filter === "all" || u.dataset.cls === filter) && (!term || enDigits(u.dataset.search).toLowerCase().indexOf(term) > -1);
        u.parentElement.classList.toggle("hidden", !ok);
        if (ok) shown++;
      });
      $$(".floor", unitsBox).forEach(function (fl) { fl.classList.toggle("hidden", !$(".units > :not(.hidden)", fl)); });
      var none = $("#units-none"); if (none) none.classList.toggle("hidden", shown > 0);
      var live = $("#units-live"); if (live) live.textContent = faDigits(shown) + " واحد نمایش داده می‌شود";
    }
    if (q) q.addEventListener("input", apply);
    $$("[data-filter]").forEach(function (c) {
      c.addEventListener("click", function () {
        filter = c.dataset.filter;
        $$("[data-filter]").forEach(function (x) { x.setAttribute("aria-pressed", x === c ? "true" : "false"); });
        apply();
      });
    });

    var data = {};
    try { JSON.parse($("#units-data").textContent).forEach(function (u) { data[u.id] = u; }); } catch (e) {}
    unitsBox.addEventListener("click", function (e) {
      var b = e.target.closest(".unit"); if (!b) return;
      var u = data[b.dataset.id], d = $("#unit-sheet"); if (!u || !d) return;
      $("#us-title").textContent = "واحد " + u.num;
      $("#us-owner").textContent = u.owner;
      $("#us-tenant").textContent = u.tenant || "—";
      $("#us-occ").textContent = u.occ;
      $("#us-area").textContent = u.area + " متر";
      $("#us-charge").textContent = u.charge + " تومان";
      var st = $("#us-state"); st.textContent = u.txt; st.className = "tag " + u.cls;
      $("#us-unit").value = u.id;
      var amt = $("#us-amount"); amt.value = u.bal > 0 ? String(u.bal) : ""; amt.dispatchEvent(new Event("input"));
      var call = $("#us-call");
      if (u.phone) { call.href = "tel:" + enDigits(u.phone); call.classList.remove("hidden"); call.querySelector("span").textContent = "تماس " + faDigits(u.phone); }
      else call.classList.add("hidden");
      $("#us-edit").href = $("#us-edit").dataset.base + u.id + "/change/";
      showSheet(d, b);
    });
  }

  /* ---------- ویرایش اعلان: پر کردن برگه از روی کارت ---------- */
  $$("[data-edit-notice]").forEach(function (b) {
    b.addEventListener("click", function () {
      var card = b.closest(".notice"), d = $("#notice-edit");
      $("#ne-id").value = card.dataset.id;
      $("#ne-title").value = $("h3", card).textContent.trim();
      $("#ne-text").value = $(".body", card) ? $(".body", card).dataset.raw : "";
      $("#ne-pinned").checked = card.classList.contains("pinned");
      showSheet(d, b);
    });
  });

  /* ---------- تنظیمات نمایش (اندازه‌ی متن و حالت تاریک) ---------- */
  $$("input[name=textsize]").forEach(function (r) {
    if ((store("textsize") || "md") === r.value) r.checked = true;
    r.addEventListener("change", function () { store("textsize", r.value); document.documentElement.setAttribute("data-size", r.value); });
  });
  $$("input[name=theme]").forEach(function (r) {
    if ((store("theme") || "auto") === r.value) r.checked = true;
    r.addEventListener("change", function () {
      store("theme", r.value);
      if (r.value === "auto") document.documentElement.removeAttribute("data-theme");
      else document.documentElement.setAttribute("data-theme", r.value);
    });
  });

  /* ---------- نصب برنامه روی گوشی (PWA) ---------- */
  var deferred = null;
  var standalone = window.matchMedia("(display-mode: standalone)").matches || navigator.standalone;
  window.addEventListener("beforeinstallprompt", function (e) {
    e.preventDefault(); deferred = e;
    $$("[data-install]").forEach(function (b) { b.classList.remove("hidden"); });
    $$("[data-install-help]").forEach(function (b) { b.classList.add("hidden"); });
  });
  document.addEventListener("click", function (e) {
    var b = e.target.closest("button[data-install]"); if (!b || !deferred) return;
    deferred.prompt();
    deferred.userChoice.finally(function () { deferred = null; $$("[data-install]").forEach(function (x) { x.classList.add("hidden"); }); });
  });
  if (standalone) $$("[data-install-help]").forEach(function (b) { b.classList.add("hidden"); });
  window.addEventListener("appinstalled", function () { $$("[data-install],[data-install-help]").forEach(function (b) { b.classList.add("hidden"); }); });

  /* ---------- باز کردن خودکار برگه با لینک (مثلاً /notices/#new) ---------- */
  window.addEventListener("load", function () {
    var h = location.hash.slice(1), el = h && document.querySelector('[data-hash="' + h + '"]');
    if (el) { try { history.replaceState(null, "", location.pathname + location.search); } catch (e) {} el.click(); }
  });

  if ("serviceWorker" in navigator) {
    window.addEventListener("load", function () { navigator.serviceWorker.register("/sw.js", { scope: "/" }).catch(function () {}); });
  }
})();
