"use strict";

const HERO_SCREENS = 1.1;
const SCENE_SCREENS = 1.5;
const SCENES = 5;
const COLORS = ["#ff5fb8", "#fbf8ff", "#f7ff94", "#6ff796", "#8fecff", "#ffc07a", "#282a36"];
const EFFORT_MAX = ["low", "medium", "high", "xhigh", "max"];
const EFFORT_NO_XHIGH = ["low", "medium", "high", "max"];
const EFFORT_ULTRA = [...EFFORT_MAX, "ultra"];
const EFFORT_XHIGH = ["low", "medium", "high", "xhigh"];
const EFFORT_HIGH = ["low", "medium", "high"];
const MODELS = {
  claude: {
    opus: EFFORT_MAX,
    sonnet: EFFORT_MAX,
    haiku: EFFORT_MAX,
    fable: EFFORT_MAX,
    "claude-fable-5-2": EFFORT_MAX,
    "claude-fable-5-1": EFFORT_MAX,
    "claude-fable-5": EFFORT_MAX,
    "claude-opus-5-6": EFFORT_MAX,
    "claude-opus-5-5": EFFORT_MAX,
    "claude-opus-5": EFFORT_MAX,
    "claude-opus-4-8": EFFORT_MAX,
    "claude-opus-4-7": EFFORT_MAX,
    "claude-opus-4-6": EFFORT_NO_XHIGH,
    "claude-sonnet-5-6": EFFORT_MAX,
    "claude-sonnet-5-5": EFFORT_MAX,
    "claude-sonnet-5": EFFORT_MAX,
    "claude-sonnet-4-6": EFFORT_NO_XHIGH,
    "claude-haiku-5-5": EFFORT_MAX,
  },
  codex: {
    "gpt-6.3-astra": [...EFFORT_ULTRA, "persistent"],
    "gpt-6.2-astra": EFFORT_ULTRA,
    "gpt-6.2-sol": EFFORT_ULTRA,
    "gpt-6.1-terra": EFFORT_ULTRA,
    "gpt-6.1-sol": EFFORT_ULTRA,
    "gpt-6-astra": EFFORT_ULTRA,
    "gpt-6-sol": EFFORT_ULTRA,
    "gpt-6-luna": EFFORT_MAX,
    "gpt-5.6-luna": EFFORT_MAX,
  },
  antigravity: {
    "gemini-4-neon": EFFORT_XHIGH,
    "gemini-helium": EFFORT_XHIGH,
    "gemini-4-hydrogen": EFFORT_XHIGH,
    "gemini-4-carbon": EFFORT_HIGH,
    "gemini-pro-orchestrator-neon": [],
    "gemini-pro-orchestrator": [],
    "claude-opus-5-5": EFFORT_HIGH,
    "claude-sonnet-5-5": EFFORT_HIGH,
  },
};
const RESERVED_NAMES = ["all", "全部", "使用者", "你"];
const DRAFTS = [
  { from: 1.15, to: 1.16, end: 1.44, text: "@" },
  { from: 1.44, to: 1.8, end: 1.88, text: "@all 三人團隊適合用 microservices 嗎?", typed: 5 },
  { from: 3.12, to: 3.3, end: 3.34, text: "@claude1 @codex1 把結論寫成三行 ADR" },
  { from: 4.1, to: 4.25, end: 4.28, text: "@claude1 檢查 codex1 的條件" },
  { from: 5.24, to: 5.44, end: 5.5, text: "@codex1 照這張圖寫 schema" },
];
const MENU = { from: 1.16, to: 1.44 };
const ATTACHED = { from: 5.12, to: 5.5 };
const HOPS = [4.49, 4.72];
const SPARKS = [
  { at: 1.88, target: ".send" },
  { at: 3.34, target: ".send" },
  { at: 4.28, target: ".send" },
  { at: HOPS[0], target: '[data-seat="codex1"]' },
  { at: HOPS[1], target: '[data-seat="antigravity1"]' },
  { at: 5.22, target: ".attached" },
  { at: 5.5, target: ".send" },
  { at: 5.8, target: ".made" },
];

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => [...root.querySelectorAll(selector)];
const clamp = (value, low = 0, high = 1) => Math.min(high, Math.max(low, value));
const ramp = (value, from, to) => clamp((value - from) / (to - from));
const easeInOut = (x) => x * x * (3 - 2 * x);
const easeOutBack = (x) => 1 + 2.4 * (x - 1) ** 3 + 1.4 * (x - 1) ** 2;
const still = matchMedia("(prefers-reduced-motion: reduce)");
const pointer = { x: -9999, y: -9999, inside: false };

