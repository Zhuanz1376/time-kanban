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

  const HOLD_MS = 420;
  const VIEWS = ["today", "week", "month"];
  const PAGES = ["home", "board", "settings", "pay"];
  let introPlayed = false;
  let currentView = "today";
  let boardReady = false;
  let pageReady = false;
  let quickTarget = null;
  let quickSuppress = false;
  const viewCache = {};
  const viewLoads = {};
  let previewOn = false;
  let countToken = 0;
  let typeTimer = 0;
  let loadToken = 0;
  let focusCategory = null;
  let isolatedCategory = null;
  let latestReport = null;
  const chartTip = document.getElementById("chart-tip");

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
  bindCharts();
  bindWallet();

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

  const hash = location.hash.replace("#", "");
  if (VIEWS.indexOf(hash) >= 0) currentView = hash;
  const initialPage = hash === "settings" || hash === "pay" ? hash : (hash === "board" || VIEWS.indexOf(hash) >= 0) ? "board" : "home";
  showPage(initialPage);
  VIEWS.forEach((view) => loadView(view));

  function selectView(view, options) {
    const instant = options && options.instant;
    const prev = currentView;
    const first = !boardReady;
    currentView = view;
    document.querySelectorAll("[data-view]").forEach((button) => {
      button.setAttribute("aria-selected", button.dataset.view === view ? "true" : "false");
    });
    moveThumb();
    if (prev === view && !first) return;
    const apply = (data) => {
      if (!data || currentView !== view) return;
      document.getElementById("error-banner").hidden = true;
      if (instant || reducedMotion || first) {
        renderDashboard(data);
        boardReady = true;
        return;
      }
      slideBoard(data, prev, view);
    };
    if (viewCache[view]) apply(viewCache[view]);
    else {
      loadView(view).then(apply).catch(() => {
        if (currentView === view) document.getElementById("error-banner").hidden = false;
      });
    }
  }

  function slideBoard(data, prev, view) {
    const body = document.getElementById("board-body");
    const viewport = body.parentNode;
    const dir = VIEWS.indexOf(view) >= VIEWS.indexOf(prev) ? 1 : -1;
    viewport.querySelectorAll(".board-ghost").forEach((node) => node.remove());
    const ghost = body.cloneNode(true);
    ghost.removeAttribute("id");
    ghost.querySelectorAll("[id]").forEach((node) => node.removeAttribute("id"));
    ghost.classList.add("board-ghost");
    ghost.setAttribute("aria-hidden", "true");
    viewport.appendChild(ghost);
    hideTip();
    renderDashboard(data);
    boardReady = true;
    body.classList.remove("slide-from-right", "slide-from-left");
    void body.offsetWidth;
    body.classList.add(dir > 0 ? "slide-from-right" : "slide-from-left");
    ghost.classList.add(dir > 0 ? "ghost-to-left" : "ghost-to-right");
    window.setTimeout(() => {
      ghost.remove();
      body.classList.remove("slide-from-right", "slide-from-left");
    }, 360);
  }

  function loadView(view) {
    if (viewCache[view]) return Promise.resolve(viewCache[view]);
    if (viewLoads[view]) return viewLoads[view];
    const token = ++loadToken;
    viewLoads[view] = fetchJson("/api/dashboard?view=" + encodeURIComponent(view)).then((data) => {
      viewCache[view] = data;
      paintWallet(data);
      if (view === "today" && document.getElementById("date-label").textContent === "今天") {
        document.getElementById("date-label").textContent = data.date_label;
      }
      return data;
    }).finally(() => {
      if (token) delete viewLoads[view];
    });
    return viewLoads[view];
  }

  function paintWallet(data) {
    const el = document.getElementById("wallet-" + data.view);
    if (!el || typeof formatDuration !== "function") return;
    el.textContent = formatDuration(data.total_seconds);
  }

  function showPage(name, options) {
    const next = document.getElementById("page-" + name);
    const prev = document.querySelector(".page.is-shown");
    const same = prev === next;
    document.querySelectorAll(".page-link").forEach((link) => {
      link.classList.toggle("is-current", link.dataset.page === name);
    });
    if (!same && prev && next) {
      document.querySelectorAll(".page.is-leaving").forEach((page) => {
        page.classList.remove("is-leaving", "leave-left", "leave-right");
      });
      const prevName = prev.id.replace("page-", "");
      const dir = PAGES.indexOf(name) >= PAGES.indexOf(prevName) ? 1 : -1;
      const slide = pageReady && !reducedMotion && !(options && options.instant);
      prev.classList.remove("is-shown", "slide-from-left", "slide-from-right");
      next.classList.remove("slide-from-left", "slide-from-right");
      next.classList.add("is-shown");
      if (slide) {
        prev.classList.add("is-leaving", dir > 0 ? "leave-left" : "leave-right");
        next.classList.add(dir > 0 ? "slide-from-right" : "slide-from-left");
        window.setTimeout(() => {
          prev.classList.remove("is-leaving", "leave-left", "leave-right");
          next.classList.remove("slide-from-left", "slide-from-right");
        }, 360);
      }
    }
    pageReady = true;
    closeQuick();
    if (name === "settings") loadSettings();
    if (name === "pay") loadBilling();
    if (name === "board") {
      requestAnimationFrame(moveThumb);
      if (!boardReady && !(options && options.skipLoad)) selectView(currentView, { instant: true });
    }
  }

  function openPeriod(view) {
    const onBoard = document.getElementById("page-board").classList.contains("is-shown");
    closeQuick();
    if (!onBoard) {
      currentView = view;
      showPage("board", { skipLoad: true });
      selectView(view, { instant: true });
      return;
    }
    selectView(view);
  }

  function renderDashboard(data) {
    latestReport = data;
    const animate = !introPlayed && !reducedMotion;
    introPlayed = true;
    const viewport = document.querySelector(".board-viewport");
    if (viewport) viewport.classList.toggle("is-intro", animate);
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
    applyChartFocus();
    requestAnimationFrame(moveThumb);
  }

  function renderLegend(categories, total) {
    legendEl.replaceChildren();
    categories.forEach((category) => {
      const item = document.createElement("li");
      const button = document.createElement("button");
      button.type = "button";
      button.className = "legend-btn";
      button.dataset.legend = category.key;
      button.dataset.cat = category.key;
      button.dataset.tip = tipLine(category.label, category.seconds, total);
      button.setAttribute("aria-pressed", "false");
      const swatch = document.createElement("i");
      swatch.className = "swatch";
      swatch.setAttribute("aria-hidden", "true");
      if (/^#[0-9a-fA-F]{6}$/.test(category.color)) swatch.style.background = category.color;
      const name = document.createElement("span");
      name.className = "name";
      name.textContent = category.label;
      const meta = document.createElement("span");
      meta.className = "meta";
      meta.textContent = formatDuration(category.seconds) + " · " + shareText(category.seconds, total);
      button.append(swatch, name, meta);
      item.appendChild(button);
      legendEl.appendChild(item);
    });
  }

  function capsuleArc(cx, cy, radius, start, end) {
    const sweep = Math.max(0.02, end - start);
    const large = sweep > Math.PI ? 1 : 0;
    const point = (angle) => [
      (cx + Math.cos(angle) * radius).toFixed(2),
      (cy + Math.sin(angle) * radius).toFixed(2),
    ];
    const [x0, y0] = point(start);
    const [x1, y1] = point(start + sweep);
    return "M " + x0 + " " + y0 + " A " + radius + " " + radius + " 0 " + large + " 1 " + x1 + " " + y1;
  }

  function drawDonut(categories, animate) {
    const group = document.getElementById("donut-segs");
    group.replaceChildren();
    const total = categories.reduce((sum, category) => sum + category.seconds, 0);
    const pieces = categories.filter((category) => category.seconds > 0);
    if (!total || !pieces.length) return;
    const radius = 43;
    const cap = 9 / radius;
    const breath = pieces.length > 1 ? 0.16 : 0.28;
    const usable = Math.PI * 2 - breath * pieces.length;
    let cursor = -Math.PI / 2;
    pieces.forEach((category) => {
      const slot = usable * (category.seconds / total);
      const slotStart = cursor + breath / 2;
      const slotEnd = slotStart + slot;
      let drawStart = slotStart + cap;
      let drawEnd = slotEnd - cap;
      if (drawEnd - drawStart < 0.06) {
        const mid = (slotStart + slotEnd) / 2;
        drawStart = mid - 0.03;
        drawEnd = mid + 0.03;
      }
      const mid = (drawStart + drawEnd) / 2;
      const explode = 4;
      const piece = document.createElementNS("http://www.w3.org/2000/svg", "g");
      piece.setAttribute("class", "donut-piece");
      piece.style.setProperty("--dx", (Math.cos(mid) * explode).toFixed(2) + "px");
      piece.style.setProperty("--dy", (Math.sin(mid) * explode).toFixed(2) + "px");
      piece.dataset.cat = category.key;
      piece.dataset.tip = tipLine(category.label, category.seconds, total);
      piece.setAttribute("tabindex", "0");
      piece.setAttribute("role", "button");
      piece.setAttribute("aria-label", piece.dataset.tip);
      const d = capsuleArc(60, 60, radius, drawStart, drawEnd);
      const hit = document.createElementNS("http://www.w3.org/2000/svg", "path");
      hit.setAttribute("class", "donut-hit");
      hit.setAttribute("d", d);
      const slice = document.createElementNS("http://www.w3.org/2000/svg", "path");
      slice.setAttribute("class", "donut-slice" + (animate && !reducedMotion ? " is-growing" : ""));
      slice.setAttribute("d", d);
      if (/^#[0-9a-fA-F]{6}$/.test(category.color)) slice.style.setProperty("--slice", category.color);
      const visual = document.createElementNS("http://www.w3.org/2000/svg", "g");
      visual.setAttribute("class", "donut-visual");
      visual.appendChild(slice);
      piece.append(hit, visual);
      group.appendChild(piece);
      cursor = slotEnd + breath / 2;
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
      row.dataset.cat = item.category;
      row.dataset.tip = tipLine(item.display_name, item.seconds, totalSeconds());
      row.tabIndex = 0;
      row.setAttribute("role", "button");
      row.setAttribute("aria-label", row.dataset.tip);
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
      hit.appendChild(fill);
      const time = document.createElement("span");
      time.className = "rank-time";
      time.textContent = formatDuration(item.seconds);
      const face = document.createElement("div");
      face.className = "chart-face";
      face.append(name, hit, time);
      row.appendChild(face);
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
        const face = document.createElement("span");
        face.className = "chart-face";
        const fill = document.createElement("span");
        fill.className = "seg-fill";
        const category = data.categories.find((item) => item.key === key);
        if (category && /^#[0-9a-fA-F]{6}$/.test(category.color)) fill.style.setProperty("--bar", category.color);
        face.appendChild(fill);
        seg.appendChild(face);
        const seconds = (point.categories && point.categories[key]) || 0;
        const height = (seconds / max) * 100 + "%";
        seg.dataset.cat = key;
        if (seconds > 0 && category) {
          seg.dataset.tip = category.label + " · " + point.date + " · " + formatDuration(seconds) + " · " + shareText(seconds, point.seconds);
          seg.tabIndex = 0;
          seg.setAttribute("role", "button");
          seg.setAttribute("aria-label", seg.dataset.tip);
        } else {
          seg.classList.add("is-empty");
        }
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
      stack.dataset.tip = point.date + " · " + formatDuration(point.seconds) + " · " + shareText(point.seconds, totalSeconds());
      col.append(stack, label);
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

  function shareText(part, total) {
    if (!total) return "0%";
    return Math.round((part / total) * 100) + "%";
  }

  function tipLine(name, seconds, total) {
    return name + " · " + formatDuration(seconds) + " · " + shareText(seconds, total);
  }

  function totalSeconds() {
    return latestReport ? latestReport.total_seconds : 0;
  }

  function placeTip(el) {
    if (!chartTip || !el || !el.dataset || !el.dataset.tip) {
      hideTip();
      return;
    }
    const box = el.getBoundingClientRect();
    chartTip.hidden = false;
    chartTip.replaceChildren();
    const parts = el.dataset.tip.split(" · ");
    const title = document.createElement("strong");
    title.textContent = parts[0] || "";
    const detail = document.createElement("span");
    detail.textContent = parts.slice(1).join(" · ");
    chartTip.append(title, detail);
    chartTip.style.left = (box.left + box.width / 2) + "px";
    chartTip.style.top = Math.max(12, box.top) + "px";
  }

  function hideTip() {
    if (!chartTip) return;
    chartTip.hidden = true;
    chartTip.textContent = "";
  }

  function applyChartFocus() {
    const active = focusCategory || isolatedCategory;
    document.querySelectorAll("[data-cat]").forEach((el) => {
      const match = Boolean(active) && el.dataset.cat === active;
      el.classList.toggle("is-dim", Boolean(active) && !match);
      el.classList.toggle("is-hot", match);
    });
    document.querySelectorAll(".donut-visual").forEach((el) => {
      const piece = el.closest(".donut-piece");
      if (piece && piece === raisedCard && !reducedMotion) return;
      el.style.transform = baseSliceTransform(el);
    });
    document.querySelectorAll("[data-legend]").forEach((el) => {
      const on = isolatedCategory === el.dataset.legend;
      el.classList.toggle("is-isolated", on);
      el.setAttribute("aria-pressed", on ? "true" : "false");
    });
    const status = document.getElementById("legend-status");
    if (!status) return;
    if (!isolatedCategory) {
      status.textContent = "";
      return;
    }
    const name = document.querySelector('[data-legend="' + isolatedCategory + '"] .name');
    status.textContent = "只看" + (name ? name.textContent : "") + "。再点一次显示全部。";
  }

  const CHART_CARDS = ".rank, .trend-seg, .donut-piece";
  let raisedCard = null;

  function baseSliceTransform(el) {
    const piece = el.closest(".donut-piece") || el;
    const dx = piece.style.getPropertyValue("--dx") || "0px";
    const dy = piece.style.getPropertyValue("--dy") || "0px";
    const hot = piece.classList.contains("is-hot") && !reducedMotion;
    return "translate(" + dx + ", " + dy + ")" + (hot ? " scale(1.08)" : "");
  }

  function chartCardFrom(node) {
    if (!node || !node.closest) return null;
    if (node.closest(".lamp, .beam, .frieze, .shore")) return null;
    const card = node.closest(CHART_CARDS);
    if (!card || card.classList.contains("is-empty")) return null;
    return card;
  }

  function visualOf(card) {
    if (!card) return null;
    if (card.classList.contains("donut-piece")) return card.querySelector(".donut-visual");
    return card.querySelector(".chart-face") || card;
  }

  function liftCard(card, event) {
    if (!card || reducedMotion) return;
    const visual = visualOf(card);
    if (!visual) return;
    const box = card.getBoundingClientRect();
    const px = (event.clientX - box.left) / Math.max(box.width, 1) - 0.5;
    const py = (event.clientY - box.top) / Math.max(box.height, 1) - 0.5;
    const rotY = Math.max(-8, Math.min(8, px * 14));
    const rotX = Math.max(-8, Math.min(8, -py * 12));
    const tilt = " perspective(720px) translateY(-6px) scale(1.04) rotateX(" +
      rotX.toFixed(2) + "deg) rotateY(" + rotY.toFixed(2) + "deg)";
    card.classList.add("is-raised", "is-tracking");
    if (visual.classList.contains("donut-visual")) {
      const dx = card.style.getPropertyValue("--dx") || "0px";
      const dy = card.style.getPropertyValue("--dy") || "0px";
      visual.style.transform = "translate(" + dx + ", " + dy + ")" + tilt;
      return;
    }
    visual.style.transform = tilt.trim();
  }

  function settleCard(card) {
    if (!card) return;
    card.classList.remove("is-raised", "is-tracking");
    const visual = visualOf(card);
    if (!visual) return;
    if (visual.classList.contains("donut-visual")) {
      visual.style.transform = baseSliceTransform(visual);
      return;
    }
    visual.style.transform = "";
  }

  function showCardTip(card) {
    if (!card) return;
    focusCategory = card.dataset.cat || focusCategory;
    applyChartFocus();
    if (card.dataset.tip) placeTip(card);
  }

  function bindCharts() {
    const board = document.getElementById("board-body");
    board.addEventListener("pointermove", (event) => {
      const card = chartCardFrom(event.target);
      if (card !== raisedCard) {
        settleCard(raisedCard);
        raisedCard = card;
        if (card) showCardTip(card);
      }
      if (card) liftCard(card, event);
    });
    board.addEventListener("pointerleave", () => {
      settleCard(raisedCard);
      raisedCard = null;
    });
    board.addEventListener("mouseover", (event) => {
      const card = chartCardFrom(event.target);
      if (card) {
        showCardTip(card);
        return;
      }
      const mark = event.target.closest("[data-cat]");
      const tipHost = event.target.closest("[data-tip]");
      if (mark && board.contains(mark)) {
        focusCategory = mark.dataset.cat;
        applyChartFocus();
      }
      if (tipHost && board.contains(tipHost)) placeTip(tipHost);
    });
    board.addEventListener("mouseout", (event) => {
      const next = event.relatedTarget;
      const nextCard = next && next.closest ? chartCardFrom(next) : null;
      const nextMark = next && next.closest ? next.closest("[data-cat]") : null;
      const nextTip = next && next.closest ? next.closest("[data-tip]") : null;
      if (!nextCard && !nextMark) {
        focusCategory = null;
        applyChartFocus();
      }
      if (!nextCard && !nextTip) hideTip();
    });
    board.addEventListener("focusin", (event) => {
      const mark = event.target.closest("[data-cat]");
      if (!mark || !board.contains(mark)) return;
      focusCategory = mark.dataset.cat;
      applyChartFocus();
      placeTip(mark);
    });
    board.addEventListener("focusout", (event) => {
      const next = event.relatedTarget;
      const nextMark = next && next.closest ? next.closest("[data-cat]") : null;
      if (nextMark) return;
      focusCategory = null;
      applyChartFocus();
      hideTip();
    });
    legendEl.addEventListener("click", (event) => {
      const button = event.target.closest("[data-legend]");
      if (!button) return;
      isolatedCategory = isolatedCategory === button.dataset.legend ? null : button.dataset.legend;
      applyChartFocus();
    });
  }

  function closeQuick() {
    const quick = document.getElementById("quick");
    if (!quick) return;
    quick.hidden = true;
    quickTarget = null;
  }

  function openQuick(card) {
    const quick = document.getElementById("quick");
    quickTarget = card.dataset.open;
    document.getElementById("quick-title").textContent = card.dataset.label;
    const box = card.getBoundingClientRect();
    quick.hidden = false;
    quick.style.left = (box.left + box.width / 2) + "px";
    quick.style.top = Math.min(window.innerHeight - 64, box.bottom + 10) + "px";
  }

  function bindWallet() {
    const wallet = document.getElementById("wallet");
    const quick = document.getElementById("quick");
    let timer = 0;
    let origin = null;

    function cancelHold() {
      window.clearTimeout(timer);
      timer = 0;
      if (origin) origin.card.classList.remove("is-pressing");
      origin = null;
    }

    wallet.addEventListener("pointerdown", (event) => {
      const card = event.target.closest(".wallet-card");
      if (!card || event.button > 0) return;
      quickSuppress = false;
      origin = { x: event.clientX, y: event.clientY, card: card };
      card.classList.add("is-pressing");
      timer = window.setTimeout(() => {
        quickSuppress = true;
        if (origin) origin.card.classList.remove("is-pressing");
        openQuick(card);
        origin = null;
      }, HOLD_MS);
    });
    wallet.addEventListener("pointermove", (event) => {
      if (!origin) return;
      const dx = event.clientX - origin.x;
      const dy = event.clientY - origin.y;
      if (dx * dx + dy * dy > 100) cancelHold();
    });
    wallet.addEventListener("pointerup", cancelHold);
    wallet.addEventListener("pointercancel", cancelHold);
    wallet.addEventListener("contextmenu", (event) => event.preventDefault());
    wallet.addEventListener("click", (event) => {
      const card = event.target.closest(".wallet-card");
      if (!card) return;
      if (quickSuppress) {
        quickSuppress = false;
        event.preventDefault();
        return;
      }
      openPeriod(card.dataset.open);
    });
    quick.addEventListener("click", (event) => {
      const act = event.target.closest("[data-act]");
      if (!act || !quickTarget) return;
      const view = quickTarget;
      closeQuick();
      if (act.dataset.act === "open") openPeriod(view);
      if (act.dataset.act === "settings") showPage("settings");
      if (act.dataset.act === "pay") showPage("pay");
    });
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") closeQuick();
    });
    document.addEventListener("pointerdown", (event) => {
      if (!quick || quick.hidden) return;
      if (event.target.closest("#quick") || event.target.closest(".wallet-card")) return;
      closeQuick();
    });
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
