(function () {
  const GROW_MS = 1500;
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const PREVIEW_TEXT = "【本地预览文案，不是模型生成，也不是付款结果】今天记到的前台应用里，工作占的时间更靠前。建议留出一段不被来回切换打断的时间，只做一件最要紧的事。";
  const CATEGORIES = [
    ["work", "工作"],
    ["study", "学习"],
    ["entertainment", "娱乐"],
    ["other", "其他"],
  ];

  let introPlayed = false;
  let currentView = "today";
  let boardReady = false;
  let previewOn = false;
  let countToken = 0;
  let typeTimer = 0;
  let loadToken = 0;

  const totalEl = document.getElementById("total");
  const legendEl = document.getElementById("legend");
  const rankingEl = document.getElementById("ranking");
  const trendEl = document.getElementById("trend");
  const trendCard = document.getElementById("trend-card");
  const aiCard = document.getElementById("ai-card");

  document.getElementById("range-tabs").addEventListener("click", (event) => {
    const button = event.target.closest("[data-view]");
    if (!button) return;
    selectView(button.dataset.view);
  });

  document.querySelector(".pages").addEventListener("click", (event) => {
    const button = event.target.closest("[data-page]");
    if (!button) return;
    showPage(button.dataset.page);
  });

  document.getElementById("open-pay").addEventListener("click", () => showPage("pay"));
  document.getElementById("preview-ai").addEventListener("click", () => {
    previewOn = true;
    currentView = "today";
    boardReady = false;
    showPage("board");
  });

  document.getElementById("anonymous").addEventListener("change", saveSettings);
  document.getElementById("consent").addEventListener("change", saveSettings);
  document.getElementById("override-form").addEventListener("submit", saveOverride);
  document.getElementById("app-list").addEventListener("change", onAppCategory);
  document.getElementById("app-list").addEventListener("click", onRestore);
  window.addEventListener("resize", moveThumb);

  const initialPage = location.hash === "#settings" ? "settings" : location.hash === "#pay" ? "pay" : "board";
  showPage(initialPage);

  function selectView(view) {
    currentView = view;
    document.querySelectorAll("[data-view]").forEach((button) => {
      button.setAttribute("aria-selected", button.dataset.view === view ? "true" : "false");
    });
    moveThumb();
    const body = document.getElementById("board-body");
    const swap = async () => {
      try {
        await loadDashboard();
      } finally {
        body.classList.remove("is-fading");
      }
    };
    if (!boardReady) {
      swap();
      return;
    }
    body.classList.add("is-fading");
    window.setTimeout(swap, reducedMotion ? 150 : 240);
  }

  function showPage(name) {
    document.querySelectorAll(".page").forEach((page) => {
      page.classList.toggle("is-shown", page.id === "page-" + name);
    });
    document.querySelectorAll(".page-link").forEach((link) => {
      link.classList.toggle("is-current", link.dataset.page === name);
    });
    if (name === "settings") loadSettings();
    if (name === "pay") loadBilling();
    if (name === "board") {
      requestAnimationFrame(moveThumb);
      if (!boardReady) selectView(currentView);
    }
  }

  async function loadDashboard() {
    const token = ++loadToken;
    try {
      const data = await fetchJson("/api/dashboard?view=" + encodeURIComponent(currentView));
      if (token !== loadToken) return;
      renderDashboard(data);
      boardReady = true;
      document.getElementById("error-banner").hidden = true;
    } catch (error) {
      if (token !== loadToken) return;
      document.getElementById("error-banner").hidden = false;
    }
  }

  function renderDashboard(data) {
    const animate = !introPlayed && !reducedMotion;
    introPlayed = true;
    document.getElementById("date-label").textContent = data.date_label;
    document.getElementById("range-label").textContent = data.range_label;
    document.getElementById("demo-banner").hidden = !data.demo_data;
    document.getElementById("collection-note").textContent = data.collection.note;
    document.getElementById("compare-title").textContent = data.comparison.label;
    countUp(totalEl, data.total_seconds, animate);
    renderLegend(data.categories, data.total_seconds);
    drawDonut(data.categories, animate);
    renderCompare(data);
    renderRanking(data.ranking, animate);
    renderTrend(data, animate);
    renderAI(data.view);
    requestAnimationFrame(moveThumb);
  }

  function renderLegend(categories, total) {
    legendEl.replaceChildren();
    categories.forEach((category) => {
      const item = document.createElement("li");
      const swatch = document.createElement("i");
      swatch.className = "swatch";
      if (/^#[0-9a-fA-F]{6}$/.test(category.color)) swatch.style.background = category.color;
      const name = document.createElement("span");
      name.className = "name";
      name.textContent = category.label;
      const meta = document.createElement("span");
      meta.className = "meta";
      const share = total ? Math.round((category.seconds / total) * 100) : 0;
      meta.textContent = formatDuration(category.seconds) + " · " + share + "%";
      item.append(swatch, name, meta);
      legendEl.appendChild(item);
    });
  }

  function drawDonut(categories, animate) {
    const group = document.getElementById("donut-segs");
    group.replaceChildren();
    const radius = 50;
    const circumference = 2 * Math.PI * radius;
    const total = categories.reduce((sum, category) => sum + category.seconds, 0);
    let walked = 0;
    categories.forEach((category) => {
      if (!total || !category.seconds) return;
      const length = (category.seconds / total) * circumference;
      const circle = document.createElementNS("http://www.w3.org/2000/svg", "circle");
      circle.setAttribute("class", "donut-seg");
      circle.setAttribute("cx", "60");
      circle.setAttribute("cy", "60");
      circle.setAttribute("r", String(radius));
      circle.setAttribute("fill", "none");
      circle.setAttribute("stroke-width", "8");
      if (/^#[0-9a-fA-F]{6}$/.test(category.color)) circle.setAttribute("stroke", category.color);
      circle.style.strokeDashoffset = String(circumference * 0.25 - walked);
      const finalDash = length + " " + (circumference - length);
      if (animate) {
        circle.style.strokeDasharray = "0 " + circumference;
        requestAnimationFrame(() => {
          requestAnimationFrame(() => {
            circle.style.strokeDasharray = finalDash;
          });
        });
      } else {
        circle.style.strokeDasharray = finalDash;
      }
      group.appendChild(circle);
      walked += length;
    });
  }

  function renderCompare(data) {
    const delta = data.comparison.delta_seconds;
    const deltaEl = document.getElementById("delta");
    deltaEl.textContent = formatDelta(delta);
    deltaEl.classList.toggle("is-up", delta > 0);
    deltaEl.classList.toggle("is-down", delta < 0);
    document.getElementById("compare-detail").textContent =
      "到此刻 " + formatDuration(data.comparison.current_seconds) +
      " · " + data.comparison.previous_label + " " + formatDuration(data.comparison.previous_seconds);
    document.getElementById("fun-note").textContent = data.entertainment.text;
  }

  function renderRanking(items, animate) {
    rankingEl.replaceChildren();
    if (!items.length) {
      const empty = document.createElement("li");
      empty.className = "empty";
      empty.textContent = "还没有时长。在 macOS 上运行采集器，或先写入演示数据。";
      rankingEl.appendChild(empty);
      return;
    }
    const max = Math.max(...items.map((item) => item.seconds), 1);
    items.forEach((item, index) => {
      const row = document.createElement("li");
      row.className = "rank";
      const name = document.createElement("span");
      name.className = "rank-name";
      name.textContent = item.display_name;
      const hit = document.createElement("div");
      hit.className = "bar-hit";
      const fill = document.createElement("div");
      fill.className = "bar-fill";
      if (/^#[0-9a-fA-F]{6}$/.test(item.color)) fill.style.background = item.color;
      const width = (item.seconds / max) * 100 + "%";
      if (animate) {
        fill.style.transitionDelay = Math.min(index, 6) * 40 + "ms";
        requestAnimationFrame(() => {
          requestAnimationFrame(() => {
            fill.style.width = width;
          });
        });
      } else {
        fill.style.width = width;
      }
      const tip = document.createElement("div");
      tip.className = "tip";
      tip.setAttribute("role", "tooltip");
      tip.textContent = item.display_name + " · " + formatDuration(item.seconds);
      hit.append(fill, tip);
      const time = document.createElement("span");
      time.className = "rank-time";
      time.textContent = formatDuration(item.seconds);
      row.append(name, hit, time);
      rankingEl.appendChild(row);
    });
  }

  function renderTrend(data, animate) {
    const show = data.view !== "today";
    trendCard.hidden = !show;
    trendEl.replaceChildren();
    if (!show) return;
    const max = Math.max(...data.trend.map((point) => point.seconds), 1);
    data.trend.forEach((point) => {
      const col = document.createElement("div");
      col.className = "trend-col";
      const stack = document.createElement("div");
      stack.className = "trend-stack";
      CATEGORIES.forEach(([key]) => {
        const seg = document.createElement("span");
        seg.className = "trend-seg";
        const category = data.categories.find((item) => item.key === key);
        if (category && /^#[0-9a-fA-F]{6}$/.test(category.color)) seg.style.background = category.color;
        const seconds = (point.categories && point.categories[key]) || 0;
        const height = (seconds / max) * 100 + "%";
        if (animate) {
          requestAnimationFrame(() => {
            requestAnimationFrame(() => {
              seg.style.height = height;
            });
          });
        } else {
          seg.style.height = height;
        }
        stack.appendChild(seg);
      });
      const label = document.createElement("span");
      label.className = "trend-label";
      label.textContent = point.label;
      const tip = document.createElement("div");
      tip.className = "tip";
      tip.setAttribute("role", "tooltip");
      tip.textContent = point.date + " · " + formatDuration(point.seconds);
      col.append(tip, stack, label);
      trendEl.appendChild(col);
    });
  }

  function renderAI(view) {
    const show = view === "today";
    aiCard.hidden = !show;
    const locked = document.getElementById("ai-locked");
    const preview = document.getElementById("ai-preview");
    if (!show) return;
    if (previewOn) {
      locked.hidden = true;
      preview.hidden = false;
      typewrite(document.getElementById("ai-text"), PREVIEW_TEXT);
    } else {
      locked.hidden = false;
      preview.hidden = true;
      window.clearTimeout(typeTimer);
      document.getElementById("ai-text").textContent = "";
    }
  }

  function typewrite(el, text) {
    window.clearTimeout(typeTimer);
    if (reducedMotion) {
      el.textContent = text;
      return;
    }
    el.textContent = "";
    let index = 0;
    const step = () => {
      index += 1;
      el.textContent = text.slice(0, index);
      if (index < text.length) typeTimer = window.setTimeout(step, 28);
    };
    step();
  }

  function countUp(el, seconds, animate) {
    const token = ++countToken;
    if (!animate) {
      el.textContent = formatDuration(seconds);
      return;
    }
    const started = performance.now();
    const frame = (now) => {
      if (token !== countToken) return;
      const progress = Math.min(1, (now - started) / GROW_MS);
      const eased = 1 - Math.pow(1 - progress, 3);
      el.textContent = formatDuration(seconds * eased);
      if (progress < 1) requestAnimationFrame(frame);
    };
    requestAnimationFrame(frame);
  }

  function moveThumb() {
    const selected = document.querySelector("[data-view][aria-selected='true']");
    const thumb = document.getElementById("range-thumb");
    const list = document.getElementById("range-tabs");
    if (!selected || !thumb || list.offsetParent === null) return;
    const listBox = list.getBoundingClientRect();
    const box = selected.getBoundingClientRect();
    thumb.style.width = box.width + "px";
    thumb.style.transform = "translateX(" + (box.left - listBox.left) + "px)";
  }

  async function loadSettings() {
    try {
      const settings = await fetchJson("/api/settings");
      document.getElementById("anonymous").checked = settings.anonymous_mode;
      document.getElementById("consent").checked = settings.cross_device_consent;
      noteForConsent(settings);
      const payload = await fetchJson("/api/apps");
      renderApps(payload.apps);
    } catch (error) {
      document.getElementById("settings-note").textContent = "读不到本机设置。请确认看板服务正在运行。";
    }
  }

  function noteForConsent(settings) {
    const note = document.getElementById("settings-note");
    if (settings.cross_device_consent) {
      note.textContent = "已记下同意意向。当前版本没有上传功能，不会把数据送出这台电脑。";
    } else {
      note.textContent = "数据留在这台电脑。跨设备汇总默认关闭。";
    }
  }

  function renderApps(apps) {
    const list = document.getElementById("app-list");
    list.replaceChildren();
    if (!apps.length) {
      const empty = document.createElement("li");
      empty.className = "empty";
      empty.textContent = "还没有记录。可以在下面按名称预先指定分类。";
      list.appendChild(empty);
      return;
    }
    apps.forEach((app) => {
      const item = document.createElement("li");
      const name = document.createElement("span");
      name.textContent = app.target_key;
      const kind = document.createElement("span");
      kind.className = "app-kind";
      kind.textContent = app.kind === "site" ? "网站" : "App";
      const select = document.createElement("select");
      select.dataset.target = app.target_key;
      select.dataset.kind = app.kind;
      CATEGORIES.forEach(([key, label]) => {
        const option = document.createElement("option");
        option.value = key;
        option.textContent = label;
        option.selected = key === app.category;
        select.appendChild(option);
      });
      item.append(name, kind, select);
      if (app.source === "override") {
        const restore = document.createElement("button");
        restore.type = "button";
        restore.className = "text-button";
        restore.dataset.restore = app.target_key;
        restore.dataset.kind = app.kind;
        restore.textContent = "恢复默认";
        item.appendChild(restore);
      }
      list.appendChild(item);
    });
  }

  async function saveSettings() {
    const note = document.getElementById("settings-note");
    try {
      const saved = await fetchJson("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          anonymous_mode: document.getElementById("anonymous").checked,
          cross_device_consent: document.getElementById("consent").checked,
        }),
      });
      noteForConsent(saved);
      note.textContent = note.textContent + " 已保存在本机。";
    } catch (error) {
      note.textContent = "没有保存成功。";
    }
  }

  async function saveOverride(event) {
    event.preventDefault();
    const form = event.currentTarget;
    const data = new FormData(form);
    await fetchJson("/api/overrides", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        target_key: data.get("target_key"),
        kind: data.get("kind"),
        category: data.get("category"),
      }),
    });
    form.reset();
    loadSettings();
  }

  async function onAppCategory(event) {
    const select = event.target.closest("select");
    if (!select) return;
    await fetchJson("/api/overrides", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        target_key: select.dataset.target,
        kind: select.dataset.kind,
        category: select.value,
      }),
    });
    loadSettings();
  }

  async function onRestore(event) {
    const button = event.target.closest("[data-restore]");
    if (!button) return;
    await fetchJson("/api/overrides", {
      method: "DELETE",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ target_key: button.dataset.restore, kind: button.dataset.kind }),
    });
    loadSettings();
  }

  async function loadBilling() {
    try {
      const billing = await fetchJson("/api/billing");
      document.getElementById("pay-status").textContent = "未解锁";
      document.getElementById("pay-message").textContent = billing.message;
      document.getElementById("pay-button").disabled = true;
    } catch (error) {
      document.getElementById("pay-message").textContent = "读不到本机说明。支付仍然没有接入。";
    }
  }

  function formatDuration(total) {
    const seconds = Math.max(0, Math.round(total));
    const hours = Math.floor(seconds / 3600);
    const minutes = Math.floor((seconds % 3600) / 60);
    if (hours > 0) return hours + "小时" + minutes + "分";
    if (minutes > 0) return minutes + "分钟";
    return seconds + "秒";
  }

  function formatDelta(delta) {
    if (!delta) return "持平";
    const sign = delta > 0 ? "+" : "−";
    return sign + formatDuration(Math.abs(delta));
  }

  async function fetchJson(url, options) {
    const response = await fetch(url, options);
    const payload = await response.json();
    if (!response.ok) throw new Error((payload && payload.error) || "请求失败");
    return payload;
  }
})();