function fitCanvas(canvas) {
  const ratio = Math.min(devicePixelRatio || 1, 2);
  const width = canvas.clientWidth;
  const height = canvas.clientHeight;
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);
  const context = canvas.getContext("2d");
  context.setTransform(ratio, 0, 0, ratio, 0, 0);
  context.lineCap = "round";
  return { context, width, height };
}

class SprinkleGlyph {
  constructor(canvas, glyph, weights) {
    this.canvas = canvas;
    this.glyph = glyph;
    this.weights = weights;
    this.particles = [];
    this.gather = still.matches ? 0 : 1;
    this.scatter = 0;
  }

  resize(box) {
    Object.assign(this, fitCanvas(this.canvas));
    this.centerX = box.x;
    this.centerY = box.y;
    this.sample(box.size, box.maxWidth);
  }

  sample(size, maxWidth) {
    const probe = document.createElement("canvas").getContext("2d", { willReadFrequently: true });
    const font = (px) => `900 ${px}px "Chiron GoRound TC", "Microsoft JhengHei UI", sans-serif`;
    probe.font = font(size);
    const fitted = size * Math.min(1, maxWidth / probe.measureText(this.glyph).width);
    probe.canvas.width = Math.ceil(fitted * this.glyph.length * 1.2);
    probe.canvas.height = Math.ceil(fitted * 1.4);
    const { width, height } = probe.canvas;
    probe.font = font(fitted);
    probe.textAlign = "center";
    probe.textBaseline = "alphabetic";
    const metrics = probe.measureText(this.glyph);
    const middle = (metrics.actualBoundingBoxAscent - metrics.actualBoundingBoxDescent) / 2;
    probe.fillText(this.glyph, width / 2, height / 2 + middle);
    const pixels = probe.getImageData(0, 0, width, height).data;
    const step = Math.max(5, fitted / 44);
    this.length = step * 0.95;
    this.thickness = step * 0.62;
    this.particles = [];
    for (let y = step / 2; y < height; y += step) {
      for (let x = step / 2; x < width; x += step) {
        if (pixels[(Math.floor(y) * width + Math.floor(x)) * 4 + 3] < 128) continue;
        const direction = Math.random() * Math.PI * 2;
        const reach = 0.5 + Math.random();
        this.particles.push({
          x: x - width / 2 + (Math.random() - 0.5) * step * 0.7,
          y: y - height / 2 + (Math.random() - 0.5) * step * 0.7,
          angle: Math.random() * Math.PI,
          spin: (Math.random() - 0.5) * 9,
          farX: Math.cos(direction) * reach,
          farY: Math.sin(direction) * reach,
          phase: Math.random() * Math.PI * 2,
          color: this.pickColor(),
          dx: 0,
          dy: 0,
          vx: 0,
          vy: 0,
        });
      }
    }
  }

  pickColor() {
    let roll = Math.random() * this.weights.reduce((sum, weight) => sum + weight, 0);
    return this.weights.findIndex((weight) => (roll -= weight) < 0);
  }

  push(particle, x, y, mouseX, mouseY) {
    const awayX = x - mouseX;
    const awayY = y - mouseY;
    const distance = Math.hypot(awayX, awayY) || 1;
    if (distance < 110) {
      const force = ((110 - distance) / 110) * 5;
      particle.vx += (awayX / distance) * force;
      particle.vy += (awayY / distance) * force;
    }
    particle.vx = (particle.vx - particle.dx * 0.045) * 0.86;
    particle.vy = (particle.vy - particle.dy * 0.045) * 0.86;
    particle.dx += particle.vx;
    particle.dy += particle.vy;
  }

