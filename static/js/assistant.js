// tiroir et onglet lateral assistant ia gemini 100% anti-xss (zero innerhtml, construction dom pure)
window.AppAssistant = (() => {
  const SUGGESTIONS = {
    FR: {
      regimes: [
        "Le marché a l'air plutôt neutre : qu'est-ce que cela veut dire ?",
        "Que veut dire le facteur n°1 (MDA OOS) ?",
        "Le modèle est-il fiable (Brier & entropie) ?",
      ],
      portfolio: [
        "Comment fonctionne le méta-moteur Adaptatif ici ?",
        "Que signifie la corrélation SPY/TLT actuelle ?",
        "Pourquoi cet actif est-il n°1 du portefeuille ?",
      ],
      backtest: [
        "Bat-on vraiment le 60/40 et SPY ?",
        "Talent ou chance statistique (DSR) ?",
        "Les frais et le turnover pèsent-ils trop ?",
      ],
      hedging: [
        "La couverture Put est-elle utile ici ?",
        "Explique les Grecques simplement",
        "Que donne le pire scénario de krach ?",
      ],
      methodology: [
        "Pourquoi une purge de 25 séances ?",
        "Comment fonctionne le Dual Momentum ?",
      ],
    },
    EN: {
      regimes: [
        "The market looks neutral right now: what does that mean?",
        "What does the #1 MDA factor mean?",
        "Is the model reliable (Brier & entropy)?",
      ],
      portfolio: [
        "How does the Adaptive meta-engine work here?",
        "What does the current SPY/TLT correlation mean?",
        "Why is this the top portfolio asset?",
      ],
      backtest: [
        "Does it really beat 60/40 and SPY?",
        "Skill or statistical luck (DSR)?",
        "Are friction and turnover costs too high?",
      ],
      hedging: [
        "Is the Put hedge worthwhile right now?",
        "Explain the Greeks in plain English",
        "What happens in the worst crash scenario?",
      ],
      methodology: [
        "Why a 25-session purge gap?",
        "How does Dual Momentum work?",
      ],
    },
  };

  const ctx = {
    open: false,
    configured: false,
    lang: "FR",
    view: "regimes",
    runId: null,
    portOpt: "adaptive",
    portMode: "dynamic",
    busy: false,
    history: [],
    statusLoaded: false,
    dailyUsed: 0,
    dailyLimit: 100,
    dailyRemaining: 100,
  };

  const DEFAULT_MODEL = "gemini-4-hydrogen";
  const MAX_HISTORY = 6;

  const $ = (id) => document.getElementById(id);
  const tr = (k) => window.appTr(ctx.lang, k);

  // convertit un texte brut en titres, paragraphes, listes, gras et code via dom pur sans innerhtml
  function appendSafeFormattedText(container, rawText) {
    const lines = String(rawText || "").replace(/\r\n/g, "\n").split("\n");
    let listEl = null;
    let listTag = null;

    const appendInline = (parent, text) => {
      const tokenRe = /(\*\*[^*]+\*\*|\*[^*\n]+\*|`[^`]+`)/g;
      let last = 0;
      let match;
      while ((match = tokenRe.exec(text)) !== null) {
        if (match.index > last) parent.appendChild(document.createTextNode(text.slice(last, match.index)));
        const tok = match[0];
        if (tok.startsWith("**")) {
          const strong = document.createElement("strong");
          strong.textContent = tok.slice(2, -2);
          parent.appendChild(strong);
        } else if (tok.startsWith("*")) {
          const em = document.createElement("em");
          em.textContent = tok.slice(1, -1);
          parent.appendChild(em);
        } else {
          const code = document.createElement("code");
          code.textContent = tok.slice(1, -1);
          parent.appendChild(code);
        }
        last = tokenRe.lastIndex;
      }
      if (last < text.length) parent.appendChild(document.createTextNode(text.slice(last)));
    };

    lines.forEach((rawLine) => {
      const line = rawLine.trim();
      if (!line) {
        listEl = null;
        listTag = null;
        return;
      }
      if (/^#{1,4}\s+/.test(line)) {
        listEl = null;
        listTag = null;
        const h4 = document.createElement("h4");
        h4.textContent = line.replace(/^#{1,4}\s+/, "").replace(/\*\*/g, "");
        container.appendChild(h4);
      } else if (/^[-*_]{3,}$/.test(line)) {
        listEl = null;
        listTag = null;
        container.appendChild(document.createElement("hr"));
      } else if (/^[-*•]\s+/.test(line)) {
        if (!listEl || listTag !== "ul") {
          listEl = document.createElement("ul");
          listTag = "ul";
          container.appendChild(listEl);
        }
        const li = document.createElement("li");
        appendInline(li, line.replace(/^[-*•]\s+/, ""));
        listEl.appendChild(li);
      } else if (/^\d+[.)]\s+/.test(line)) {
        if (!listEl || listTag !== "ol") {
          listEl = document.createElement("ol");
          listTag = "ol";
          container.appendChild(listEl);
        }
        const li = document.createElement("li");
        appendInline(li, line.replace(/^\d+[.)]\s+/, ""));
        listEl.appendChild(li);
      } else {
        listEl = null;
        listTag = null;
        const p = document.createElement("p");
        appendInline(p, line);
        container.appendChild(p);
      }
    });
  }

  // ajoute une bulle de message strictement securisee dans la zone de conversation
  function addBubble(kind, text) {
    const box = $("ai-messages");
    const div = document.createElement("div");
    div.className = `ai-msg ${kind}`;
    appendSafeFormattedText(div, text);
    box.appendChild(div);
    box.scrollTop = box.scrollHeight;
    return div;
  }

  // vide le fil de discussion et affiche le message d'accueil ou le guide secrets/
  function resetConversation() {
    ctx.history = [];
    const box = $("ai-messages");
    box.textContent = "";
    addBubble("model", tr("ai_welcome"));
    if (ctx.statusLoaded && !ctx.configured) {
      addBubble("notice", tr("ai_setup_hint"));
    }
  }

  // met a jour les puces de questions rapides selon l'onglet actif
  function renderSuggestions() {
    const box = $("ai-suggestions");
    box.textContent = "";
    const list = (SUGGESTIONS[ctx.lang] && SUGGESTIONS[ctx.lang][ctx.view]) || [];
    list.forEach((promptText) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "ai-chip";
      btn.textContent = promptText;
      btn.addEventListener("click", () => sendQuestion(promptText));
      box.appendChild(btn);
    });
  }

  // met a jour le compteur journalier persistant et la pastille de l'onglet lateral
  function updateQuotaDisplay(quota) {
    if (quota && typeof quota.daily_limit === "number") {
      ctx.dailyUsed = Number(quota.daily_used || 0);
      ctx.dailyLimit = Number(quota.daily_limit || 100);
      ctx.dailyRemaining = Math.max(Number(quota.daily_remaining ?? (ctx.dailyLimit - ctx.dailyUsed)), 0);
    }
    const pill = $("ai-quota-badge");
    const dot = $("ai-side-dot");
    if (pill) {
      const tpl = ctx.dailyRemaining <= 0 ? tr("ai_quota_exhausted") : tr("ai_quota_tpl");
      pill.textContent = tpl
        .replace("{rem}", String(ctx.dailyRemaining))
        .replace("{cap}", String(ctx.dailyLimit));
      pill.classList.toggle("exhausted", ctx.dailyRemaining <= 0);
      pill.classList.toggle("low", ctx.dailyRemaining > 0 && ctx.dailyRemaining <= 15);
    }
    if (dot) {
      dot.classList.remove("ready", "warn", "limit");
      if (!ctx.configured) dot.classList.add("warn");
      else if (ctx.dailyRemaining <= 0) dot.classList.add("limit");
      else if (ctx.dailyRemaining <= 15) dot.classList.add("warn");
      else dot.classList.add("ready");
    }
  }

  // met a jour le badge d'onglet courant, le quota et le statut gemini
  function updateHeaderLabels() {
    const navKey = `nav_${ctx.view}`;
    const viewLabel = tr(navKey);
    $("ai-context-badge").textContent = `${ctx.lang === "FR" ? "Contexte" : "Context"} : ${viewLabel}`;
    $("ai-input").placeholder = tr("ai_placeholder");
    $("ai-status-label").textContent = ctx.configured ? tr("ai_ready") : tr("ai_unconfigured");
    updateQuotaDisplay();
    renderSuggestions();
  }

  // interroge le statut public non sensible de gemini et son quota du jour
  async function loadStatus() {
    const firstLoad = !ctx.statusLoaded;
    try {
      const res = await fetch("/api/assistant/status");
      const info = await res.json();
      ctx.configured = Boolean(info.configured);
      ctx.statusLoaded = true;
      if (info.quota) updateQuotaDisplay(info.quota);
      const sel = $("ai-model-select");
      const prevVal = sel.value;
      sel.textContent = "";
      (info.allowed_models || [DEFAULT_MODEL]).forEach((m) => {
        const opt = document.createElement("option");
        opt.value = m;
        opt.textContent = m;
        if (prevVal ? m === prevVal : m === info.default_model) opt.selected = true;
        sel.appendChild(opt);
      });
      updateHeaderLabels();
      if (firstLoad && !ctx.history.length) resetConversation();
    } catch (_) {
      ctx.configured = false;
      ctx.statusLoaded = true;
      updateHeaderLabels();
    }
  }

  // envoie une question au proxy serveur /api/assistant/chat (cle jamais exposee)
  async function sendQuestion(rawText) {
    const message = String(rawText || "").trim();
    if (!message || ctx.busy) return;
    $("ai-input").value = "";
    addBubble("user", message);

    if (!ctx.configured) {
      addBubble("notice", tr("ai_setup_hint"));
      return;
    }

    ctx.busy = true;
    $("btn-ai-send").disabled = true;
    const thinking = addBubble("model", tr("ai_thinking"));

    try {
      const payload = {
        message,
        model: $("ai-model-select").value || DEFAULT_MODEL,
        lang: ctx.lang,
        view: ctx.view,
        run_id: ctx.runId,
        selected_port_opt: ctx.portOpt,
        selected_port_mode: ctx.portMode,
        history: ctx.history.slice(-MAX_HISTORY),
      };
      const res = await fetch("/api/assistant/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const json = await res.json();
      thinking.remove();

      if (json.quota) updateQuotaDisplay(json.quota);

      if (!res.ok || json.error) {
        if (res.status === 429 || res.status === 502 || res.status === 504) loadStatus();
        addBubble("error", json.error || "Erreur lors de la requete.");
        return;
      }

      const reply = json.reply || "";
      addBubble("model", reply);
      ctx.history.push(
        { role: "user", content: message.slice(0, 1200) },
        { role: "model", content: reply.slice(0, 4000) }
      );
      ctx.history = ctx.history.slice(-MAX_HISTORY);
    } catch (_) {
      thinking.remove();
      addBubble("error", ctx.lang === "FR" ? "Impossible de contacter le serveur local." : "Unable to reach local server.");
    } finally {
      ctx.busy = false;
      $("btn-ai-send").disabled = false;
      $("ai-input").focus();
    }
  }

  // ouvre ou ferme le tiroir lateral droit et synchronise l'onglet lateral
  function setOpen(flag) {
    ctx.open = Boolean(flag);
    const drawer = $("ai-drawer");
    drawer.classList.toggle("open", ctx.open);
    drawer.setAttribute("aria-hidden", ctx.open ? "false" : "true");
    $("btn-toggle-ai").classList.toggle("active", ctx.open);
    const sideTab = $("ai-side-tab");
    if (sideTab) {
      sideTab.classList.toggle("open", ctx.open);
      sideTab.setAttribute("aria-expanded", ctx.open ? "true" : "false");
    }
    if (ctx.open) {
      if (!ctx.statusLoaded) loadStatus();
      setTimeout(() => $("ai-input").focus(), 180);
    }
  }

  // synchronise le contexte actif depuis app.js sans rien envoyer au reseau
  function syncContext({ lang, view, runId, portOpt, portMode }) {
    const langChanged = lang && lang !== ctx.lang;
    if (lang) ctx.lang = lang;
    if (view) ctx.view = view;
    if (runId !== undefined) ctx.runId = runId;
    if (portOpt) ctx.portOpt = portOpt;
    if (portMode) ctx.portMode = portMode;
    updateHeaderLabels();
    if (langChanged && !ctx.history.length) resetConversation();
  }

  // initialise les ecouteurs de l'onglet lateral et du tiroir assistant
  function init() {
    $("btn-toggle-ai").addEventListener("click", () => setOpen(!ctx.open));
    const sideTab = $("ai-side-tab");
    if (sideTab) sideTab.addEventListener("click", () => setOpen(!ctx.open));
    $("btn-ai-close").addEventListener("click", () => setOpen(false));
    $("btn-ai-clear").addEventListener("click", resetConversation);
    $("ai-form").addEventListener("submit", (e) => {
      e.preventDefault();
      sendQuestion($("ai-input").value);
    });
    $("ai-input").addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        sendQuestion($("ai-input").value);
      }
    });
    loadStatus();
  }

  return {
    init,
    syncContext,
    open: () => setOpen(true),
    close: () => setOpen(false),
    toggle: () => setOpen(!ctx.open),
    isOpen: () => ctx.open,
  };
})();
