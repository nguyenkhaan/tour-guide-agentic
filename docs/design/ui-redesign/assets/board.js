// Shared chrome for the redesign boards: board nav, Android status bar, bottom nav, icons.
// Icons: Material Symbols Rounded (same family as the Figma kit). Write <i class="ms">name</i>;
// add class "o" for the outlined variant. Legacy data-lucide names are mapped below.
(function () {
  const lucideToMaterial = {
    "compass": "explore", "map-pin": "location_on", "mail": "mail", "lock-keyhole": "lock", "eye": "visibility",
    "chevron-left": "arrow_back_ios_new", "chevron-right": "chevron_right", "circle-check": "check_circle", "circle-alert": "error",
    "user-round": "person", "check": "check", "info": "info", "arrow-right": "arrow_forward", "shield-check": "verified_user",
    "badge-help": "help", "mic": "mic", "book-open-text": "menu_book", "cloud-rain": "rainy", "hand": "back_hand",
    "signal": "signal_cellular_alt", "wifi": "wifi", "battery-full": "battery_full"
  };
  document.querySelectorAll("[data-lucide]").forEach((el) => {
    const name = el.getAttribute("data-lucide");
    const span = document.createElement("i");
    span.className = "ms";
    span.textContent = lucideToMaterial[name] || name.replace(/-/g, "_");
    el.replaceWith(span);
  });

  const pages = [
    ["index.html", "Tổng quan"],
    ["01-auth.html", "Onboarding & tài khoản"],
    ["02-explore.html", "Khám phá"],
    ["03-plan.html", "Lập kế hoạch"],
    ["04-itinerary.html", "Lịch trình"],
    ["05-on-trip.html", "Trong chuyến"],
    ["06-guide.html", "Cẩm nang"],
    ["07-sessions.html", "Hội thoại"],
    ["08-profile.html", "Hồ sơ"],
    ["09-kit.html", "Component & trạng thái"]
  ];
  const here = location.pathname.split("/").pop() || "index.html";
  const top = document.createElement("header");
  top.className = "board-top";
  top.innerHTML = `<div class="board-top-inner"><a class="board-brand" href="index.html"><span class="dot"><i class="ms">explore</i></span>Lang Thang · UI redesign</a><nav class="board-nav">${pages
    .map(([href, label]) => `<a href="${href}"${href === here ? ' aria-current="page"' : ""}>${label}</a>`)
    .join("")}</nav></div>`;
  document.body.prepend(top);

  const tabs = [
    ["explore", "explore", "Khám phá"],
    ["sessions", "forum", "Hội thoại"],
    ["plan", "add", "Kế hoạch"],
    ["guide", "menu_book", "Cẩm nang"],
    ["profile", "person", "Hồ sơ"]
  ];
  document.querySelectorAll(".phone").forEach((phone) => {
    if (!phone.querySelector(".sbar")) {
      const bar = document.createElement("div");
      bar.className = "sbar";
      bar.innerHTML = `<span>9:41</span><span class="ic"><i class="ms">signal_cellular_alt</i><i class="ms">wifi</i><i class="ms">battery_full</i></span>`;
      phone.prepend(bar);
    }
    const nav = phone.dataset.nav;
    if (nav) {
      const el = document.createElement("nav");
      el.className = "bnav";
      el.setAttribute("aria-label", "Điều hướng chính");
      el.innerHTML = tabs
        .map(([id, icon, label]) =>
          id === "plan"
            ? `<div class="it mid${nav === id ? " on" : ""}"><span class="fabm"><i class="ms">${nav === id ? "map" : "add"}</i></span><span>${label}</span></div>`
            : `<div class="it${nav === id ? " on" : ""}"><span class="ico"><i class="ms${nav === id ? "" : " o"}">${icon}</i></span><span>${label}</span></div>`
        )
        .join("");
      phone.appendChild(el);
    }
    if (!phone.querySelector(".gest")) {
      const g = document.createElement("div");
      g.className = "gest";
      phone.appendChild(g);
    }
  });

  document.querySelectorAll(".ph img").forEach((img) => {
    img.referrerPolicy = "no-referrer";
    if (img.complete && img.naturalWidth === 0) img.remove();
    else img.addEventListener("error", () => { img.remove(); });
  });
})();