  draw(time) {
    const { context, width, height } = this;
    if (!context || (this.blank && this.scatter >= 1)) return;
    context.clearRect(0, 0, width, height);
    this.blank = this.scatter >= 1;
    if (this.blank) return;
    if (!still.matches) this.gather *= 0.955;
    if (this.gather < 0.001) this.gather = 0;
    const spread = this.scatter ** 2 * 1.4 + this.gather;
    const distance = Math.max(width, height) * spread;
    const grow = 1 + this.scatter * 2.6;
    const rect = this.canvas.getBoundingClientRect();
    const mouseX = pointer.x - rect.left;
    const mouseY = pointer.y - rect.top;
    const half = (this.length / 2) * grow;
    const buckets = COLORS.map(() => new Path2D());
    for (const particle of this.particles) {
      const swirl = spread * 1.6;
      const farX = particle.farX * Math.cos(swirl) - particle.farY * Math.sin(swirl);
      const farY = particle.farX * Math.sin(swirl) + particle.farY * Math.cos(swirl);
      const wave = still.matches ? 0 : Math.sin(time / 700 + particle.phase) * 1.6;
      const x = this.centerX + particle.x * grow + particle.dx + farX * distance;
      const y = this.centerY + particle.y * grow + particle.dy + farY * distance + wave;
      if (!still.matches) this.push(particle, x, y, mouseX, mouseY);
      const angle = particle.angle + particle.spin * spread + particle.dx * 0.03;
      const cos = Math.cos(angle) * half;
      const sin = Math.sin(angle) * half;
      const path = buckets[particle.color];
      path.moveTo(x - cos, y - sin);
      path.lineTo(x + cos, y + sin);
    }
    context.lineWidth = this.thickness * grow;
    buckets.forEach((path, index) => {
      context.strokeStyle = COLORS[index];
      context.stroke(path);
    });
  }
}

class Confetti {
  constructor(canvas) {
    this.canvas = canvas;
    this.pieces = [];
  }

  resize() {
    Object.assign(this, fitCanvas(this.canvas));
  }

  burst(x, y, count = 40, power = 11) {
    if (still.matches) return;
    for (let i = 0; i < count; i++) {
      const direction = Math.random() * Math.PI * 2;
      const speed = power * (0.35 + Math.random() * 0.8);
      this.pieces.push({
        x,
        y,
        vx: Math.cos(direction) * speed,
        vy: Math.sin(direction) * speed - power * 0.5,
        angle: Math.random() * Math.PI,
        spin: (Math.random() - 0.5) * 0.4,
        color: COLORS[Math.floor(Math.random() * COLORS.length)],
        life: 1,
      });
    }
  }

  burstFrom(element, count, power) {
    const { left, top, width, height } = element.getBoundingClientRect();
    this.burst(left + width / 2, top + height / 2, count, power);
  }

  draw() {
    if (!this.pieces.length) return;
    const { context } = this;
    context.clearRect(0, 0, this.width, this.height);
    context.lineWidth = 7;
    this.pieces = this.pieces.filter((piece) => piece.life > 0 && piece.y < this.height + 20);
    for (const piece of this.pieces) {
      piece.vx *= 0.975;
      piece.vy = piece.vy * 0.975 + 0.38;
      piece.x += piece.vx;
      piece.y += piece.vy;
      piece.angle += piece.spin;
      piece.life -= 0.012;
      const cos = Math.cos(piece.angle) * 6;
      const sin = Math.sin(piece.angle) * 6;
      context.globalAlpha = clamp(piece.life * 3);
      context.strokeStyle = piece.color;
      context.beginPath();
      context.moveTo(piece.x - cos, piece.y - sin);
      context.lineTo(piece.x + cos, piece.y + sin);
      context.stroke();
    }
    context.globalAlpha = 1;
  }
}

