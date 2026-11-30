// Atomic Neon Usage HUD; lazily injected by atom_launch.py and mounted via
// window.__atom.__mountUsage(factory). Anchors opposite Atom on the prompt bar.
(() => {
  const rootApi = window.__atom;
  if (!rootApi || typeof rootApi.__mountUsage !== "function") return;

  const DEFAULT_CAPS = { h5: 100, weekly: 500 };
  const POPUP_SEL = '[role="menu"],[role="listbox"],[data-radix-popper-content-wrapper],[data-radix-menu-content]';
  const CHAT_RE = /message|conversation|chat|transcript|history|turn|\blog\b/i;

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

  function parseResetDuration(str) {
    if (!str) return 0;
    const d = /(\d+)\s*d/i.exec(str);
    const h = /(\d+)\s*h/i.exec(str);
    const m = /(\d+)\s*m/i.exec(str);
    return (d ? Number(d[1]) * 86400 : 0) + (h ? Number(h[1]) * 3600 : 0) + (m ? Number(m[1]) * 60 : 0);
  }

  function parseSection(text, nowSec) {
    const out = {};
    const wk = /weekly\s+limit[\s\S]{0,80}?(\d{1,3})\s*%\s*left(?:\s*resets\s+in\s+([0-9dhm\s]{1,24}))?/i.exec(text);
    const h5 = /5\s*h(?:our)?\s+limit[\s\S]{0,80}?(\d{1,3})\s*%\s*left(?:\s*resets\s+in\s+([0-9dhm\s]{1,24}))?/i.exec(text);
    if (wk) {
      const left = Math.max(0, Math.min(100, Number(wk[1])));
      const dur = parseResetDuration(wk[2]);
      out.weekly = { left, resetsAt: dur ? Math.round(nowSec + dur) : 0 };
    }
    if (h5) {
      const left = Math.max(0, Math.min(100, Number(h5[1])));
      const dur = parseResetDuration(h5[2]);
      out.h5 = { left, resetsAt: dur ? Math.round(nowSec + dur) : 0 };
    }
    return (out.h5 || out.weekly) ? out : null;
  }

  function parseUsagePanelText(raw, nowSec) {
    const text = String(raw || "").replace(/\s+/g, " ").trim();
    if (!text || text.length > 2000 || !/5\s*h(?:our)?\s+limit/i.test(text) || !/weekly\s+limit/i.test(text)) {
      return null;
    }
    const splitIdx = text.search(/claude\s+and\s+gpt/i);
    const gemText = splitIdx >= 0 ? text.slice(0, splitIdx) : text;
    const otherText = splitIdx >= 0 ? text.slice(splitIdx) : "";
    const gemini = parseSection(gemText, nowSec);
    const other = otherText ? parseSection(otherText, nowSec) : null;
    if (!gemini && !other) return null;
    return { gemini, other, ts: nowSec };
  }

  function poolForModel(raw) {
    const low = String(raw || "").toLowerCase();
    if (/\b(claude|opus|sonnet|haiku|gpt)\b/.test(low)) return "other";
    return "gemini";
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

  function tierClass(leftPct, limited) {
    if (limited || leftPct <= 10) return "crit";
    if (leftPct <= 25) return "warn";
    return "";
  }

  function isChatNode(el) {
    for (let p = el; p && p !== document.body && p !== document.documentElement; p = p.parentElement) {
      const s = `${p.getAttribute?.("data-testid") || ""} ${p.getAttribute?.("aria-label") || ""} ${p.getAttribute?.("role") || ""}`;
      if (CHAT_RE.test(s)) return true;
    }
    return false;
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
      .fil { display: block; height: 100%; border-radius: 999px; width: 100%; transition: width 260ms ease; }
      .fil.h5 { background: linear-gradient(90deg, #0ea5e9, #67e8f9); box-shadow: 0 0 8px rgba(56, 189, 248, 0.65); }
      .fil.wk { background: linear-gradient(90deg, #a855f7, #ff3ab6); box-shadow: 0 0 8px rgba(255, 58, 182, 0.6); }
      .fil.warn { background: linear-gradient(90deg, #f59e0b, #fde047); box-shadow: 0 0 8px rgba(251, 191, 36, 0.65); }
      .fil.crit { background: linear-gradient(90deg, #ef4444, #fb7185); box-shadow: 0 0 8px rgba(251, 113, 133, 0.75); }
      .pct { font-size: 11px; font-weight: 600; font-variant-numeric: tabular-nums; color: #f1f5f9; min-width: 28px; text-align: right; }
      .pct.warn { color: #fde047; }
      .pct.crit { color: #fda4af; }
      .pop { pointer-events: auto; position: absolute; bottom: 36px; left: 0; width: 296px; padding: 12px 14px;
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
      .hint { font-size: 10px; color: #64748b; line-height: 1.35; }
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
          <div class="rh"><span class="rl">5-Hour Limit</span><span class="rm" data-r="h5">100% left · rolling</span></div>
          <div class="rtrk"><div class="fil h5" data-pf="h5"></div></div>
        </div>
        <div class="row">
          <div class="rh"><span class="rl">Weekly Limit</span><span class="rm" data-r="wk">100% left · rolling</span></div>
          <div class="rtrk"><div class="fil wk" data-pf="wk"></div></div>
        </div>
        <div class="mlist" hidden></div>
        <div class="hint">Hover Model → View Usage to sync exact quota limits.</div>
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
          <span class="pct" data-p="h5">100%</span>
        </span>
        <span class="sep"></span>
        <span class="m">
          <span class="ml">7d</span>
          <span class="trk"><span class="fil wk" data-f="wk"></span></span>
          <span class="pct" data-p="wk">100%</span>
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

    let domSync = null;
    try {
      const savedSync = JSON.parse(bridge.readStorage("atom.usage.synced") || "null");
      if (savedSync && typeof savedSync === "object") domSync = savedSync;
    } catch {}

    let data = {
      h5: { count: 0, cap: DEFAULT_CAPS.h5, pct: 0, resetsAt: 0, limited: false },
      weekly: { count: 0, cap: DEFAULT_CAPS.weekly, pct: 0, resetsAt: 0, limited: false },
      activeModel: "",
      source: "tracked",
      models: [],
    };
    let popOpen = false;
    let occluded = false;
    let destroyed = false;
    let lastPos = null;
    let lastBox = null;
    let shownAt = "";
    let popupTimer = 0;

    function mount() {
      if (!destroyed && !host.isConnected && document.documentElement) {
        document.documentElement.appendChild(host);
      }
    }

    function effectiveMetrics() {
      const nowSec = Date.now() / 1000;
      const h5 = data.h5 || {};
      const wk = data.weekly || {};
      const cap5 = customCaps ? customCaps.h5 : (Number(h5.cap) || DEFAULT_CAPS.h5);
      const capW = customCaps ? customCaps.weekly : (Number(wk.cap) || DEFAULT_CAPS.weekly);
      const c5 = Number(h5.count) || 0;
      const cw = Number(wk.count) || 0;
      const lim5 = Boolean(h5.limited);
      const limW = Boolean(wk.limited);

      const pool = poolForModel(bridge.getModel() || data.activeModel);
      const syncedPool = domSync && (domSync[pool] || domSync.gemini);
      const hasDomSync = Boolean(syncedPool && (syncedPool.h5 || syncedPool.weekly));

      let left5 = lim5 ? 0 : Math.max(1, 100 - Math.min(99, Math.round((c5 * 100) / cap5)));
      let leftW = limW ? 0 : Math.max(1, 100 - Math.min(99, Math.round((cw * 100) / capW)));
      let r5At = Number(h5.resetsAt) || 0;
      let rwAt = Number(wk.resetsAt) || 0;
      let mode = (lim5 || limW) ? "limit" : "tracked";

      if (data.source === "synced") {
        left5 = Math.max(0, Math.min(100, 100 - Math.round(Number(h5.pct) || 0)));
        leftW = Math.max(0, Math.min(100, 100 - Math.round(Number(wk.pct) || 0)));
        mode = "synced";
      } else if (hasDomSync && !lim5 && !limW) {
        const d5 = Math.max(0, c5 - (Number(domSync.baseH5) || 0));
        const dw = Math.max(0, cw - (Number(domSync.baseW) || 0));
        if (syncedPool.h5) {
          if (syncedPool.h5.resetsAt && syncedPool.h5.resetsAt <= nowSec) {
            left5 = 100;
            r5At = 0;
          } else {
            left5 = Math.max(0, Math.min(100, Math.round(syncedPool.h5.left - (d5 * 100) / cap5)));
            r5At = syncedPool.h5.resetsAt || r5At;
          }
        }
        if (syncedPool.weekly) {
          if (syncedPool.weekly.resetsAt && syncedPool.weekly.resetsAt <= nowSec) {
            leftW = 100;
            rwAt = 0;
          } else {
            leftW = Math.max(0, Math.min(100, Math.round(syncedPool.weekly.left - (dw * 100) / capW)));
            rwAt = syncedPool.weekly.resetsAt || rwAt;
          }
        }
        mode = "synced";
      }

      return { cap5, capW, c5, cw, lim5, limW, left5, leftW, mode, r5: r5At, rw: rwAt };
    }

    function render() {
      if (destroyed) return;
      const m = effectiveMetrics();
      const nowSec = Date.now() / 1000;
      const mb = modelBadge(bridge.getModel() || data.activeModel);
      modelEl.textContent = mb.label;
      modelEl.dataset.v = mb.variant;

      const t5 = tierClass(m.left5, m.lim5);
      const tw = tierClass(m.leftW, m.limW);

      f5.style.width = `${Math.max(0, Math.min(100, m.left5))}%`;
      fw.style.width = `${Math.max(0, Math.min(100, m.leftW))}%`;
      pf5.style.width = f5.style.width;
      pfw.style.width = fw.style.width;

      f5.className = `fil h5${t5 ? " " + t5 : ""}`;
      fw.className = `fil wk${tw ? " " + tw : ""}`;
      pf5.className = f5.className;
      pfw.className = fw.className;

      p5.textContent = `${m.left5}%`;
      pw.textContent = `${m.leftW}%`;
      p5.className = `pct${t5 ? " " + t5 : ""}`;
      pw.className = `pct${tw ? " " + tw : ""}`;
      barEl.className = `bar${popOpen ? " open" : ""}${(t5 === "crit" || tw === "crit") ? " crit" : ""}`;

      r5.textContent = `${m.left5}% left · ${fmtReset(m.r5, nowSec)}`;
      rw.textContent = `${m.leftW}% left · ${fmtReset(m.rw, nowSec)}`;

      if (m.mode === "limit") {
        srcEl.textContent = "Limit Hit";
        srcEl.className = "src limit";
      } else if (m.mode === "synced") {
        srcEl.textContent = "Synced";
        srcEl.className = "src synced";
      } else {
        srcEl.textContent = "Estimated";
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

    function scanPopups() {
      if (destroyed || !document.querySelectorAll) return false;
      let blocked = false;
      const nowSec = Date.now() / 1000;
      const nodes = document.querySelectorAll(POPUP_SEL);
      for (let i = 0; i < nodes.length; i++) {
        const el = nodes[i];
        if (!el || el === host || isChatNode(el)) continue;
        const r = el.getBoundingClientRect?.();
        if (!r || r.width < 40 || r.height < 40) continue;

        // 1. Capture exact View Usage limits whenever the Usage submenu is rendered
        const txt = el.innerText || el.textContent || "";
        const parsed = parseUsagePanelText(txt, nowSec);
        if (parsed) {
          parsed.baseH5 = Number(data.h5?.count) || 0;
          parsed.baseW = Number(data.weekly?.count) || 0;
          domSync = parsed;
          bridge.writeStorage("atom.usage.synced", JSON.stringify(parsed));
          render();
        }

        // 2. Hide HUD while an open dropdown/menu overlaps the HUD region
        if (lastBox) {
          const pad = 10;
          if (
            r.left < lastBox.right + pad &&
            r.right > lastBox.left - pad &&
            r.top < lastBox.bottom + pad &&
            r.bottom > lastBox.top - pad
          ) {
            blocked = true;
          }
        }
      }
      if (blocked !== occluded) {
        occluded = blocked;
        if (occluded) hide();
        else if (enabled && lastPos) place(lastPos.rect, lastPos.topAnchor, lastPos.atomWidth, lastPos.align);
      }
      return blocked;
    }

    function schedulePopupScan() {
      if (destroyed || popupTimer) return;
      popupTimer = setTimeout(() => {
        popupTimer = 0;
        scanPopups();
      }, 60);
    }

    function place(rect, topAnchor, atomWidth, align) {
      if (destroyed) return;
      lastPos = { rect, topAnchor, atomWidth, align };
      if (!enabled || !rect || rect.width <= 120) {
        hide();
        return;
      }
      const onRight = align === "left";
      const maxW = Math.max(160, Math.round(rect.width - (atomWidth || 90) - 44));
      const estW = Math.min(280, maxW);
      const estH = 28;
      const y = Math.max(0, Math.round((topAnchor ?? rect.top) - estH - 6));
      const x = onRight ? Math.round(rect.right - 14 - estW) : Math.round(rect.left + 14);
      lastBox = { left: x, top: y, right: x + estW, bottom: y + estH };

      if (scanPopups()) return;

      mount();
      wrap.className = `wrap${onRight ? " right" : ""}`;
      barEl.style.maxWidth = `${maxW}px`;
      host.style.display = "block";
      const br = barEl.getBoundingClientRect?.();
      const hudW = (br && br.width) || estW;
      const hudH = (br && br.height) || estH;
      const fx = onRight
        ? Math.round(rect.right - 14 - Math.min(hudW, maxW))
        : Math.round(rect.left + 14);
      const fy = Math.max(0, Math.round((topAnchor ?? rect.top) - hudH - 6));
      lastBox = { left: fx, top: fy, right: fx + hudW, bottom: fy + hudH };
      const key = `${fx},${fy},${onRight ? 1 : 0}`;
      if (key !== shownAt) {
        host.style.transform = `translate(${fx}px, ${fy}px)`;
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
      schedulePopupScan();
    }
    function onDocKeyDown(e) {
      if (popOpen && e && e.key === "Escape") togglePop(false);
      schedulePopupScan();
    }
    document.addEventListener("pointerdown", onDocPointerDown, { capture: true });
    document.addEventListener("keydown", onDocKeyDown, { capture: true });

    let popupObs = null;
    if (typeof MutationObserver === "function" && (document.body || document.documentElement)) {
      popupObs = new MutationObserver(schedulePopupScan);
      popupObs.observe(document.body || document.documentElement, { childList: true, subtree: true });
    }

    mount();
    render();

    return {
      setUsage(next) {
        if (next && typeof next === "object") data = next;
        render();
        if (enabled && !occluded && lastPos && host.style.display === "none") {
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
        if (popupTimer) { clearTimeout(popupTimer); popupTimer = 0; }
        popupObs?.disconnect();
        popupObs = null;
        document.removeEventListener("pointerdown", onDocPointerDown, { capture: true });
        document.removeEventListener("keydown", onDocKeyDown, { capture: true });
        host.remove();
      },
    };
  });
})();
