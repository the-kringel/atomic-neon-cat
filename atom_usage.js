// Atomic Neon Usage HUD; lazily injected by atom_launch.py and mounted via
// window.__atom.__mountUsage(factory). Anchors opposite Atom on the prompt bar.
(() => {
  const rootApi = window.__atom;
  if (!rootApi || typeof rootApi.__mountUsage !== "function") return;

  const DEFAULT_CAPS = { h5: 100, weekly: 500 };

  function fmtReset(tsSec, nowSec) {
    if (!tsSec || tsSec <= nowSec) return "rolling";
    const diff = Math.max(60, Math.round(tsSec - nowSec));
    const d = Math.floor(diff / 86400);
    const h = Math.floor((diff % 86400) / 3600);
    const m = Math.floor((diff % 3600) / 60);
    if (d > 0) return `resets ${d}d ${h}h`;
    if (h > 0) return `resets ${h}h ${m}m`;
    return `resets ${m}m`;
  }

  function modelBadge(raw) {
    const s = String(raw || "").trim();
    if (!s) return { label: "Gemini", variant: "default" };
    const low = s.toLowerCase();
    let variant = "default";
    if (low.includes("neon")) variant = "neon";
    else if (low.includes("hydrogen")) variant = "hydrogen";
    else if (low.includes("carbon")) variant = "carbon";
    else if (low.includes("orchestrator")) variant = "orchestrator";
    const short = s
      .replace(/^models\//i, "")
      .replace(/^gemini\s+/i, "G")
      .replace(/\s*\([^)]*\)/g, "")
      .trim();
    return { label: short.length > 18 ? `${short.slice(0, 17)}…` : short, variant };
  }

  function tierClass(pct, limited) {
    if (limited || pct >= 92) return "crit";
    if (pct >= 75) return "warn";
    return "";
  }

  rootApi.__mountUsage((bridge) => {
    const host = document.createElement("div");
    host.id = "atom-usage";
    host.style.cssText =
      "position:fixed;left:0;top:0;z-index:2147483050;pointer-events:none;display:none;contain:layout style;";
    const shadow = host.attachShadow({ mode: "closed" });
    shadow.innerHTML = `<style>
      :host { all: initial; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, sans-serif; color: #e2e8f0; }
      * { box-sizing: border-box; }
      .wrap { position: relative; display: inline-flex; flex-direction: column; align-items: flex-start; pointer-events: none; }
      .bar { pointer-events: auto; display: inline-flex; align-items: center; gap: 9px; height: 28px; padding: 0 11px 0 9px;
             border-radius: 999px; cursor: pointer; user-select: none; max-width: 100%;
             background: linear-gradient(180deg, rgba(20, 25, 38, 0.94), rgba(13, 17, 26, 0.96));
             border: 1px solid rgba(56, 189, 248, 0.28);
             box-shadow: 0 8px 24px rgba(0, 0, 0, 0.48), 0 0 14px rgba(56, 189, 248, 0.12), inset 0 1px 0 rgba(255, 255, 255, 0.06);
             transition: border-color 150ms ease, box-shadow 150ms ease, transform 150ms ease; }
      .bar:hover, .bar.open { border-color: rgba(103, 232, 249, 0.56);
                              box-shadow: 0 10px 28px rgba(0, 0, 0, 0.56), 0 0 18px rgba(56, 189, 248, 0.24), inset 0 1px 0 rgba(255, 255, 255, 0.09); }
      .bar.crit { border-color: rgba(251, 113, 133, 0.52);
                  box-shadow: 0 8px 24px rgba(0, 0, 0, 0.5), 0 0 16px rgba(251, 113, 133, 0.2); }
      .ico { width: 15px; height: 15px; flex: none; display: grid; place-items: center; color: #38bdf8;
             filter: drop-shadow(0 0 5px rgba(56, 189, 248, 0.65)); }
      .model { font-size: 10px; font-weight: 600; letter-spacing: 0.02em; padding: 2px 7px; border-radius: 999px;
               background: rgba(56, 189, 248, 0.16); color: #7dd3fc; white-space: nowrap; flex: none; }
      .model[data-v="neon"] { background: rgba(255, 58, 182, 0.20); color: #67e8f9; border: 1px solid rgba(255, 58, 182, 0.28); }
      .model[data-v="hydrogen"] { background: rgba(94, 226, 186, 0.18); color: #99f6e4; }
      .model[data-v="carbon"] { background: rgba(148, 163, 184, 0.22); color: #e2e8f0; }
      .model[data-v="orchestrator"] { background: rgba(248, 198, 58, 0.22); color: #fde68a; }
      .sep { width: 1px; height: 12px; background: rgba(148, 163, 184, 0.2); flex: none; }
      .m { display: inline-flex; align-items: center; gap: 6px; min-width: 0; }
      .ml { font-size: 10px; font-weight: 600; color: #94a3b8; letter-spacing: 0.03em; text-transform: uppercase; }
      .trk { display: block; width: 52px; height: 5px; border-radius: 999px; background: rgba(148, 163, 184, 0.16); overflow: hidden; flex: none; }
      .fil { display: block; height: 100%; border-radius: 999px; width: 0%; transition: width 260ms ease; }
      .fil.h5 { background: linear-gradient(90deg, #0ea5e9, #67e8f9); box-shadow: 0 0 8px rgba(56, 189, 248, 0.65); }
      .fil.wk { background: linear-gradient(90deg, #a855f7, #ff3ab6); box-shadow: 0 0 8px rgba(255, 58, 182, 0.6); }
      .fil.warn { background: linear-gradient(90deg, #f59e0b, #fde047); box-shadow: 0 0 8px rgba(251, 191, 36, 0.65); }
      .fil.crit { background: linear-gradient(90deg, #ef4444, #fb7185); box-shadow: 0 0 8px rgba(251, 113, 133, 0.75); }
      .pct { font-size: 11px; font-weight: 600; font-variant-numeric: tabular-nums; color: #f1f5f9; min-width: 28px; text-align: right; }
      .pct.warn { color: #fde047; }
      .pct.crit { color: #fda4af; }
      .pop { pointer-events: auto; position: absolute; bottom: 36px; left: 0; width: 292px; padding: 12px 14px;
             border-radius: 14px; display: none; flex-direction: column; gap: 10px;
             background: linear-gradient(180deg, rgba(20, 25, 38, 0.98), rgba(13, 17, 26, 0.99));
             border: 1px solid rgba(148, 163, 184, 0.22);
             box-shadow: 0 20px 56px rgba(0, 0, 0, 0.68), 0 0 0 1px rgba(56, 189, 248, 0.12); }
      .wrap.right .pop { left: auto; right: 0; }
      .pop.open { display: flex; }
      .ph { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
      .pt { font-size: 12px; font-weight: 600; color: #f8fafc; display: flex; align-items: center; gap: 6px; }
      .src { font-size: 9px; font-weight: 600; padding: 2px 6px; border-radius: 999px; text-transform: uppercase; letter-spacing: 0.04em;
             background: rgba(56, 189, 248, 0.16); color: #7dd3fc; }
      .src.limit { background: rgba(251, 113, 133, 0.2); color: #fda4af; }
      .src.synced { background: rgba(94, 226, 186, 0.2); color: #99f6e4; }
      .row { display: flex; flex-direction: column; gap: 4px; }
      .rh { display: flex; align-items: baseline; justify-content: space-between; font-size: 11px; }
      .rl { font-weight: 600; color: #cbd5e1; }
      .rm { font-size: 10px; color: #94a3b8; font-variant-numeric: tabular-nums; }
      .rtrk { width: 100%; height: 6px; border-radius: 999px; background: rgba(148, 163, 184, 0.14); overflow: hidden; }
      .mlist { display: flex; flex-direction: column; gap: 4px; padding-top: 6px; border-top: 1px solid rgba(148, 163, 184, 0.12); }
      .mitem { display: flex; align-items: center; justify-content: space-between; gap: 8px; font-size: 10px; color: #cbd5e1; }
      .mname { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
      .mcnt { color: #94a3b8; font-variant-numeric: tabular-nums; flex: none; }
      .mcnt.lim { color: #fda4af; font-weight: 600; }
      .caps { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding-top: 8px;
              border-top: 1px solid rgba(148, 163, 184, 0.12); font-size: 10px; color: #94a3b8; }
      .cgrp { display: inline-flex; align-items: center; gap: 4px; }
      .cin { width: 46px; padding: 2px 5px; border-radius: 6px; font-size: 10px; color: #f1f5f9;
             background: rgba(15, 23, 42, 0.9); border: 1px solid rgba(148, 163, 184, 0.24);
             font-variant-numeric: tabular-nums; outline: none; }
      .cin:focus { border-color: rgba(56, 189, 248, 0.65); }
      .hbtn { all: unset; cursor: pointer; padding: 3px 8px; border-radius: 6px; font-size: 10px; font-weight: 600;
              color: #94a3b8; border: 1px solid rgba(148, 163, 184, 0.2); }
      .hbtn:hover { background: rgba(148, 163, 184, 0.14); color: #f8fafc; }
    </style>
    <div class="wrap">
      <div class="pop" role="dialog" aria-label="Atomic Usage">
        <div class="ph">
          <div class="pt">Atomic Usage</div>
          <span class="src">Tracked</span>
        </div>
        <div class="row">
          <div class="rh"><span class="rl">5-Hour Rolling</span><span class="rm" data-r="h5">0 / 100 · rolling</span></div>
          <div class="rtrk"><div class="fil h5" data-pf="h5"></div></div>
        </div>
        <div class="row">
          <div class="rh"><span class="rl">Weekly (7-Day)</span><span class="rm" data-r="wk">0 / 500 · rolling</span></div>
          <div class="rtrk"><div class="fil wk" data-pf="wk"></div></div>
        </div>
        <div class="mlist" hidden></div>
        <div class="caps">
          <span class="cgrp">5h <input class="cin" type="number" min="1" max="9999" data-cap="h5"></span>
          <span class="cgrp">7d <input class="cin" type="number" min="1" max="99999" data-cap="weekly"></span>
          <button class="hbtn" type="button">Hide</button>
        </div>
      </div>
      <div class="bar" role="button" tabindex="0" aria-label="Gemini Model Usage">
        <span class="ico" aria-hidden="true">
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none">
            <defs>
              <linearGradient id="ag-gem" x1="2" y1="2" x2="22" y2="22" gradientUnits="userSpaceOnUse">
                <stop offset="0%" stop-color="#67e8f9"/>
                <stop offset="50%" stop-color="#38bdf8"/>
                <stop offset="100%" stop-color="#ff3ab6"/>
              </linearGradient>
            </defs>
            <path d="M12 1.5C12.7 7.6 16.4 11.3 22.5 12C16.4 12.7 12.7 16.4 12 22.5C11.3 16.4 7.6 12.7 1.5 12C7.6 11.3 11.3 7.6 12 1.5Z" fill="url(#ag-gem)"/>
          </svg>
        </span>
        <span class="model" data-v="default">Gemini</span>
        <span class="sep"></span>
        <span class="m">
          <span class="ml">5h</span>
          <span class="trk"><span class="fil h5" data-f="h5"></span></span>
          <span class="pct" data-p="h5">0%</span>
        </span>
        <span class="sep"></span>
        <span class="m">
          <span class="ml">7d</span>
          <span class="trk"><span class="fil wk" data-f="wk"></span></span>
          <span class="pct" data-p="wk">0%</span>
        </span>
      </div>
    </div>`;

    const wrap = shadow.querySelector(".wrap");
    const barEl = shadow.querySelector(".bar");
    const popEl = shadow.querySelector(".pop");
    const modelEl = shadow.querySelector(".model");
    const srcEl = shadow.querySelector(".src");
    const mlistEl = shadow.querySelector(".mlist");
    const hideBtn = shadow.querySelector(".hbtn");
    const f5 = shadow.querySelector('[data-f="h5"]');
    const fw = shadow.querySelector('[data-f="wk"]');
    const p5 = shadow.querySelector('[data-p="h5"]');
    const pw = shadow.querySelector('[data-p="wk"]');
    const pf5 = shadow.querySelector('[data-pf="h5"]');
    const pfw = shadow.querySelector('[data-pf="wk"]');
    const r5 = shadow.querySelector('[data-r="h5"]');
    const rw = shadow.querySelector('[data-r="wk"]');
    const in5 = shadow.querySelector('[data-cap="h5"]');
    const inw = shadow.querySelector('[data-cap="weekly"]');

    let enabled = bridge.readStorage("atom.usage.hidden") !== "1";
    let customCaps = null;
    try {
      const saved = JSON.parse(bridge.readStorage("atom.usage.caps") || "null");
      if (saved && typeof saved === "object") {
        customCaps = {
          h5: Math.max(1, Number(saved.h5) || DEFAULT_CAPS.h5),
          weekly: Math.max(1, Number(saved.weekly) || DEFAULT_CAPS.weekly),
        };
      }
    } catch {}

    let data = {
      h5: { count: 0, cap: DEFAULT_CAPS.h5, pct: 0, resetsAt: 0, limited: false },
      weekly: { count: 0, cap: DEFAULT_CAPS.weekly, pct: 0, resetsAt: 0, limited: false },
      activeModel: "",
      source: "tracked",
      models: [],
    };
    let popOpen = false;
    let destroyed = false;
    let lastPos = null;
    let shownAt = "";

    function mount() {
      if (!destroyed && !host.isConnected && document.documentElement) {
        document.documentElement.appendChild(host);
      }
    }

    function effectiveMetrics() {
      const h5 = data.h5 || {};
      const wk = data.weekly || {};
      const cap5 = customCaps ? customCaps.h5 : (Number(h5.cap) || DEFAULT_CAPS.h5);
      const capW = customCaps ? customCaps.weekly : (Number(wk.cap) || DEFAULT_CAPS.weekly);
      const c5 = Number(h5.count) || 0;
      const cw = Number(wk.count) || 0;
      const lim5 = Boolean(h5.limited);
      const limW = Boolean(wk.limited);
      const synced = data.source === "synced";
      const pct5 = synced ? Math.round(Number(h5.pct) || 0) : (lim5 ? 100 : Math.min(99, Math.round((c5 * 100) / cap5)));
      const pctW = synced ? Math.round(Number(wk.pct) || 0) : (limW ? 100 : Math.min(99, Math.round((cw * 100) / capW)));
      return { cap5, capW, c5, cw, lim5, limW, pct5, pctW, synced, r5: Number(h5.resetsAt) || 0, rw: Number(wk.resetsAt) || 0 };
    }

    function render() {
      if (destroyed) return;
      const m = effectiveMetrics();
      const nowSec = Date.now() / 1000;
      const mb = modelBadge(bridge.getModel() || data.activeModel);
      modelEl.textContent = mb.label;
      modelEl.dataset.v = mb.variant;

      const t5 = tierClass(m.pct5, m.lim5);
      const tw = tierClass(m.pctW, m.limW);

      f5.style.width = `${Math.max(0, Math.min(100, m.pct5))}%`;
      fw.style.width = `${Math.max(0, Math.min(100, m.pctW))}%`;
      pf5.style.width = f5.style.width;
      pfw.style.width = fw.style.width;

      f5.className = `fil h5${t5 ? " " + t5 : ""}`;
      fw.className = `fil wk${tw ? " " + tw : ""}`;
      pf5.className = f5.className;
      pfw.className = fw.className;

      p5.textContent = `${m.pct5}%`;
      pw.textContent = `${m.pctW}%`;
      p5.className = `pct${t5 ? " " + t5 : ""}`;
      pw.className = `pct${tw ? " " + tw : ""}`;
      barEl.className = `bar${popOpen ? " open" : ""}${(t5 === "crit" || tw === "crit") ? " crit" : ""}`;

      r5.textContent = `${m.c5} / ${m.cap5} · ${fmtReset(m.r5, nowSec)}`;
      rw.textContent = `${m.cw} / ${m.capW} · ${fmtReset(m.rw, nowSec)}`;

      if (m.lim5 || m.limW) {
        srcEl.textContent = "Limit Hit";
        srcEl.className = "src limit";
      } else if (m.synced) {
        srcEl.textContent = "Synced";
        srcEl.className = "src synced";
      } else {
        srcEl.textContent = "Tracked";
        srcEl.className = "src";
      }

      if (in5 && document.activeElement !== in5) in5.value = String(m.cap5);
      if (inw && document.activeElement !== inw) inw.value = String(m.capW);

      const models = Array.isArray(data.models) ? data.models : [];
      if (mlistEl) {
        mlistEl.textContent = "";
        if (models.length) {
          mlistEl.hidden = false;
          for (const item of models.slice(0, 6)) {
            const row = document.createElement("div");
            row.className = "mitem";
            const nm = document.createElement("span");
            nm.className = "mname";
            nm.textContent = String(item.name || item.key || "Gemini");
            const ct = document.createElement("span");
            ct.className = `mcnt${item.limited ? " lim" : ""}`;
            ct.textContent = item.limited ? "LIMIT" : `${item.h5 || 0} (5h) · ${item.weekly || 0} (7d)`;
            row.appendChild(nm);
            row.appendChild(ct);
            mlistEl.appendChild(row);
          }
        } else {
          mlistEl.hidden = true;
        }
      }
    }

    function place(rect, topAnchor, atomWidth, align) {
      if (destroyed) return;
      lastPos = { rect, topAnchor, atomWidth, align };
      if (!enabled || !rect || rect.width <= 120) {
        hide();
        return;
      }
      mount();
      const onRight = align === "left";
      wrap.className = `wrap${onRight ? " right" : ""}`;
      const maxW = Math.max(160, Math.round(rect.width - (atomWidth || 90) - 44));
      barEl.style.maxWidth = `${maxW}px`;
      host.style.display = "block";
      const br = barEl.getBoundingClientRect?.();
      const hudW = (br && br.width) || 260;
      const hudH = (br && br.height) || 28;
      const x = onRight
        ? Math.round(rect.right - 14 - Math.min(hudW, maxW))
        : Math.round(rect.left + 14);
      const y = Math.max(0, Math.round((topAnchor ?? rect.top) - hudH - 6));
      const key = `${x},${y},${onRight ? 1 : 0}`;
      if (key !== shownAt) {
        host.style.transform = `translate(${x}px, ${y}px)`;
        shownAt = key;
      }
      render();
    }

    function hide() {
      popOpen = false;
      popEl.className = "pop";
      barEl.classList.remove("open");
      host.style.display = "none";
    }

    function togglePop(force) {
      popOpen = typeof force === "boolean" ? force : !popOpen;
      popEl.className = `pop${popOpen ? " open" : ""}`;
      render();
    }

    function setEnabled(next) {
      enabled = Boolean(next);
      bridge.writeStorage("atom.usage.hidden", enabled ? "0" : "1");
      if (!enabled) hide();
      else if (lastPos) place(lastPos.rect, lastPos.topAnchor, lastPos.atomWidth, lastPos.align);
    }

    function saveCaps() {
      const v5 = Math.max(1, parseInt(in5.value, 10) || DEFAULT_CAPS.h5);
      const vw = Math.max(1, parseInt(inw.value, 10) || DEFAULT_CAPS.weekly);
      customCaps = { h5: v5, weekly: vw };
      bridge.writeStorage("atom.usage.caps", JSON.stringify(customCaps));
      render();
    }

    barEl.addEventListener("click", (e) => {
      e.stopPropagation();
      togglePop();
    });
    barEl.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        togglePop();
      }
    });
    if (hideBtn) {
      hideBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        setEnabled(false);
      });
    }
    if (in5) in5.addEventListener("change", saveCaps);
    if (inw) inw.addEventListener("change", saveCaps);

    function onDocPointerDown(e) {
      if (popOpen && e && e.target !== host) togglePop(false);
    }
    function onDocKeyDown(e) {
      if (popOpen && e && e.key === "Escape") togglePop(false);
    }
    document.addEventListener("pointerdown", onDocPointerDown, { capture: true });
    document.addEventListener("keydown", onDocKeyDown, { capture: true });

    mount();
    render();

    return {
      setUsage(next) {
        if (next && typeof next === "object") data = next;
        render();
        if (enabled && lastPos && host.style.display === "none") {
          place(lastPos.rect, lastPos.topAnchor, lastPos.atomWidth, lastPos.align);
        }
      },
      place,
      hide,
      toggle: () => setEnabled(!enabled),
      isVisible: () => enabled,
      isPopOpen: () => popOpen,
      destroy() {
        destroyed = true;
        popOpen = false;
        document.removeEventListener("pointerdown", onDocPointerDown, { capture: true });
        document.removeEventListener("keydown", onDocKeyDown, { capture: true });
        host.remove();
      },
    };
  });
})();