function splitHeading(heading) {
  const text = heading.textContent.trim();
  heading.setAttribute("aria-label", text);
  heading.textContent = "";
  text.match(/[\w@.:-]+[,.]?|\s+|[^\s][,.]?/g).forEach((part, index) => {
    if (!part.trim()) return heading.append(" ");
    const span = document.createElement("span");
    span.className = "ch";
    span.ariaHidden = "true";
    span.style.setProperty("--n", index);
    span.textContent = part;
    heading.append(span);
  });
}

class Typewriter {
  constructor(element) {
    const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
    this.nodes = [];
    while (walker.nextNode()) {
      const node = walker.currentNode;
      this.nodes.push({ node, text: node.nodeValue.replace(/\s+/g, " ") });
    }
    this.nodes[0].text = this.nodes[0].text.trimStart();
    this.nodes.at(-1).text = this.nodes.at(-1).text.trimEnd();
    this.length = this.nodes.reduce((sum, { text }) => sum + text.length, 0);
  }

  show(fraction, instead = "") {
    let left = Math.ceil(this.length * fraction);
    this.nodes.forEach(({ node, text }, index) => {
      const part = left ? text.slice(0, left) : index === 0 ? instead : "";
      if (node.nodeValue !== part) node.nodeValue = part;
      left = Math.max(0, left - text.length);
    });
  }
}

class Story {
  constructor(root, confetti) {
    this.root = root;
    this.confetti = confetti;
    this.time = 0;
    this.stage = $(".stage", root);
    this.visual = $(".visual", root);
    this.window = $(".window", root);
    this.log = $(".log", root);
    this.list = $(".rows", root);
    this.grounds = $$(".grounds i", root);
    this.panels = $$(".panel", root);
    this.menu = $(".menu", root);
    this.menuItems = $$("span", this.menu);
    this.attached = $(".attached", root);
    this.draft = $(".draft", root);
    this.placeholder = this.draft.textContent;
    this.mode = $(".mode", root);
    this.chain = $(".chain", root);
    this.stop = $(".stop", root);
    this.send = $(".send", root);
    this.ball = $(".ball", root);
    this.hopTargets = $$(".hops span", root);
    this.seats = $$("[data-seat]", root).map((seat) => ({
      element: seat,
      name: seat.dataset.seat,
      label: $("small", seat),
    }));
    this.toggles = $$("[data-on]", root).map((element) => ({ element, at: +element.dataset.on }));
    this.fills = $$("[data-fill]", root).map((element) => ({
      element,
      range: element.dataset.fill.split(",").map(Number),
    }));
    this.key = $("[data-press]", root);
    this.rows = $$(".row", root).map((element) => {
      const { who, at, queue, think, from, to } = element.dataset;
      const start = +(at ?? think);
      return {
        element,
        who,
        start,
        queue: +(queue ?? start),
        from: +(from ?? start),
        to: +(to ?? start),
        writer: new Typewriter($("p", element)),
      };
    });
  }

  measure() {
    const top = this.root.getBoundingClientRect().top + scrollY;
    this.top = top;
    const { paddingTop, paddingBottom } = getComputedStyle(this.log);
    this.logPadding = parseFloat(paddingTop) + parseFloat(paddingBottom);
    this.screen = this.stage.clientHeight;
    const stage = this.stage.getBoundingClientRect();
    const visual = this.visual.getBoundingClientRect();
    return {
      x: visual.left - stage.left + visual.width / 2,
      y: visual.top - stage.top + visual.height / 2,
      size: Math.min(visual.width * 1.05, visual.height * 1.05, 680),
      maxWidth: visual.width,
    };
  }

  target() {
    const screens = (scrollY - this.top) / this.screen;
    const time =
      screens < HERO_SCREENS
        ? screens / HERO_SCREENS
        : 1 + (screens - HERO_SCREENS) / SCENE_SCREENS;
    const bounded = clamp(time, 0, SCENES + 1);
    if (!still.matches) return bounded;
    return bounded < 0.6 ? 0 : clamp(Math.floor(bounded + 0.04), 1, SCENES) + 0.9;
  }

