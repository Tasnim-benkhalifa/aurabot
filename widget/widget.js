(() => {
  const script = document.currentScript;
  const siteId = script.dataset.siteId;
  const api = new URL(script.src).origin;
  const cle = "aurabot_session_" + siteId;

  const nouvelId = () =>
    crypto.randomUUID ? crypto.randomUUID()
      : Date.now().toString(36) + "-" + Math.random().toString(36).slice(2);

  let sessionId;
  try { sessionId = sessionStorage.getItem(cle); } catch {}
  const enregistrer = (id) => {
    sessionId = id;
    try { sessionStorage.setItem(cle, id); } catch {}
  };
  if (!sessionId) enregistrer(nouvelId());

  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = host.attachShadow({ mode: "open" });
  root.innerHTML = `
    <style>
      * { box-sizing: border-box; font-family: system-ui, sans-serif; }
      #bulle { position: fixed; right: 20px; bottom: 20px; width: 60px; height: 60px;
        border-radius: 50%; border: 0; background: #4f46e5; color: #fff; font-size: 26px;
        cursor: pointer; z-index: 2147483647; }
      #fenetre { position: fixed; right: 20px; bottom: 90px; width: min(360px, 90vw);
        height: min(480px, 70vh); display: flex; flex-direction: column; background: #fff;
        color: #111; border: 1px solid #ddd; border-radius: 12px;
        box-shadow: 0 8px 30px #0003; z-index: 2147483647; }
      #fenetre[hidden] { display: none; }
      header { display: flex; justify-content: space-between; align-items: center;
        padding: 12px; background: #4f46e5; color: #fff; border-radius: 12px 12px 0 0; }
      #nouveau { border: 1px solid #fff8; border-radius: 6px; background: none;
        color: #fff; font-size: 12px; padding: 4px 8px; cursor: pointer; }
      #messages { flex: 1; overflow-y: auto; padding: 10px; }
      .msg { margin: 6px 0; padding: 8px 10px; border-radius: 10px; background: #f1f1f4;
        white-space: pre-wrap; font-size: 14px; }
      .moi { background: #e0e7ff; margin-left: 40px; }
      a { display: block; font-size: 12px; color: #4f46e5; margin-top: 4px; }
      #saisie { display: flex; gap: 6px; padding: 10px; border-top: 1px solid #eee; }
      input { flex: 1; min-width: 0; padding: 8px; border: 1px solid #ccc; border-radius: 8px; }
      #envoyer { border: 0; border-radius: 8px; background: #4f46e5; color: #fff;
        padding: 0 14px; cursor: pointer; }
    </style>
    <div id="fenetre" hidden>
      <header><span>AuraBot</span><button id="nouveau">Nouvelle conversation</button></header>
      <div id="messages"></div>
      <div id="saisie">
        <input maxlength="500" placeholder="Votre question...">
        <button id="envoyer" aria-label="Envoyer">➤</button>
      </div>
    </div>
    <button id="bulle" aria-label="Ouvrir le chat">💬</button>`;

  const $ = (s) => root.querySelector(s);
  const fenetre = $("#fenetre"), messages = $("#messages"), champ = $("input");

  function ajouter(texte, classe = "") {
    const div = document.createElement("div");
    div.className = "msg " + classe;
    div.textContent = texte;
    messages.appendChild(div);
    messages.scrollTop = messages.scrollHeight;
    return div;
  }

  const accueil = () => ajouter("Bonjour ! Posez-moi une question sur ce site.");

  let occupe = false;
  async function envoyer() {
    const question = champ.value.trim();
    if (!question || occupe) return;
    occupe = true;
    champ.value = "";
    ajouter(question, "moi");
    const bot = ajouter("...");
    try {
      const r = await fetch(api + "/api/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ site_id: siteId, message: question, session_id: sessionId }),
      });
      if (!r.ok) throw new Error(r.status);
      const data = await r.json();
      bot.textContent = data.answer;
      for (const s of data.sources) {
        const a = document.createElement("a");
        a.href = s.url;
        a.textContent = "↗ " + s.title;
        bot.appendChild(a);
      }
    } catch {
      bot.textContent = "Service indisponible, réessayez dans un instant.";
    }
    occupe = false;
    messages.scrollTop = messages.scrollHeight;
  }

  $("#nouveau").onclick = () => {
    if (occupe) return;
    enregistrer(nouvelId());
    messages.replaceChildren();
    accueil();
    champ.focus();
  };
  $("#bulle").onclick = () => { fenetre.hidden = !fenetre.hidden; champ.focus(); };
  $("#envoyer").onclick = envoyer;
  champ.onkeydown = (e) => { if (e.key === "Enter") envoyer(); };
  accueil();
})();