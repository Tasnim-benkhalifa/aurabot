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

  const TEXTES = {
    fr: { accueil: "Bonjour ! Posez-moi une question sur ce site.", saisie: "Votre question...",
      nouveau: "Nouvelle conversation", envoyer: "Envoyer", ouvrir: "Ouvrir le chat",
      erreur: "Service indisponible, réessayez dans un instant.", desactive: "Ce chatbot est désactivé." },
    en: { accueil: "Hello! Ask me a question about this website.", saisie: "Your question...",
      nouveau: "New conversation", envoyer: "Send", ouvrir: "Open chat",
      erreur: "Service unavailable, please try again shortly.", desactive: "This chatbot is disabled." },
    ar: { accueil: "مرحبا! اطرح سؤالا حول هذا الموقع.", saisie: "سؤالك...",
      nouveau: "محادثة جديدة", envoyer: "إرسال", ouvrir: "فتح المحادثة",
      erreur: "الخدمة غير متوفرة، حاول مرة أخرى بعد قليل.", desactive: "المساعد غير مفعل." },
  };
  const t = TEXTES[(navigator.language || "fr").slice(0, 2)] || TEXTES.fr;

  // Personnalisation facultative par site (attributs data-* de la balise <script>)
  const titre = script.dataset.title || "AuraBot";
  let couleur = script.dataset.color || "";
  let suggestions = (script.dataset.questions || "")
    .split("|").map((q) => q.trim()).filter(Boolean).slice(0, 4);

  const host = document.createElement("div");
  document.body.appendChild(host);
  const root = host.attachShadow({ mode: "open" });
  root.innerHTML = `
    <style>
      * { box-sizing: border-box; font-family: system-ui, sans-serif; }
      #bulle { position: fixed; right: 20px; bottom: 20px; width: 60px; height: 60px;
        border-radius: 50%; border: 0; background: var(--c, #4f46e5); color: #fff; font-size: 26px;
        cursor: pointer; z-index: 2147483647; }
      #fenetre { position: fixed; right: 20px; bottom: 90px; width: min(360px, 90vw);
        height: min(480px, 70vh); display: flex; flex-direction: column; background: #fff;
        color: #111; border: 1px solid #ddd; border-radius: 12px;
        box-shadow: 0 8px 30px #0003; z-index: 2147483647; }
      #fenetre[hidden] { display: none; }
      header { display: flex; justify-content: space-between; align-items: center;
        padding: 12px; background: var(--c, #4f46e5); color: #fff; border-radius: 12px 12px 0 0; }
      #nouveau { border: 1px solid #fff8; border-radius: 6px; background: none;
        color: #fff; font-size: 12px; padding: 4px 8px; cursor: pointer; }
      #messages { flex: 1; overflow-y: auto; padding: 10px; }
      .msg { margin: 6px 0; padding: 8px 10px; border-radius: 10px; background: #f1f1f4;
        white-space: pre-wrap; font-size: 14px; }
      .moi { background: #e0e7ff; margin-left: 40px; }
      a { display: block; font-size: 12px; color: var(--c, #4f46e5); margin-top: 4px; }
      #saisie { display: flex; gap: 6px; padding: 10px; border-top: 1px solid #eee; }
      input { flex: 1; min-width: 0; padding: 8px; border: 1px solid #ccc; border-radius: 8px; }
      #envoyer { border: 0; border-radius: 8px; background: var(--c, #4f46e5); color: #fff;
        padding: 0 14px; cursor: pointer; }
      .suggestion { display: block; margin: 6px 0; padding: 6px 10px; font-size: 13px;
        text-align: left; background: #fff; color: var(--c, #4f46e5);
        border: 1px solid var(--c, #4f46e5); border-radius: 16px; cursor: pointer; }
    </style>
    <div id="fenetre" hidden>
      <header><span id="titre"></span><button id="nouveau">${t.nouveau}</button></header>
      <div id="messages"></div>
      <div id="saisie">
        <input maxlength="500" dir="auto" placeholder="${t.saisie}">
        <button id="envoyer" aria-label="${t.envoyer}">➤</button>
      </div>
    </div>
    <button id="bulle" aria-label="${t.ouvrir}">💬</button>`;

  const $ = (s) => root.querySelector(s);
  const fenetre = $("#fenetre"), messages = $("#messages"), champ = $("input");

  $("#titre").textContent = titre;
  const colorer = () => {
    if (couleur && CSS.supports("color", couleur)) host.style.setProperty("--c", couleur);
  };
  colorer();

  function ajouter(texte, classe = "") {
    const div = document.createElement("div");
    div.className = "msg " + classe;
    div.dir = "auto";
    div.textContent = texte;
    messages.appendChild(div);
    messages.scrollTop = messages.scrollHeight;
    return div;
  }

  let accueilServeur = "";
  function accueil() {
    ajouter(script.dataset.welcome || accueilServeur || t.accueil);
    for (const question of suggestions) {
      const bouton = document.createElement("button");
      bouton.className = "suggestion";
      bouton.textContent = question;
      bouton.onclick = () => {
        if (occupe) return;
        champ.value = question;
        envoyer();
      };
      messages.appendChild(bouton);
    }
  }

  // Historique gardé dans l'onglet : il survit au rechargement et au changement de page
  const cleHistorique = "aurabot_historique_" + siteId;
  let historique = [];
  try {
    const sauvegarde = JSON.parse(sessionStorage.getItem(cleHistorique));
    if (Array.isArray(sauvegarde)) historique = sauvegarde;
  } catch {}
  function memoriser() {
    historique = historique.slice(-40);
    try { sessionStorage.setItem(cleHistorique, JSON.stringify(historique)); } catch {}
  }

  function ajouterSources(bulle, sources) {
    for (const s of sources) {
      if (!/^https?:\/\//i.test(s.url)) continue;
      const a = document.createElement("a");
      a.href = s.url;
      a.textContent = "↗ " + s.title;
      bulle.appendChild(a);
    }
  }

  function afficher() {
    messages.replaceChildren();
    accueil();
    for (const echange of historique) {
      ajouter(echange.question, "moi");
      ajouterSources(ajouter(echange.reponse), echange.sources);
    }
  }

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
      if (r.status === 403) { bot.textContent = t.desactive; occupe = false; return; }
      if (!r.ok) throw new Error(r.status);
      const data = await r.json();
      bot.textContent = data.answer;
      ajouterSources(bot, data.sources);
      historique.push({ question, reponse: data.answer, sources: data.sources });
      memoriser();
    } catch {
      bot.textContent = t.erreur;
    }
    occupe = false;
    messages.scrollTop = messages.scrollHeight;
  }

  $("#nouveau").onclick = () => {
    if (occupe) return;
    enregistrer(nouvelId());
    historique = [];
    memoriser();
    afficher();
    champ.focus();
  };
  $("#bulle").onclick = () => { fenetre.hidden = !fenetre.hidden; champ.focus(); };
  $("#envoyer").onclick = envoyer;
  champ.onkeydown = (e) => { if (e.key === "Enter") envoyer(); };
  afficher();

  // Valeurs automatiques du serveur ; les attributs data-* restent prioritaires
  fetch(api + "/api/config/" + encodeURIComponent(siteId))
    .then((r) => (r.ok ? r.json() : null))
    .then((config) => {
      if (!config) return;
      if (config.active === false) { host.remove(); return; }
      if (!couleur) { couleur = config.color; colorer(); }
      accueilServeur = config.welcome;
      if (!script.dataset.title) $("#titre").textContent = config.title;
      if (!suggestions.length) suggestions = config.questions;
      if (!occupe) afficher();
    })
    .catch(() => {});
})();