  update() {
    const target = this.target();
    const before = this.time;
    const gap = target - before;
    this.time = still.matches || Math.abs(gap) < 0.0004 ? target : before + gap * 0.16;
    if (this.time === before && this.drawn) return;
    this.drawn = true;
    this.render(this.time);
    if (gap < 1) this.spark(before, this.time);
  }

  spark(before, now) {
    for (const { at, target } of SPARKS) {
      if (before < at && now >= at) this.confetti.burstFrom($(target, this.root), 26, 9);
    }
  }

  render(t) {
    this.window.style.setProperty("--zoom", easeOutBack(ramp(t, 0.42, 0.92)).toFixed(4));
    this.grounds.forEach((ground, index) => {
      const scene = index + 1;
      const from = scene === 1 ? 0.45 : scene - 0.06;
      ground.style.setProperty("--r", easeInOut(ramp(t, from, scene + 0.12)).toFixed(4));
    });
    const active = t < 0.4 ? 0 : t < 0.9 ? -1 : clamp(Math.floor(t + 0.05), 1, SCENES);
    this.panels.forEach((panel, index) => panel.classList.toggle("is-on", index === active));
    this.toggles.forEach(({ element, at }) => element.classList.toggle("is-in", t >= at));
    this.fills.forEach(({ element, range }) =>
      element.style.setProperty("--p", ramp(t, ...range).toFixed(4)),
    );
    this.key.classList.toggle("is-down", t >= 1.12 && t < 1.17);
    this.renderRows(t);
    this.renderComposer(t);
    this.renderBall(t);
  }

  renderRows(t) {
    const busy = new Map();
    for (const row of this.rows) {
      const { element, who, start, queue, from, to, writer } = row;
      element.hidden = t < start;
      if (who && t >= queue && t < to) busy.set(who, t < start ? "排隊中" : "思考中");
      if (element.hidden) continue;
      const thinking = t < from;
      element.classList.toggle("is-thinking", thinking);
      element.classList.toggle("is-live", !thinking && t < to);
      writer.show(thinking ? 0 : from === to ? 1 : ramp(t, from, to), "思考中…");
    }
    for (const { element, name, label } of this.seats) {
      const status = busy.get(name) ?? "";
      if (label.textContent !== status) label.textContent = status;
      element.classList.toggle("is-busy", status === "思考中");
    }
    this.stop.classList.toggle("is-off", !busy.size);
    this.send.classList.toggle("is-off", busy.size > 0);
    const overflow = this.list.offsetHeight - (this.log.clientHeight - this.logPadding);
    this.list.style.transform = `translateY(${-Math.max(0, overflow)}px)`;
  }

  renderComposer(t) {
    const draft = DRAFTS.find(({ from, end }) => t >= from && t < end);
    const typed = draft?.typed ?? 1;
    const text = draft
      ? draft.text.slice(0, typed + Math.ceil((draft.text.length - typed) * ramp(t, draft.from, draft.to)))
      : this.placeholder;
    if (this.draft.textContent !== text) this.draft.textContent = text;
    this.draft.classList.toggle("is-typed", Boolean(draft));
    this.menu.hidden = t < MENU.from || t >= MENU.to;
    const picked = Math.floor(ramp(t, MENU.from + 0.04, MENU.to - 0.04) * 3.99);
    this.menuItems.forEach((item, index) => item.classList.toggle("is-picked", index === picked));
    this.attached.hidden = t < ATTACHED.from || t >= ATTACHED.to;
    this.setChoice(this.mode, t < 3.04 ? "同時回應" : "依序回應", t >= 2 && t < 4);
    this.setChoice(this.chain, t < 4.04 ? "關閉" : "最多 4 次", t >= 4.04 && t < 5);
  }

  setChoice(element, text, highlighted) {
    if (element.textContent !== text) element.textContent = text;
    element.classList.toggle("is-changed", highlighted);
    element.parentElement.classList.toggle("is-shown", highlighted);
  }

