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
  let categoryCatalog = CATEGORIES.map(([key, label]) => ({ key: key, label: label, deletable: false }));

  const HOLD_MS = 420;
  const DISPLAY_COLOR = {
    "#2f5bd0": "#9eb6ff",
    "#0e8a74": "#5dcec0",
    "#c47a14": "#e7b15a",
    "#7c7590": "#c9c2d4",
  };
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
  const shownSnapshot = {};
  let pendingFlipRect = null;
  const FAN = {
    today: { x: 42, y: 0, r: 9 },
    week: { x: -8, y: 6, r: -3.5 },
    month: { x: -36, y: 0, r: -14 },
  };
  const motions = new Map();
  let motionRaf = 0;
  let motionStamp = 0;
  const SPRING_K = 120;
  const SPRING_C = 16;
  let previewOn = false;
  let countToken = 0;
  let typeTimer = 0;
  let loadToken = 0;
  let focusCategory = null;
  let isolatedCategory = null;
  let latestReport = null;
  let coachOpen = false;
  let rankingRestOpen = false;
  const openRankApps = new Set();
  const RANK_LIMIT = 10;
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

  document.querySelector(".top").addEventListener("click", (event) => {
    const button = event.target.closest("[data-page]");
    if (!button || button.disabled) return;
    showPage(button.dataset.page);
  });
  document.getElementById("enter-today").addEventListener("click", () => openPeriod("today"));

  bindCharts();
  bindWallet();

  document.getElementById("anonymous").addEventListener("change", saveSettings);
  document.getElementById("consent").addEventListener("change", saveSettings);
  document.getElementById("override-form").addEventListener("submit", saveOverride);
  document.getElementById("category-form").addEventListener("submit", saveNewCategory);
  document.getElementById("category-list").addEventListener("click", onCategoryClick);
  document.getElementById("coach-open").addEventListener("click", () => {
    coachOpen = !coachOpen;
    syncCoachPanel();
  });
  document.getElementById("coach-form").addEventListener("submit", askCoach);
  document.getElementById("plan-tomorrow").addEventListener("click", () => {
    const box = document.getElementById("tomorrow-goals");
    box.hidden = !box.hidden;
    if (!box.hidden) loadTomorrow();
  });
  document.getElementById("cap-toast-dismiss").addEventListener("click", dismissCapToast);
  document.getElementById("pay-button").addEventListener("click", startCheckout);
  document.getElementById("app-list").addEventListener("change", onAppCategory);
  document.getElementById("app-list").addEventListener("click", onRestore);
  window.addEventListener("resize", moveThumb);
  document.addEventListener("visibilitychange", refreshOpenDurations);
  window.setInterval(refreshOpenDurations, 15000);

  const hash = location.hash.replace("#", "");
  if (VIEWS.indexOf(hash) >= 0) currentView = hash;
  const initialPage = hash === "settings" || hash === "pay" ? hash : (hash === "board" || VIEWS.indexOf(hash) >= 0) ? "board" : "home";
  showPage(initialPage);
  startValley();
  window.setTimeout(revealUi, 900);
  VIEWS.forEach((view) => loadView(view));

  function motionOf(el) {
    let motion = motions.get(el);
    if (!motion) {
      motion = {
        x: 0, y: 0, r: 0, s: 1, rx: 0, ry: 0,
        vx: 0, vy: 0, vr: 0, vs: 0, vrx: 0, vry: 0,
        tx: 0, ty: 0, tr: 0, ts: 1, trx: 0, try_: 0,
        write: writePlain,
      };
      motions.set(el, motion);
    }
    return motion;
  }

  function writePlain(el, motion) {
    el.style.transform = "translate(" + motion.x.toFixed(2) + "px, " + motion.y.toFixed(2) + "px) rotate(" + motion.r.toFixed(2) + "deg) scale(" + motion.s.toFixed(3) + ")";
  }

  function writeTilt(el, motion) {
    el.style.transform = "perspective(720px) translate(" + motion.x.toFixed(2) + "px, " + motion.y.toFixed(2) + "px) scale(" + motion.s.toFixed(3) + ") rotateX(" + motion.rx.toFixed(2) + "deg) rotateY(" + motion.ry.toFixed(2) + "deg)";
  }

  function writeSlide(el, motion) {
    el.style.transform = "translateX(" + motion.x.toFixed(2) + "px)";
  }

  function writeBoardSlide(el, motion) {
    const x = motion.x;
    el.style.transform = "translateX(" + x.toFixed(2) + "px)";
    const viewport = el.parentNode;
    if (!viewport) return;
    const ghost = viewport.querySelector(".board-ghost");
    if (!ghost) return;
    const dir = Number(el.dataset.slideDir) || 1;
    const width = Number(el.dataset.slideWidth) || 0;
    ghost.style.transform = "translateX(" + (x - dir * width).toFixed(2) + "px)";
  }

  function writeDonut(el, motion) {
    const piece = el.closest(".donut-piece");
    const dx = piece ? (piece.style.getPropertyValue("--dx") || "0px") : "0px";
    const dy = piece ? (piece.style.getPropertyValue("--dy") || "0px") : "0px";
    el.style.transform = "translate(" + dx + ", " + dy + ") translateY(" + motion.y.toFixed(2) + "px) scale(" + motion.s.toFixed(3) + ") rotateX(" + motion.rx.toFixed(2) + "deg) rotateY(" + motion.ry.toFixed(2) + "deg)";
  }

  function assignPose(motion, pose, current) {
    ["x", "y", "r", "s", "rx", "ry"].forEach((key) => {
      if (pose[key] == null) return;
      const targetKey = key === "ry" ? "try_" : "t" + key;
      motion[targetKey] = pose[key];
      if (current) motion[key] = pose[key];
    });
  }

  function springTo(el, target, options) {
    if (!el) return;
    const opts = options || {};
    const known = motions.get(el);
    const motion = motionOf(el);
    if (opts.write) motion.write = opts.write;
    if (reducedMotion) {
      assignPose(motion, target, true);
      motion.vx = motion.vy = motion.vr = motion.vs = motion.vrx = motion.vry = 0;
      motion.write(el, motion);
      return;
    }
    if (opts.jump) assignPose(motion, opts.jump, true);
    else if (!known) assignPose(motion, target, true);
    motion.write(el, motion);
    assignPose(motion, target, false);
    if (opts.kick) {
      motion.vx += opts.kick.x || 0;
      motion.vy += opts.kick.y || 0;
      motion.vr += opts.kick.r || 0;
    }
    if (!motionRaf) {
      motionStamp = performance.now();
      motionRaf = requestAnimationFrame(stepSprings);
    }
  }

  function seedMotion(el, pose, write) {
    const motion = motionOf(el);
    if (write) motion.write = write;
    assignPose(motion, pose, true);
    motion.vx = motion.vy = motion.vr = motion.vs = motion.vrx = motion.vry = 0;
    motion.write(el, motion);
  }

  function stepChannel(motion, key, velKey, target, dt) {
    const accel = (target - motion[key]) * SPRING_K - motion[velKey] * SPRING_C;
    motion[velKey] += accel * dt;
    motion[key] += motion[velKey] * dt;
  }

  function springSettled(motion) {
    return Math.abs(motion.x - motion.tx) < 0.6 && Math.abs(motion.y - motion.ty) < 0.6 &&
      Math.abs(motion.r - motion.tr) < 0.2 && Math.abs(motion.s - motion.ts) < 0.004 &&
      Math.abs(motion.rx - motion.trx) < 0.2 && Math.abs(motion.ry - motion.try_) < 0.2 &&
      Math.abs(motion.vx) < 8 && Math.abs(motion.vy) < 8 && Math.abs(motion.vr) < 4 &&
      Math.abs(motion.vs) < 0.05 && Math.abs(motion.vrx) < 4 && Math.abs(motion.vry) < 4;
  }

  function stepSprings(now) {
    const dt = Math.min(0.034, Math.max(0.001, (now - motionStamp) / 1000));
    motionStamp = now;
    let moving = false;
    motions.forEach((motion, el) => {
      if (!el.isConnected) {
        motions.delete(el);
        return;
      }
      stepChannel(motion, "x", "vx", motion.tx, dt);
      stepChannel(motion, "y", "vy", motion.ty, dt);
      stepChannel(motion, "r", "vr", motion.tr, dt);
      stepChannel(motion, "s", "vs", motion.ts, dt);
      stepChannel(motion, "rx", "vrx", motion.trx, dt);
      stepChannel(motion, "ry", "vry", motion.try_, dt);
      if (springSettled(motion)) {
        motion.x = motion.tx;
        motion.y = motion.ty;
        motion.r = motion.tr;
        motion.s = motion.ts;
        motion.rx = motion.trx;
        motion.ry = motion.try_;
        motion.vx = motion.vy = motion.vr = motion.vs = motion.vrx = motion.vry = 0;
        motion.write(el, motion);
        if (el.id === "board-body") {
          const viewport = el.parentNode;
          if (viewport) viewport.querySelectorAll(".board-ghost").forEach((node) => node.remove());
          el.style.transform = "";
        } else if (el.classList.contains("board-ghost")) {
          el.remove();
          motions.delete(el);
        } else if (el.classList.contains("is-leaving")) {
          el.classList.remove("is-leaving", "leave-left", "leave-right");
          el.style.transform = "";
          motions.delete(el);
        }
        return;
      }
      motion.write(el, motion);
      moving = true;
    });
    motionRaf = moving ? requestAnimationFrame(stepSprings) : 0;
  }

  function captureFlip(root) {
    const map = new Map();
    if (!root) return map;
    const rootBox = root.getBoundingClientRect();
    root.querySelectorAll("[data-flip]").forEach((el) => {
      const box = el.getBoundingClientRect();
      map.set(el.dataset.flip, {
        left: box.left - rootBox.left,
        top: box.top - rootBox.top,
        width: box.width,
        height: box.height,
      });
    });
    return map;
  }

  function playFlip(root, first) {
    if (reducedMotion || !root || !first) return;
    const rootBox = root.getBoundingClientRect();
    root.querySelectorAll("[data-flip]").forEach((el) => {
      const prev = first.get(el.dataset.flip);
      if (!prev) return;
      const box = el.getBoundingClientRect();
      const dx = prev.left - (box.left - rootBox.left);
      const dy = prev.top - (box.top - rootBox.top);
      if (Math.abs(dx) < 1 && Math.abs(dy) < 1) return;
      springTo(el, { x: 0, y: 0 }, { jump: { x: dx, y: dy } });
    });
  }

  function playFlipRect(el, rect) {
    if (!el || !rect || reducedMotion) return;
    const box = el.getBoundingClientRect();
    const dx = rect.left - box.left;
    const dy = rect.top - box.top;
    const scale = ((rect.width / Math.max(box.width, 1)) + (rect.height / Math.max(box.height, 1))) / 2;
    springTo(el, { x: 0, y: 0, s: 1 }, {
      jump: { x: dx, y: dy, s: Math.max(0.45, Math.min(scale, 1.2)) },
    });
  }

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
        if (options && options.origin) pendingFlipRect = options.origin;
        renderDashboard(data);
        boardReady = true;
        return;
      }
      slideBoard(data, prev, view);
    };
    if (viewCache[view]) {
      shownSnapshot[view] = dashboardSnapshot(viewCache[view]);
      apply(viewCache[view]);
      refreshView(view);
    } else {
      fetchFresh(view).then((data) => {
        shownSnapshot[view] = dashboardSnapshot(data);
        apply(data);
      }).catch(() => {
        if (currentView === view) document.getElementById("error-banner").hidden = false;
      });
    }
  }

  function dashboardSnapshot(data) {
    if (!data) return "";
    return JSON.stringify({
      total: data.total_seconds,
      categories: data.categories,
      ranking: data.ranking,
      comparison: data.comparison,
      trend: data.trend,
      demo: data.demo_data,
      goals: data.goals,
    });
  }

  function boardIsSliding() {
    const body = document.getElementById("board-body");
    const motion = body && motions.get(body);
    return Boolean(motion && Math.abs(motion.x - motion.tx) > 12);
  }

  function paintFresh(view, data) {
    if (!data || currentView !== view || document.body.dataset.page !== "board") return;
    const next = dashboardSnapshot(data);
    if (shownSnapshot[view] === next) return;
    if (boardIsSliding()) {
      window.setTimeout(() => paintFresh(view, data), 180);
      return;
    }
    shownSnapshot[view] = next;
    renderDashboard(data);
  }

  function slideBoard(data, prev, view) {
    const body = document.getElementById("board-body");
    const viewport = body.parentNode;
    const dir = VIEWS.indexOf(view) >= VIEWS.indexOf(prev) ? 1 : -1;
    const width = Math.max(viewport.clientWidth || 0, 360);
    const slideFromRight = "slide-from-right";
    body.dataset.slide = dir > 0 ? slideFromRight : "slide-from-left";
    const existing = motions.get(body);
    const sliding = existing && Math.abs(existing.x) > 28;
    const startX = sliding ? existing.x : dir * width;
    viewport.querySelectorAll(".board-ghost").forEach((node) => {
      motions.delete(node);
      node.remove();
    });
    const ghost = body.cloneNode(true);
    ghost.removeAttribute("id");
    ghost.querySelectorAll("[id]").forEach((node) => node.removeAttribute("id"));
    ghost.classList.add("board-ghost");
    ghost.setAttribute("aria-hidden", "true");
    ghost.querySelectorAll("[data-flip]").forEach((node) => {
      node.style.transform = "";
    });
    ghost.style.transform = "translateX(" + (startX - dir * width).toFixed(2) + "px)";
    viewport.appendChild(ghost);
    hideTip();
    const first = sliding ? null : captureFlip(body);
    renderDashboard(data);
    boardReady = true;
    body.dataset.slideDir = String(dir);
    body.dataset.slideWidth = String(width);
    if (sliding) {
      springTo(body, { x: 0 }, { write: writeBoardSlide });
    } else {
      springTo(body, { x: 0 }, { write: writeBoardSlide, jump: { x: startX } });
      playFlip(body, first);
    }
  }

  function fetchFresh(view) {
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

  function loadView(view) {
    if (viewCache[view]) return Promise.resolve(viewCache[view]);
    return fetchFresh(view);
  }

  function refreshView(view) {
    return fetchFresh(view).then((data) => {
      paintFresh(view, data);
      return data;
    }).catch(() => {});
  }

  function refreshOpenDurations() {
    if (document.hidden) return;
    const page = document.body.dataset.page;
    if (page === "board" && boardReady) refreshView(currentView);
    else if (page === "home") VIEWS.forEach((view) => fetchFresh(view));
  }

  function tuneColor(color) {
    if (!color) return color;
    return DISPLAY_COLOR[String(color).toLowerCase()] || color;
  }

  function paintWallet(data) {
    const el = document.getElementById("wallet-" + data.view);
    if (!el || typeof formatDuration !== "function") return;
    el.textContent = formatDuration(data.total_seconds);
    revealUi();
  }

  let revealed = false;

  function revealUi() {
    if (revealed) return;
    revealed = true;
    const loader = document.getElementById("loader");
    if (reducedMotion) {
      if (loader) loader.remove();
      document.body.classList.add("is-ready");
      return;
    }
    document.body.classList.add("is-ready");
    if (!loader) return;
    loader.classList.add("is-leaving");
    loader.style.pointerEvents = "none";
    window.setTimeout(() => loader.remove(), 1000);
  }

  function startValley() {
    const valleyColors = ["#b89258", "#b56a48", "#b56a7c", "#9a628f", "#7468a8", "#b0a468", "#5d7d4e"];
    const canvas = document.getElementById("valley");
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    const pointer = { x: -9999, y: -9999 };
    const blooms = [];
    function unit(index, salt) {
      const roll = Math.sin(index * 12.9898 + salt) * 43758.5453;
      return roll - Math.floor(roll);
    }
    function seed() {
      blooms.length = 0;
      const width = window.innerWidth;
      const height = window.innerHeight;
      const plan = [
        { count: 70, depth: 0, kind: "orb" },
        { count: 46, depth: 1, kind: "moss" },
        { count: 54, depth: 1, kind: "bloom" },
        { count: 28, depth: 2, kind: "bloom" },
        { count: 18, depth: 2, kind: "leaf" },
      ];
      let index = 0;
      plan.forEach((group) => {
        for (let n = 0; n < group.count; n += 1) {
          const across = unit(index, 1.7);
          const down = unit(index, 9.2);
          const edge = Math.min(across, 1 - across);
          const floor = group.depth === 0 ? 0.28 + down * 0.62 : 0.46 + down * 0.52 + edge * 0.08;
          const size = group.depth === 0 ? 10 + unit(index, 3) * 28 : group.depth === 1 ? 7 + unit(index, 4) * 16 : 14 + unit(index, 5) * 22;
          blooms.push({
            x: across * width,
            y: Math.min(0.98, floor) * height,
            size: size,
            phase: index * 0.37,
            depth: group.depth,
            kind: group.kind,
            color: valleyColors[index % valleyColors.length],
            ox: 0,
            oy: 0,
            glow: 0.4,
          });
          index += 1;
        }
      });
    }
    function resize() {
      const ratio = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.floor(window.innerWidth * ratio);
      canvas.height = Math.floor(window.innerHeight * ratio);
      ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
      seed();
    }
    function drawBloom(x, y, size, rot, alpha, kind, color) {
      ctx.save();
      ctx.translate(x, y);
      ctx.rotate(rot);
      ctx.globalAlpha = alpha;
      if (kind === "orb") {
        ctx.beginPath();
        ctx.arc(0, 0, size, 0, Math.PI * 2);
        ctx.fillStyle = color;
        ctx.fill();
      } else if (kind === "moss" || kind === "leaf") {
        ctx.beginPath();
        ctx.ellipse(0, 0, size * (kind === "moss" ? 1.4 : 0.42), size * (kind === "moss" ? 0.55 : 1.15), 0.4, 0, Math.PI * 2);
        ctx.fillStyle = kind === "moss" ? "#2f6a45" : "#7ea35a";
        ctx.fill();
      } else {
        for (let petal = 0; petal < 5; petal += 1) {
          ctx.rotate((Math.PI * 2) / 5);
          ctx.beginPath();
          ctx.ellipse(0, size * 0.46, size * 0.28, size * 0.55, 0, 0, Math.PI * 2);
          ctx.fillStyle = color;
          ctx.fill();
        }
        ctx.beginPath();
        ctx.arc(0, 0, size * 0.18, 0, Math.PI * 2);
        ctx.fillStyle = "#f3e2a2";
        ctx.fill();
      }
      ctx.restore();
    }
    function frame(time) {
      const width = window.innerWidth;
      const height = window.innerHeight;
      ctx.clearRect(0, 0, width, height);
      const sky = ctx.createLinearGradient(0, 0, 0, height);
      sky.addColorStop(0, "#070b09");
      sky.addColorStop(0.42, "#102018");
      sky.addColorStop(1, "#07110c");
      ctx.fillStyle = sky;
      ctx.fillRect(0, 0, width, height);
      ctx.fillStyle = "#163222";
      ctx.beginPath();
      ctx.moveTo(0, height * 0.62);
      ctx.quadraticCurveTo(width * 0.22, height * 0.4, width * 0.48, height * 0.58);
      ctx.quadraticCurveTo(width * 0.72, height * 0.74, width, height * 0.48);
      ctx.lineTo(width, height);
      ctx.lineTo(0, height);
      ctx.fill();
      ctx.fillStyle = "#0d2418";
      ctx.beginPath();
      ctx.moveTo(0, height * 0.78);
      ctx.quadraticCurveTo(width * 0.35, height * 0.6, width * 0.7, height * 0.8);
      ctx.quadraticCurveTo(width * 0.86, height * 0.9, width, height * 0.7);
      ctx.lineTo(width, height);
      ctx.lineTo(0, height);
      ctx.fill();
      blooms.forEach((bloom) => {
        const dx = bloom.x - pointer.x;
        const dy = bloom.y - pointer.y;
        const dist = Math.hypot(dx, dy) || 1;
        const reach = 120 + bloom.depth * 50;
        const depthScale = 0.45 + bloom.depth * 0.4;
        if (!reducedMotion && dist < reach) {
          const push = (1 - dist / reach) * 18 * depthScale;
          bloom.ox += (dx / dist) * push * 0.08;
          bloom.oy += (dy / dist) * push * 0.08;
          bloom.glow += (1 - bloom.glow) * 0.14;
        } else {
          bloom.glow += ((0.28 + bloom.depth * 0.12) - bloom.glow) * 0.04;
        }
        bloom.ox *= 0.94;
        bloom.oy *= 0.94;
        const drift = reducedMotion ? 0 : Math.sin(time * (0.00018 + bloom.depth * 0.00012) + bloom.phase) * (4 + bloom.depth * 4);
        const x = bloom.x + bloom.ox * depthScale + drift;
        const y = bloom.y + bloom.oy * depthScale + drift * 0.28;
        ctx.globalAlpha = (0.05 + bloom.glow * 0.1) * (0.35 + bloom.depth * 0.16);
        ctx.fillStyle = bloom.color;
        ctx.beginPath();
        ctx.arc(x, y, bloom.size * (bloom.kind === "orb" ? 2.4 : 1.6), 0, Math.PI * 2);
        ctx.fill();
        drawBloom(x, y, bloom.size, bloom.phase + drift * 0.02, 0.14 + bloom.glow * 0.16, bloom.kind, bloom.color);
      });
      ctx.globalAlpha = 1;
      const shade = ctx.createRadialGradient(width * 0.5, height * 0.28, height * 0.05, width * 0.5, height * 0.42, height * 0.78);
      shade.addColorStop(0, "rgba(5, 8, 7, 0.62)");
      shade.addColorStop(0.42, "rgba(5, 8, 7, 0.28)");
      shade.addColorStop(1, "rgba(5, 8, 7, 0)");
      ctx.fillStyle = shade;
      ctx.fillRect(0, 0, width, height);
      if (!reducedMotion) requestAnimationFrame(frame);
    }
    window.addEventListener("pointermove", (event) => {
      pointer.x = event.clientX;
      pointer.y = event.clientY;
    });
    window.addEventListener("resize", () => {
      resize();
      if (reducedMotion) frame(0);
    });
    resize();
    frame(0);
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
        motions.delete(page);
        page.classList.remove("is-leaving", "leave-left", "leave-right");
        page.style.transform = "";
      });
      const prevName = prev.id.replace("page-", "");
      const dir = PAGES.indexOf(name) >= PAGES.indexOf(prevName) ? 1 : -1;
      const slide = pageReady && !reducedMotion && !(options && options.instant);
      prev.classList.remove("is-shown", "slide-from-left", "slide-from-right");
      next.classList.remove("slide-from-left", "slide-from-right");
      next.classList.add("is-shown");
      if (slide) {
        const travel = dir * Math.max(next.clientWidth || 0, 420);
        const slideFromRight = "slide-from-right";
        next.dataset.slide = dir > 0 ? slideFromRight : "slide-from-left";
        prev.classList.add("is-leaving", dir > 0 ? "leave-left" : "leave-right");
        const leaving = motions.get(next);
        if (leaving && Math.abs(leaving.x) > 24) {
          springTo(next, { x: 0 }, { write: writeSlide, kick: { x: dir * 360 } });
        } else {
          springTo(next, { x: 0 }, { write: writeSlide, jump: { x: travel } });
        }
        springTo(prev, { x: dir > 0 ? -travel * 0.4 : travel * 0.4 }, { write: writeSlide, jump: { x: 0 } });
      } else {
        next.style.transform = "";
        prev.style.transform = "";
      }
    }
    pageReady = true;
    document.body.dataset.page = name;
    closeQuick();
    if (name === "settings") loadSettings();
    if (name === "pay") loadBilling();
    if (name === "board") {
      requestAnimationFrame(moveThumb);
      if (!boardReady && !(options && options.skipLoad)) selectView(currentView, { instant: true });
    }
  }

  function openPeriod(view) {
    const card = document.querySelector('.wallet-card[data-open="' + view + '"]');
    const origin = card ? card.getBoundingClientRect() : null;
    const onBoard = document.getElementById("page-board").classList.contains("is-shown");
    closeQuick();
    if (!onBoard) {
      poseFan(card);
      currentView = view;
      pendingFlipRect = origin;
      showPage("board", { skipLoad: true });
      selectView(view, { instant: true, origin: origin });
      return;
    }
    selectView(view);
  }

  function renderDashboard(data) {
    const board = document.getElementById("board-body");
    const first = captureFlip(board);
    latestReport = data;
    const animate = !introPlayed && !reducedMotion;
    introPlayed = true;
    const viewport = document.querySelector(".board-viewport");
    if (viewport) viewport.classList.toggle("is-intro", animate);
    document.getElementById("date-label").textContent = data.date_label;
    document.getElementById("range-label").textContent = data.range_label;
    const localBadge = document.querySelector(".local-badge");
    if (localBadge) localBadge.hidden = !!data.demo_data;
    document.getElementById("compare-title").textContent = data.comparison.label;
    countUp(totalEl, data.total_seconds, animate);
    renderLegend(data.categories, data.total_seconds);
    drawDonut(data.categories, animate);
    renderCompare(data);
    renderRanking(data.ranking, animate);
    renderTrend(data, animate);
    renderGoals(data);
    renderAI(data);
    syncCapToast(data);
    syncCoachPanel();
    applyChartFocus();
    playFlip(board, first);
    if (pendingFlipRect) {
      playFlipRect(board.querySelector("[data-flip='summary']"), pendingFlipRect);
      pendingFlipRect = null;
    }
    requestAnimationFrame(moveThumb);
  }

  function renderLegend(categories, total) {
    legendEl.replaceChildren();
    categories.forEach((category) => {
      const item = document.createElement("li");
      item.dataset.flip = "legend-" + category.key;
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
      if (/^#[0-9a-fA-F]{6}$/.test(category.color)) swatch.style.background = tuneColor(category.color);
      const name = document.createElement("span");
      name.className = "name";
      name.textContent = category.label;
      const meta = document.createElement("span");
      meta.className = "meta";
      const goal = latestReport && (latestReport.goals || []).find((item) => item.key === category.key);
      meta.textContent = goal
        ? formatDuration(category.seconds) + " / " + formatGoal(goal.seconds)
        : formatDuration(category.seconds) + " · " + shareText(category.seconds, total);
      if (goal && goal.over) button.classList.add("is-over");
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
      if (/^#[0-9a-fA-F]{6}$/.test(category.color)) slice.style.setProperty("--slice", tuneColor(category.color));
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
    document.getElementById("compare-detail").textContent = situationLine(data);
    document.getElementById("fun-note").textContent = data.demo_data ? "" : data.entertainment.text;
    const bars = document.getElementById("compare-bars");
    if (bars) {
      bars.replaceChildren();
      const current = data.comparison.current_seconds;
      const previous = data.comparison.previous_seconds;
      const max = Math.max(current, previous, 1);
      [[ "这段", current, true ], [ data.comparison.previous_label, previous, false ]].forEach(([label, seconds, mark]) => {
        const row = document.createElement("div");
        row.className = "cmp-row";
        const name = document.createElement("span");
        name.textContent = label;
        const track = document.createElement("span");
        track.className = "cmp-track";
        const fill = document.createElement("span");
        fill.className = "cmp-fill";
        if (mark) {
          fill.classList.toggle("is-up", delta > 0);
          fill.classList.toggle("is-down", delta < 0);
        }
        fill.style.width = (seconds / max) * 100 + "%";
        track.appendChild(fill);
        const time = document.createElement("span");
        time.textContent = formatDuration(seconds);
        row.append(name, track, time);
        bars.appendChild(row);
      });
    }
    drawSpark(data);
  }

  function situationLine(data) {
    if (!data || data.demo_data) return "";
    const ranked = data.categories.slice().sort((a, b) => b.seconds - a.seconds);
    const top = ranked[0];
    if (!top || !top.seconds) return "这一阵还很安静。";
    const play = data.categories.find((item) => item.key === "entertainment");
    let line = top.label + "占去了最多的时间。";
    if (play && play.seconds > top.seconds * 0.35 && play.key !== top.key) line += "娱乐也穿插进来了。";
    if (data.comparison.delta_seconds > 0) line += "比上一同期更满一些。";
    else if (data.comparison.delta_seconds < 0) line += "比上一同期轻一些。";
    return line;
  }

  function drawSpark(data) {
    const svg = document.getElementById("spark");
    const caption = document.getElementById("spark-caption");
    if (!svg) return;
    const series = data.trend && data.trend.length
      ? data.trend.map((point) => point.seconds)
      : data.categories.map((item) => item.seconds);
    const max = Math.max(...series, 1);
    const step = series.length > 1 ? 160 / (series.length - 1) : 0;
    const points = series.map((value, index) => {
      const x = 10 + index * step;
      const y = 46 - (value / max) * 36;
      return x.toFixed(1) + "," + y.toFixed(1);
    }).join(" ");
    svg.replaceChildren();
    const line = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
    line.setAttribute("points", points);
    svg.appendChild(line);
    if (caption) caption.textContent = data.demo_data ? "" : "顺着时间看，哪里鼓起来，哪里安静。";
  }

  function renderRanking(items, animate) {
    rankingEl.replaceChildren();
    if (!items.length) {
      const empty = document.createElement("li");
      empty.className = "empty";
      empty.textContent = "还没有记下时长。";
      rankingEl.appendChild(empty);
      return;
    }
    const max = Math.max(...items.map((item) => item.seconds), 1);
    const head = items.slice(0, RANK_LIMIT);
    const rest = items.slice(RANK_LIMIT);
    const visible = rankingRestOpen ? items : head;
    visible.forEach((item, index) => appendRank(item, index, max, animate));
    if (rest.length) {
      const fold = document.createElement("li");
      fold.className = "rank-fold";
      const button = document.createElement("button");
      button.type = "button";
      button.className = "rank-more";
      button.textContent = rankingRestOpen ? "收起" : "其余 " + rest.length + " 个";
      button.addEventListener("click", () => {
        rankingRestOpen = !rankingRestOpen;
        renderRanking(items, false);
      });
      fold.appendChild(button);
      rankingEl.appendChild(fold);
    }
  }

  function appendRank(item, index, max, animate) {
    const row = document.createElement("li");
    row.className = "rank";
    row.dataset.flip = "rank-" + item.display_name;
    row.dataset.cat = item.category;
    row.dataset.tip = tipLine(item.display_name, item.seconds, totalSeconds());
    row.tabIndex = 0;
    const sites = Array.isArray(item.sites) ? item.sites : [];
    if (!sites.length) {
      row.setAttribute("role", "button");
      row.setAttribute("aria-label", row.dataset.tip);
    }
    const name = document.createElement("span");
    name.className = "rank-name";
    const key = item.bundle_id || item.display_name;
    if (sites.length) {
      const toggle = document.createElement("button");
      toggle.type = "button";
      toggle.className = "rank-disclosure";
      const open = openRankApps.has(key);
      toggle.textContent = open ? "▾" : "▸";
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
      toggle.setAttribute("aria-label", (open ? "收起 " : "展开 ") + item.display_name);
      toggle.addEventListener("click", (event) => {
        event.stopPropagation();
        if (openRankApps.has(key)) openRankApps.delete(key);
        else openRankApps.add(key);
        renderRanking((latestReport && latestReport.ranking) || [], false);
      });
      name.append(toggle, document.createTextNode(item.display_name));
    } else {
      name.textContent = item.display_name;
    }
    const hit = document.createElement("div");
    hit.className = "bar-hit";
    const fill = document.createElement("div");
    fill.className = "bar-fill";
    paintBar(fill, item, (item.seconds / max) * 100, animate, index);
    hit.appendChild(fill);
    const time = document.createElement("span");
    time.className = "rank-time";
    time.textContent = formatDuration(item.seconds);
    const face = document.createElement("div");
    face.className = "chart-face";
    face.append(name, hit, time);
    row.appendChild(face);
    if (sites.length && openRankApps.has(key)) {
      const list = document.createElement("ul");
      list.className = "rank-sites";
      const siteMax = Math.max(...sites.map((site) => site.seconds), 1);
      sites.forEach((site) => {
        const siteRow = document.createElement("li");
        siteRow.className = "rank-site";
        siteRow.dataset.cat = site.category;
        const siteName = document.createElement("span");
        siteName.className = "rank-name";
        siteName.textContent = site.display_name;
        const siteHit = document.createElement("div");
        siteHit.className = "bar-hit";
        const siteFill = document.createElement("div");
        siteFill.className = "bar-fill";
        paintBar(siteFill, site, (site.seconds / siteMax) * 100, false, 0);
        siteHit.appendChild(siteFill);
        const siteTime = document.createElement("span");
        siteTime.className = "rank-time";
        siteTime.textContent = formatDuration(site.seconds);
        siteRow.append(siteName, siteHit, siteTime);
        list.appendChild(siteRow);
      });
      row.appendChild(list);
    }
    rankingEl.appendChild(row);
  }

  function paintBar(fill, item, percent, animate, index) {
    const matched = latestReport && latestReport.categories.find((entry) => entry.key === item.category);
    const swatch = (matched && matched.color) || item.color;
    if (/^#[0-9a-fA-F]{6}$/.test(swatch)) fill.style.background = tuneColor(swatch);
    const width = percent + "%";
    if (animate && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      fill.style.transitionDelay = Math.min(index, 6) * 40 + "ms";
      requestAnimationFrame(() => {
        requestAnimationFrame(() => {
          fill.style.width = width;
        });
      });
    } else {
      fill.style.width = width;
    }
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
      col.dataset.flip = "day-" + point.date;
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
        if (category && /^#[0-9a-fA-F]{6}$/.test(category.color)) fill.style.setProperty("--bar", tuneColor(category.color));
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

  function renderAI(data) {
    aiCard.hidden = data.view !== "today";
    const review = data.review || {};
    const teaser = document.querySelector(".ai-teaser");
    const blur = document.querySelector(".ai-blur");
    const result = document.getElementById("ai-result");
    const button = document.getElementById("pay-button");
    const sub = aiCard.querySelector(".sub");
    if (button) {
      button.disabled = !(review.checkout_ready && !review.ai_unlocked);
      button.textContent = review.ai_unlocked ? "今日解读已解锁" : "✨ 解锁今日 AI 深度分析（¥0.99）";
    }
    if (review.generated && review.text && result) {
      if (teaser) teaser.hidden = true;
      if (blur) blur.hidden = true;
      result.hidden = false;
      if (sub) sub.textContent = "根据今天已经记下的时长写成。";
      if (result.dataset.written !== review.text) {
        result.dataset.written = review.text;
        typewrite(result, review.text);
      }
      return;
    }
    if (teaser) teaser.hidden = false;
    if (blur) blur.hidden = false;
    if (result) {
      result.hidden = true;
      result.textContent = "";
      delete result.dataset.written;
    }
    if (sub) sub.textContent = "锁定的示例预览，不是根据今天的记录生成的报告。";
  }

  function syncCoachPanel() {
    const panel = document.getElementById("coach-panel");
    if (panel) panel.hidden = !(coachOpen && currentView === "today");
  }

  function renderGoals(data) {
    const card = document.getElementById("goals-card");
    const row = document.getElementById("goal-cards");
    if (!card || !row) return;
    const show = data.view === "today" && Array.isArray(data.goals);
    card.hidden = !show;
    row.replaceChildren();
    if (!show) return;
    data.goals.forEach((goal) => row.appendChild(goalCard(goal, data.date)));
  }

  function goalCard(goal, day) {
    const card = document.createElement("article");
    card.className = "goal-card" + (goal.over ? " is-over" : "");
    const label = document.createElement("p");
    label.className = "goal-label";
    label.textContent = goal.label;
    const state = document.createElement("p");
    state.className = "goal-state";
    const kind = goal.kind === "cap" ? "上限" : "目标";
    state.textContent = "已用 " + formatGoal(goal.actual_seconds) + " · " + kind + " " + formatGoal(goal.seconds);
    if (goal.over) state.textContent += " · 已超标";
    const stepper = document.createElement("div");
    stepper.className = "goal-stepper";
    const minus = goalStep("−", goal.label + "减少 15 分钟", () => changeGoal(day, goal, -900));
    const value = document.createElement("span");
    value.className = "goal-value";
    value.textContent = formatGoal(goal.seconds);
    const plus = goalStep("+", goal.label + "增加 15 分钟", () => changeGoal(day, goal, 900));
    minus.disabled = goal.seconds <= 0;
    plus.disabled = goal.seconds >= 12 * 3600;
    stepper.append(minus, value, plus);
    const meter = document.createElement("div");
    meter.className = "goal-meter";
    const fill = document.createElement("span");
    const ratio = goal.seconds > 0 ? Math.min(1, goal.actual_seconds / goal.seconds) : (goal.actual_seconds > 0 ? 1 : 0);
    fill.style.width = ratio * 100 + "%";
    fill.style.background = goal.over ? "#e15b55" : goalColor(goal.key);
    meter.appendChild(fill);
    card.append(label, state, stepper, meter);
    return card;
  }

  function goalStep(text, label, action) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = text;
    button.setAttribute("aria-label", label);
    button.addEventListener("click", action);
    return button;
  }

  function goalColor(key) {
    const match = latestReport && latestReport.categories.find((item) => item.key === key);
    return match ? tuneColor(match.color) : "#f5efe2";
  }

  function formatGoal(seconds) {
    const whole = Math.max(0, Math.round(seconds));
    const hours = Math.floor(whole / 3600);
    const minutes = Math.floor((whole % 3600) / 60);
    if (hours > 0 && minutes > 0) return hours + "小时" + minutes + "分";
    if (hours > 0) return hours + "小时";
    if (minutes > 0) return minutes + "分钟";
    return whole + "秒";
  }

  async function changeGoal(day, goal, delta) {
    const next = Math.max(0, Math.min(12 * 3600, goal.seconds + delta));
    await fetchJson("/api/goals", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ day: day, items: [{ key: goal.key, seconds: next }] }),
    });
    if (latestReport && day === latestReport.date) {
      delete viewCache.today;
      refreshView("today");
      return;
    }
    loadTomorrow();
  }

  async function loadTomorrow() {
    if (!latestReport || !latestReport.tomorrow) return;
    const payload = await fetchJson("/api/goals?day=" + encodeURIComponent(latestReport.tomorrow));
    const row = document.getElementById("tomorrow-cards");
    row.replaceChildren();
    payload.items.forEach((goal) => row.appendChild(goalCard(goal, payload.day)));
  }

  async function askCoach(event) {
    event.preventDefault();
    const reply = document.getElementById("coach-reply");
    const message = new FormData(event.currentTarget).get("message");
    try {
      const result = await fetchJson("/api/coach", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: message }),
      });
      const notice = result.notice || "教练还没有接上。这里不会根据今天的记录编一段回复。";
      reply.textContent = notice;
      document.getElementById("coach-status").textContent = notice;
    } catch (error) {
      reply.textContent = "没有送出。";
    }
  }

  // 超标提示只在「没超标 → 超标」时出现一次。关掉之后，同一上限当天不再弹。
  // 把上限调高到不再超标，会清掉这次记录；之后再次超标才会再出现。轮询本身不重复弹。
  function syncCapToast(data) {
    const toast = document.getElementById("cap-toast");
    if (!toast || !data || data.view !== "today" || !data.date) return;
    const goal = (data.goals || []).find((item) => item.key === "entertainment");
    const state = readCap(data.date);
    if (!goal || !goal.over) {
      state.wasOver = false;
      state.dismissedCap = null;
      writeCap(data.date, state);
      toast.hidden = true;
      return;
    }
    const crossed = !state.wasOver;
    state.wasOver = true;
    writeCap(data.date, state);
    if (crossed && state.dismissedCap !== goal.seconds) toast.hidden = false;
  }

  function dismissCapToast() {
    const toast = document.getElementById("cap-toast");
    const goal = latestReport && (latestReport.goals || []).find((item) => item.key === "entertainment");
    if (latestReport && latestReport.date && goal) {
      const state = readCap(latestReport.date);
      state.wasOver = true;
      state.dismissedCap = goal.seconds;
      writeCap(latestReport.date, state);
    }
    if (toast) toast.hidden = true;
  }

  function readCap(date) {
    try {
      return JSON.parse(localStorage.getItem("tk-cap:" + date) || "{}");
    } catch (error) {
      return {};
    }
  }

  function writeCap(date, state) {
    localStorage.setItem("tk-cap:" + date, JSON.stringify(state));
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
      const categories = await fetchJson("/api/categories");
      categoryCatalog = categories.categories || categoryCatalog;
      renderCategories();
      fillCategoryChoices();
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

  function assignableCategories() {
    return categoryCatalog.filter((item) => item.key !== "unknown");
  }

  function fillCategoryChoices(select, selected) {
    const target = select || document.querySelector("#override-form select[name='category']");
    if (!target) return;
    const current = selected || target.value;
    target.replaceChildren();
    assignableCategories().forEach((item) => {
      const option = document.createElement("option");
      option.value = item.key;
      option.textContent = item.label;
      option.selected = item.key === current;
      target.appendChild(option);
    });
  }

  function renderCategories() {
    const list = document.getElementById("category-list");
    if (!list) return;
    list.replaceChildren();
    categoryCatalog.forEach((item) => {
      const row = document.createElement("li");
      row.className = "category-row";
      const color = document.createElement("input");
      color.type = "color";
      color.value = /^#[0-9a-fA-F]{6}$/.test(item.color || "") ? item.color : "#7c7590";
      color.setAttribute("aria-label", item.label + "的颜色");
      const name = document.createElement("input");
      name.type = "text";
      name.value = item.label;
      name.maxLength = 20;
      name.setAttribute("aria-label", item.label + "的名称");
      const save = document.createElement("button");
      save.type = "button";
      save.className = "text-button";
      save.dataset.saveCategory = item.key;
      save.textContent = "保存";
      row.append(color, name, save);
      if (item.deletable) {
        const remove = document.createElement("button");
        remove.type = "button";
        remove.className = "text-button";
        remove.dataset.deleteCategory = item.key;
        remove.textContent = "删除";
        row.appendChild(remove);
      } else {
        const fixed = document.createElement("span");
        fixed.className = "category-fixed";
        fixed.textContent = "固定";
        row.appendChild(fixed);
      }
      list.appendChild(row);
    });
  }

  async function saveNewCategory(event) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    try {
      await fetchJson("/api/categories", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ label: data.get("label"), color: data.get("color") }),
      });
      event.currentTarget.reset();
      if (event.currentTarget.elements.color) event.currentTarget.elements.color.value = "#9eb6ff";
      dropBoardCache();
      loadSettings();
    } catch (error) {
      document.getElementById("settings-note").textContent = "分类没有加上。";
    }
  }

  async function onCategoryClick(event) {
    const row = event.target.closest(".category-row");
    if (!row) return;
    const save = event.target.closest("[data-save-category]");
    const remove = event.target.closest("[data-delete-category]");
    try {
      if (save) {
        await fetchJson("/api/categories", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            key: save.dataset.saveCategory,
            label: row.querySelector("input[type='text']").value,
            color: row.querySelector("input[type='color']").value,
          }),
        });
      } else if (remove) {
        await fetchJson("/api/categories", {
          method: "DELETE",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ key: remove.dataset.deleteCategory }),
        });
      } else {
        return;
      }
      dropBoardCache();
      loadSettings();
    } catch (error) {
      document.getElementById("settings-note").textContent = "分类没有保存。";
    }
  }

  function dropBoardCache() {
    Object.keys(viewCache).forEach((key) => delete viewCache[key]);
    Object.keys(viewLoads).forEach((key) => delete viewLoads[key]);
    boardReady = false;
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
      fillCategoryChoices(select, app.category);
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
      Object.keys(viewCache).forEach((key) => delete viewCache[key]);
      Object.keys(viewLoads).forEach((key) => delete viewLoads[key]);
      boardReady = false;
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
    Object.keys(viewCache).forEach((key) => delete viewCache[key]);
    Object.keys(viewLoads).forEach((key) => delete viewLoads[key]);
    boardReady = false;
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
    Object.keys(viewCache).forEach((key) => delete viewCache[key]);
    Object.keys(viewLoads).forEach((key) => delete viewLoads[key]);
    boardReady = false;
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
    Object.keys(viewCache).forEach((key) => delete viewCache[key]);
    Object.keys(viewLoads).forEach((key) => delete viewLoads[key]);
    boardReady = false;
    loadSettings();
  }

  async function loadBilling() {
    try {
      const billing = await fetchJson("/api/billing");
      const button = document.getElementById("pay-button");
      if (button && !latestReport) {
        button.disabled = !billing.checkout_ready || billing.ai_unlocked;
      }
      const status = document.getElementById("pay-status");
      if (status) status.textContent = billing.ai_unlocked ? "今日已解锁" : "锁定预览";
      const message = document.getElementById("pay-message");
      if (message && billing.message) message.textContent = billing.message;
    } catch (error) {
      const button = document.getElementById("pay-button");
      if (button) button.disabled = true;
    }
  }

  async function startCheckout() {
    const button = document.getElementById("pay-button");
    if (!button || button.disabled) return;
    try {
      const result = await fetchJson("/api/pay/checkout", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      });
      if (!result.form_html) return;
      sessionStorage.setItem("tk-pay-trade", result.out_trade_no);
      const page = window.open("", "_blank");
      if (page) page.document.write(result.form_html);
      pollPayment(result.out_trade_no);
    } catch (error) {
      button.disabled = true;
    }
  }

  function pollPayment(outTradeNo) {
    let tries = 0;
    const tick = async () => {
      tries += 1;
      try {
        const status = await fetchJson("/api/pay/status?out_trade_no=" + encodeURIComponent(outTradeNo));
        if (status.paid) {
          sessionStorage.removeItem("tk-pay-trade");
          delete viewCache.today;
          refreshView("today");
          return;
        }
      } catch (error) {
        return;
      }
      if (tries < 8) window.setTimeout(tick, 4000);
    };
    window.setTimeout(tick, 4000);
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
    // The CSS transform shifts the tip left by 50% and up by 100% + 10px,
    // so clamp the anchor point to keep the whole box inside the viewport.
    const margin = 8;
    const halfWidth = chartTip.offsetWidth / 2;
    const height = chartTip.offsetHeight;
    const minLeft = margin + halfWidth;
    const maxLeft = window.innerWidth - margin - halfWidth;
    const minTop = margin + height + 10;
    const maxTop = window.innerHeight - margin + 10;
    chartTip.style.left = Math.max(minLeft, Math.min(box.left + box.width / 2, maxLeft)) + "px";
    chartTip.style.top = Math.max(minTop, Math.min(box.top, maxTop)) + "px";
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
      if (reducedMotion) {
        el.style.transform = baseSliceTransform(el);
        return;
      }
      const hot = piece && piece.classList.contains("is-hot");
      springTo(el, { y: 0, rx: 0, ry: 0, s: hot ? 1.08 : 1 }, { write: writeDonut });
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
    card.classList.add("is-raised", "is-tracking");
    springTo(visual, { y: -6, s: 1.04, rx: rotX, ry: rotY }, {
      write: visual.classList.contains("donut-visual") ? writeDonut : writeTilt,
    });
  }

  function settleCard(card) {
    if (!card) return;
    card.classList.remove("is-raised", "is-tracking");
    const visual = visualOf(card);
    if (!visual) return;
    if (reducedMotion) {
      if (visual.classList.contains("donut-visual")) visual.style.transform = baseSliceTransform(visual);
      else visual.style.transform = "";
      return;
    }
    const hot = card.classList.contains("is-hot");
    springTo(visual, { y: 0, rx: 0, ry: 0, s: hot && visual.classList.contains("donut-visual") ? 1.08 : 1, x: 0, r: 0 }, {
      write: visual.classList.contains("donut-visual") ? writeDonut : writeTilt,
    });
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

  function poseFan(active) {
    document.querySelectorAll(".wallet-card").forEach((card) => {
      const rest = FAN[card.dataset.open] || { x: 0, y: 0, r: 0 };
      let pose = rest;
      if (active && !reducedMotion) {
        if (card === active) pose = { x: rest.x * 0.15, y: rest.y - 36, r: rest.r * 0.2 };
        else {
          const sign = rest.x < 0 ? -1 : 1;
          pose = { x: rest.x + sign * 36, y: rest.y + 14, r: rest.r * 1.65 };
        }
      }
      card.style.zIndex = card === active ? "6" : "";
      if (reducedMotion) return;
      springTo(card, pose);
    });
  }

  function bindWallet() {
    const wallet = document.getElementById("wallet");
    const quick = document.getElementById("quick");
    let timer = 0;
    let origin = null;
    let fanCard = null;
    if (!reducedMotion) {
      document.querySelectorAll(".wallet-card").forEach((card) => {
        const rest = FAN[card.dataset.open];
        if (rest) seedMotion(card, rest);
      });
    }
    wallet.addEventListener("pointerover", (event) => {
      const card = event.target.closest(".wallet-card");
      if (!card || card === fanCard) return;
      fanCard = card;
      poseFan(card);
    });
    wallet.addEventListener("pointerout", (event) => {
      if (event.relatedTarget && wallet.contains(event.relatedTarget)) return;
      fanCard = null;
      poseFan(null);
    });

    function cancelHold() {
      window.clearTimeout(timer);
      timer = 0;
      if (origin) origin.card.classList.remove("is-pressing");
      origin = null;
    }

    function endHold() {
      cancelHold();
      // A long press arms quickSuppress so the click from that same gesture is
      // swallowed. If the pointer is released outside the card that click never
      // arrives, so drop the flag after this turn instead of eating the next click.
      window.setTimeout(() => { quickSuppress = false; }, 0);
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
    wallet.addEventListener("pointerup", endHold);
    wallet.addEventListener("pointercancel", endHold);
    document.addEventListener("pointerup", (event) => {
      if (wallet.contains(event.target)) return;
      endHold();
    });
    document.addEventListener("pointercancel", endHold);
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