  renderBall(t) {
    if (!this.hopTargets[0].offsetWidth) return;
    const centers = this.hopTargets.map((target) => target.offsetLeft + target.offsetWidth / 2);
    const first = ramp(t, HOPS[0] - 0.06, HOPS[0] + 0.03);
    const second = ramp(t, HOPS[1] - 0.06, HOPS[1] + 0.03);
    const x =
      centers[0] + (centers[1] - centers[0]) * first + (centers[2] - centers[1]) * second;
    const height = Math.sin(Math.PI * first) + Math.sin(Math.PI * second);
    const floor = this.hopTargets[0].offsetTop - 34;
    this.ball.style.transform = `translate(${x - 13}px, ${floor - height * floor}px)`;
  }
}

class Route {
  constructor(root) {
    this.root = root;
    this.steps = $$("li", root);
    this.nodes = $$("[data-node]", root);
    this.packets = $(".packets", root);
    this.wires = $$("[data-draw]", root).map((path, index) => ({
      path,
      range: path.dataset.draw.split(",").map(Number),
      color: path.style.getPropertyValue("--c"),
      reversed: index === 4,
      dots: [0, 0.5].map(() => {
        const dot = document.createElementNS("http://www.w3.org/2000/svg", "circle");
        dot.setAttribute("r", 11);
        dot.setAttribute("fill", "var(--paper)");
        dot.setAttribute("stroke", "var(--ink)");
        dot.setAttribute("stroke-width", 5);
        this.packets.append(dot);
        return dot;
      }),
    }));
  }

  update(time) {
    const { top, height } = this.root.getBoundingClientRect();
    if (top > innerHeight || top + height < 0) return;
    const progress = still.matches ? 1 : clamp(-top / (height - innerHeight));
    const step = progress < 0.3 ? 0 : progress < 0.64 ? 1 : 2;
    this.steps.forEach((item, index) =>
      item.classList.toggle("is-on", index === step || progress > 0.93),
    );
    this.nodes.forEach((node) => node.classList.toggle("is-in", progress >= +node.dataset.node));
    for (const { path, range, dots, reversed } of this.wires) {
      const drawn = ramp(progress, ...range);
      path.style.setProperty("--p", drawn);
      const length = path.getTotalLength();
      dots.forEach((dot, index) => {
        const visible = drawn >= 1 && !still.matches;
        dot.setAttribute("visibility", visible ? "visible" : "hidden");
        if (!visible) return;
        const loop = (time / 1700 + index * 0.5) % 2;
        const there = loop < 1 ? loop : 2 - loop;
        const point = path.getPointAtLength(length * (reversed ? loop % 1 : there));
        dot.setAttribute("cx", point.x);
        dot.setAttribute("cy", point.y);
      });
    }
  }
}

class Ribbon {
  constructor(root) {
    this.root = root;
    this.tapes = $$(".tape", root);
    this.lastScroll = scrollY;
    this.skew = 0;
    this.tapes.forEach((tape) => {
      const line = tape.firstElementChild;
      line.append(...[...line.children].map((child) => child.cloneNode(true)));
    });
  }

  update() {
    const speed = scrollY - this.lastScroll;
    this.lastScroll = scrollY;
    if (still.matches) return;
    const { top, height } = this.root.getBoundingClientRect();
    if (top > innerHeight || top + height < 0) return;
    this.skew += (clamp(speed * 0.35, -16, 16) - this.skew) * 0.14;
    const travel = (innerHeight - top) / (innerHeight + height);
    this.tapes.forEach((tape) => {
      const direction = +tape.dataset.dir;
      const range = innerWidth * 0.9;
      const start = direction < 0 ? 0 : -range;
      const x = start + direction * travel * range;
      tape.style.transform = `translateX(${x}px) skewX(${this.skew * direction}deg)`;
    });
  }
}

class Builder {
  constructor(root, confetti) {
    this.root = root;
    this.confetti = confetti;
    this.form = $("#builder", root);
    this.model = $("#model", root);
    this.effort = $("#effort", root);
    this.effortName = $("#effort-name", root);
    this.name = $("#name", root);
    this.note = $("#name-note", root);
    this.toml = $("#toml", root);
    this.copy = $("[data-copy]", root);
    this.result = $(".builder-result", root);
    this.mascot = $("#mascot", root);
    this.form.addEventListener("submit", (event) => event.preventDefault());
    this.form.addEventListener("input", ({ target }) => {
      if (target.name === "provider") this.changeProvider();
      else if (target === this.model) this.changeModel();
      else this.render();
    });
    this.mascot.addEventListener("animationend", ({ target }) => {
      if (target === this.mascot) this.mascot.classList.remove("is-hop");
    });
    this.fillModels();
    this.changeModel();
  }

  get provider() {
    return new FormData(this.form).get("provider");
  }

  get efforts() {
    return MODELS[this.provider][this.model.value];
  }

  fillModels() {
    this.model.replaceChildren(...Object.keys(MODELS[this.provider]).map((name) => new Option(name)));
  }

  changeProvider() {
    this.fillModels();
    this.changeModel();
    this.mascot.classList.add("is-hop");
    this.confetti.burstFrom(this.mascot, 50, 13);
  }

  changeModel() {
    const { efforts } = this;
    this.effort.max = Math.max(1, efforts.length - 1);
    this.effort.value = Math.max(0, efforts.indexOf("medium"));
    this.effort.disabled = !efforts.length;
    this.render();
  }

  nameProblem(name) {
    if (!name) return "";
    if (!/^[\p{L}\p{N}_-]+$/u.test(name)) return "名字只能使用文字, 數字, _ 和 -.";
    if (RESERVED_NAMES.includes(name.toLowerCase())) return `"${name}" 是保留的名字, 請換一個.`;
    return "";
  }

  render() {
    const { provider, efforts } = this;
    const effort = efforts[+this.effort.value];
    const name = this.name.value.trim();
    const problem = this.nameProblem(name);
    this.effortName.textContent = effort ?? "不能設定";
    this.effort.setAttribute("aria-valuetext", effort ?? "不能設定");
    this.note.textContent = problem || `留白時會用 provider 加上序號, 例如 ${provider}1.`;
    this.note.classList.toggle("is-error", Boolean(problem));
    this.name.setAttribute("aria-invalid", String(Boolean(problem)));
    this.copy.disabled = Boolean(problem);
    const energy = efforts.length ? +this.effort.value / (efforts.length - 1) : 0.4;
    const accent = { claude: "--orange", codex: "--green", antigravity: "--cyan" }[provider];
    this.result.style.setProperty("--c", `var(${accent})`);
    this.result.style.setProperty("--e", energy);
    this.renderToml({ provider, model: this.model.value, effort, name: problem ? "" : name });
  }

  renderToml(values) {
    const span = (className, text) =>
      Object.assign(document.createElement("span"), { className, textContent: text });
    const lines = Object.entries(values)
      .filter(([, value]) => value)
      .flatMap(([key, value]) => ["\n", span("k", key), " = ", span("s", JSON.stringify(value))]);
    this.toml.replaceChildren(span("t", "[[agents]]"), ...lines);
  }

  look() {
    if (!pointer.inside || still.matches) return;
    const { left, top, width, height } = this.mascot.getBoundingClientRect();
    if (top > innerHeight || top + height < 0) return;
    const x = pointer.x - left - width / 2;
    const y = pointer.y - top - height * 0.4;
    const distance = Math.hypot(x, y) || 1;
    const reach = Math.min(9, distance / 20);
    this.mascot.style.setProperty("--look-x", `${(x / distance) * reach}px`);
    this.mascot.style.setProperty("--look-y", `${(y / distance) * reach * 0.6}px`);
  }
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    const area = Object.assign(document.createElement("textarea"), { value: text });
    area.style.cssText = "position:fixed;opacity:0";
    document.body.append(area);
    area.select();
    const copied = document.execCommand("copy");
    area.remove();
    return copied;
  }
}

function setUpCopying(confetti) {
  const toast = $(".toast");
  let timer;
  document.addEventListener("click", async ({ target }) => {
    const button = target.closest("[data-copy]");
    if (!button) return;
    const copied = await copyText($(button.dataset.copy).textContent);
    button.focus({ preventScroll: true });
    if (copied) confetti.burstFrom(button, 70, 14);
    toast.textContent = copied ? "已複製" : "無法複製, 請手動選取文字";
    toast.classList.add("is-on");
    clearTimeout(timer);
    timer = setTimeout(() => toast.classList.remove("is-on"), 1800);
  });
}

function setUpCursor() {
  const tag = $(".cursor");
  const position = { x: 0, y: 0 };
  addEventListener("pointermove", ({ clientX, clientY, pointerType }) => {
    if (pointerType !== "mouse") return;
    if (!pointer.inside) Object.assign(position, { x: clientX, y: clientY });
    Object.assign(pointer, { x: clientX, y: clientY, inside: true });
    tag.style.opacity = 1;
  });
  document.documentElement.addEventListener("pointerleave", () => {
    Object.assign(pointer, { x: -9999, y: -9999, inside: false });
    tag.style.opacity = 0;
  });
  return () => {
    if (!pointer.inside) return;
    position.x += (pointer.x - position.x) * 0.22;
    position.y += (pointer.y - position.y) * 0.22;
    tag.style.transform = `translate(${position.x + 16}px, ${position.y + 20}px)`;
  };
}

function setUpDrips() {
  const drips = $$(".drip");
  return () => {
    if (still.matches) return;
    for (const drip of drips) {
      const top = drip.parentElement.getBoundingClientRect().top;
      if (top > innerHeight || top < -innerHeight) continue;
      drip.style.setProperty("--drip", (0.2 + 0.8 * ramp(top, innerHeight, innerHeight * 0.1)).toFixed(3));
    }
  };
}

async function main() {
  $$(".panel h1, .panel h2").forEach(splitHeading);
  await Promise.race([
    document.fonts.load('900 100px "Chiron GoRound TC"', "@你"),
    new Promise((resolve) => setTimeout(resolve, 1500)),
  ]).catch(() => {});

  const confetti = new Confetti($("#confetti"));
  const story = new Story($(".story"), confetti);
  const route = new Route($(".how"));
  const ribbon = new Ribbon($(".ribbon"));
  const builder = new Builder($(".builder"), confetti);
  const at = new SprinkleGlyph($("#at"), "@", [4, 6, 5, 3, 3, 3, 9]);
  const you = new SprinkleGlyph($("#you"), "@你", [4, 6, 5, 3, 3, 3, 9]);
  const progress = $(".progress");
  const close = $(".close");
  const moveCursor = setUpCursor();
  const stretchDrips = setUpDrips();
  you.gather = 0;
  setUpCopying(confetti);

  let size = "";
  const layOut = () => {
    const now = `${innerWidth}x${story.stage.clientHeight}`;
    if (now === size) return;
    size = now;
    confetti.resize();
    at.resize(story.measure());
    you.resize({
      x: close.clientWidth / 2,
      y: innerHeight * 0.39,
      size: Math.min(innerHeight * 0.44, 420),
      maxWidth: close.clientWidth * 0.86,
    });
    story.drawn = false;
  };
  layOut();
  addEventListener("resize", layOut);

  const frame = (time) => {
    story.update();
    at.scatter = ramp(story.time, 0.04, 0.8);
    at.draw(time);
    const closeTop = close.getBoundingClientRect().top / innerHeight;
    if (closeTop < 1) {
      you.scatter = still.matches ? 0 : easeInOut(ramp(closeTop, 0.08, 0.85));
      you.draw(time);
    }
    route.update(time);
    ribbon.update();
    builder.look();
    stretchDrips();
    moveCursor();
    confetti.draw();
    const total = document.documentElement.scrollHeight - innerHeight;
    progress.style.setProperty("--p", scrollY / total);
    requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
}

main();
