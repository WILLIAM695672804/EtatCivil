/* Composants partagés : appels à l'API, modale, toasts, centre de notifications,
   erreurs de saisie sous les champs, stepper. Aucune dépendance externe. */
(function () {
  "use strict";

  const $ = (sel, racine = document) => racine.querySelector(sel);
  const $$ = (sel, racine = document) => Array.from(racine.querySelectorAll(sel));
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const icone = (nom, classe = "i") => `<svg class="${classe}" aria-hidden="true"><use href="#i-${nom}"/></svg>`;

  function cookie(nom) {
    const m = document.cookie.match(new RegExp("(^|; )" + nom + "=([^;]*)"));
    return m ? decodeURIComponent(m[2]) : "";
  }

  /* ------------------------------------------------------------------ API */
  class ErreurApi extends Error {
    constructor(statut, donnees) {
      super((donnees && (donnees.detail || donnees.titre)) || "Erreur");
      this.statut = statut;
      this.donnees = donnees || {};
    }
    get estSaisie() { return this.donnees.type === "saisie"; }
  }

  async function api(url, { methode = "GET", corps } = {}) {
    const options = { method: methode, credentials: "same-origin", headers: { Accept: "application/json" } };
    if (corps instanceof FormData) {
      options.body = corps; // envoi de fichier : le navigateur fixe lui-même le Content-Type
    } else if (corps !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(corps);
    }
    if (methode !== "GET") options.headers["X-CSRFToken"] = cookie("csrftoken");
    let reponse;
    try {
      reponse = await fetch("/api" + url, options);
    } catch (e) {
      throw new ErreurApi(0, { type: "regle_metier", titre: "Connexion impossible",
        detail: "Le serveur ne répond pas. Vérifiez votre connexion Internet puis réessayez.", marche_a_suivre: "" });
    }
    if (reponse.status === 204) return null;
    let donnees = null;
    try { donnees = await reponse.json(); } catch (e) { /* réponse vide */ }
    if (!reponse.ok) {
      if (reponse.status === 401 || (reponse.status === 403 && donnees && donnees.titre === "Session expirée")) {
        await modale({ titre: "Session expirée", message: "Vous devez vous reconnecter pour continuer.", niveau: "ALERTE",
          boutons: [{ libelle: "Se reconnecter", valeur: true }] });
        location.href = "/connexion/?suivant=" + encodeURIComponent(location.pathname);
      }
      throw new ErreurApi(reponse.status, donnees);
    }
    return donnees;
  }

  /* ------------------------------------------------------------ Modale */
  let modaleOuverte = false;
  const fileToasts = [];

  /** Modale bloquante : erreurs critiques, confirmations irréversibles, mot de passe affiché une fois.
   *  Renvoie une promesse résolue avec la valeur du bouton choisi (false si Échap). */
  function modale({ titre, message = "", html = "", niveau = "INFO", boutons, enregistrer = false, lien = "" }) {
    return new Promise((resoudre) => {
      const d = document.createElement("dialog");
      d.className = "modale";
      d.setAttribute("aria-labelledby", "modale-titre");
      const nomIcone = { ERREUR: "alerte", SUCCES: "ok", ALERTE: "alerte" }[niveau] || "info";
      boutons = boutons || [{ libelle: "J'ai compris", valeur: true }];
      d.innerHTML = `<div class="modale-corps">
          <div class="modale-icone ${niveau}">${icone(nomIcone)}</div>
          <h2 id="modale-titre">${esc(titre)}</h2>
          ${message ? `<p>${esc(message)}</p>` : ""}${html}
          <div class="boutons">${boutons.map((b, i) =>
            `<button type="button" class="btn ${b.classe || (i === 0 ? "" : "secondaire")}" data-i="${i}">${esc(b.libelle)}</button>`).join("")}</div>
        </div>`;
      document.body.appendChild(d);
      modaleOuverte = true;
      const fermer = (valeur) => {
        d.close();
        d.remove();
        modaleOuverte = false;
        resoudre(valeur);
        viderFileToasts();
      };
      d.addEventListener("cancel", (e) => { e.preventDefault(); fermer(false); }); // Échap
      $$("[data-i]", d).forEach((b) => b.addEventListener("click", () => fermer(boutons[+b.dataset.i].valeur)));
      d.showModal();
      const premier = $("[data-autofocus]", d) || $(".boutons .btn", d);
      if (premier) premier.focus();
      // Centre de notifications : la modale peut être retrouvée si on la ferme par erreur.
      if (enregistrer && document.body.dataset.connecte === "1") {
        api("/notifications/", { methode: "POST", corps: { titre, message: message || d.textContent.trim().slice(0, 1900), niveau, affichage: "MODALE", lien } })
          .catch(() => {});
      }
    });
  }

  function confirmer(titre, message, libelleOk = "Confirmer", danger = false) {
    return modale({ titre, message, niveau: danger ? "ALERTE" : "INFO",
      boutons: [{ libelle: libelleOk, valeur: true, classe: danger ? "danger" : "" }, { libelle: "Annuler", valeur: false }] });
  }

  /** Affiche une erreur d'API : sous les champs si c'est une erreur de saisie, sinon en modale. */
  function afficherErreur(err, formulaire) {
    if (err instanceof ErreurApi && err.estSaisie && formulaire) {
      afficherErreursChamps(formulaire, err.donnees.champs || {});
      return;
    }
    const d = (err && err.donnees) || {};
    const html = d.marche_a_suivre ? `<div class="encadre"><strong>Marche à suivre</strong><p class="petit" style="margin:4px 0 0">${esc(d.marche_a_suivre)}</p></div>` : "";
    modale({ titre: d.titre || "Une erreur est survenue", message: d.detail || "Réessayez dans un instant.",
      html, niveau: "ERREUR", enregistrer: !!d.titre, lien: location.pathname });
    if (!(err instanceof ErreurApi)) console.error(err);
  }

  /* ------------------------------------------------------------ Toasts */
  function toast(titre, message = "", { lien = "", duree = 7000 } = {}) {
    if (modaleOuverte) { fileToasts.push([titre, message, { lien, duree }]); return; } // pas de toast sous une modale
    const zone = $("#toasts");
    const t = document.createElement("div");
    t.className = "toast";
    t.innerHTML = `${icone("ok")}<div class="t-corps"><strong>${esc(titre)}</strong>${esc(message)}
      ${lien ? ` <a href="${esc(lien)}">Voir</a>` : ""}</div>
      <button type="button" class="btn-icone" aria-label="Fermer la notification">${icone("x")}</button>`;
    zone.appendChild(t);
    let minuteur;
    const demarrer = () => { minuteur = setTimeout(() => t.remove(), duree); };
    const suspendre = () => clearTimeout(minuteur);
    t.addEventListener("mouseenter", suspendre);
    t.addEventListener("mouseleave", demarrer);
    t.addEventListener("focusin", suspendre);
    t.addEventListener("focusout", demarrer);
    $("button", t).addEventListener("click", () => t.remove());
    demarrer();
    rafraichirCloche();
  }
  function viderFileToasts() { while (!modaleOuverte && fileToasts.length) toast(...fileToasts.shift()); }

  /* ------------------------------------------------- Cloche (badge) */
  async function rafraichirCloche() {
    if (document.body.dataset.connecte !== "1") return;
    try {
      const { non_lues } = await api("/notifications/compteur/");
      $$(".pastille").forEach((p) => {
        p.hidden = non_lues === 0;
        p.textContent = non_lues > 99 ? "99+" : non_lues;
      });
      $$(".lien-notifs").forEach((a) => a.setAttribute("aria-label", `Notifications, ${non_lues} non lue(s)`));
    } catch (e) { /* silencieux */ }
  }

  /* ------------------------------------------- Formulaires et erreurs */
  function lireFormulaire(form) {
    const resultat = {};
    $$("input, select, textarea", form).forEach((el) => {
      if (!el.name || el.disabled) return;
      if ((el.type === "radio" || el.type === "checkbox") && !el.checked) return;
      if (el.type === "file") return; // les fichiers sont ajoutés à part, dans un FormData
      let valeur = el.value.trim();
      if (el.type === "checkbox" && el.dataset.liste !== undefined) {
        const parts = el.name.split(".");
        let c = resultat;
        parts.slice(0, -1).forEach((p) => (c = c[p] = c[p] || {}));
        (c[parts.at(-1)] = c[parts.at(-1)] || []).push(valeur);
        return;
      }
      if (valeur === "" && el.dataset.vide === "null") valeur = null;
      const parts = el.name.split(".");
      let cible = resultat;
      parts.slice(0, -1).forEach((p) => (cible = cible[p] = cible[p] || {}));
      cible[parts.at(-1)] = valeur;
    });
    return resultat;
  }

  function effacerErreurs(form) {
    $$(".erreur-champ", form).forEach((e) => e.remove());
    $$(".champ.invalide", form).forEach((c) => c.classList.remove("invalide"));
    $$("[aria-invalid]", form).forEach((c) => { c.removeAttribute("aria-invalid"); c.removeAttribute("aria-describedby"); });
    const resume = $(".resume-erreurs", form);
    if (resume) resume.remove();
  }

  function erreurSousChamp(el, message) {
    const champ = el.closest(".champ") || el.parentElement;
    champ.classList.add("invalide");
    $$(".erreur-champ", champ).forEach((e) => e.remove());
    const id = "err-" + (el.id || el.name || Math.random().toString(36).slice(2)).replace(/\W/g, "-");
    const p = document.createElement("p");
    p.className = "erreur-champ";
    p.id = id;
    p.innerHTML = icone("alerte") + `<span>${esc(message)}</span>`;
    champ.appendChild(p);
    el.setAttribute("aria-invalid", "true");
    el.setAttribute("aria-describedby", id);
  }

  function afficherErreursChamps(form, champs) {
    effacerErreurs(form);
    const liste = [];
    let premier = null;
    Object.entries(champs).forEach(([nom, messages]) => {
      const message = [].concat(messages).join(" ");
      const el = form.querySelector(`[name="${CSS.escape(nom)}"]`);
      if (el) {
        erreurSousChamp(el, message);
        premier = premier || el;
        // Revenir à l'étape du stepper qui contient le champ fautif
        const etape = el.closest("[data-etape]");
        if (etape && form._stepper) form._stepper.aller(+etape.dataset.etape, false);
      }
      const libelle = el ? ($(`label[for="${el.id}"]`, form)?.textContent || nom) : "";
      liste.push(`<li>${libelle ? `<a href="#${esc(el.id)}">${esc(libelle.trim())}</a> : ` : ""}${esc(message)}</li>`);
    });
    const resume = document.createElement("div");
    resume.className = "resume-erreurs";
    resume.setAttribute("role", "alert");
    resume.tabIndex = -1;
    resume.innerHTML = `<strong>Corrigez ${liste.length > 1 ? `les ${liste.length} erreurs` : "l'erreur"} ci-dessous</strong><ul>${liste.join("")}</ul>`;
    const visible = form._stepper ? form._stepper.etapeCourante() : form;
    visible.prepend(resume);
    (premier || resume).focus();
  }

  /** Validation à la sortie du champ (pas pendant la frappe), messages en français. */
  function messageValidite(el) {
    const v = el.validity;
    if (v.valid) return "";
    const libelle = ($(`label[for="${el.id}"]`)?.textContent || "Ce champ").replace("*", "").trim();
    if (v.valueMissing) return el.dataset.msgRequis || `Renseignez : ${libelle.toLowerCase()}.`;
    if (v.patternMismatch) return el.dataset.msgFormat || "Le format n'est pas valide.";
    if (v.typeMismatch && el.type === "email") return "Saisissez une adresse e-mail valide, par exemple nom@exemple.cm.";
    if (v.rangeOverflow) return el.dataset.msgMax || "La valeur est trop grande.";
    if (v.rangeUnderflow) return el.dataset.msgMin || "La valeur est trop petite.";
    if (v.tooShort || v.tooLong) return "La longueur n'est pas valide.";
    return el.validationMessage;
  }

  function validerChamps(conteneur) {
    let premier = null;
    $$("input, select, textarea", conteneur).forEach((el) => {
      if (el.disabled || el.closest("[hidden]")) return;
      const champ = el.closest(".champ");
      if (champ) { champ.classList.remove("invalide"); $$(".erreur-champ", champ).forEach((e) => e.remove()); }
      el.removeAttribute("aria-invalid");
      const msg = messageValidite(el);
      if (msg) { erreurSousChamp(el, msg); premier = premier || el; }
    });
    if (premier) premier.focus();
    return !premier;
  }

  function effacerSiCorrige(el) {
    const champ = el.closest(".champ");
    if (!champ || !champ.classList.contains("invalide")) return;
    const groupe = el.type === "radio" ? $$(`[name="${CSS.escape(el.name)}"]`, champ) : [el];
    if (groupe.some((x) => messageValidite(x))) return;
    $$(".erreur-champ", champ).forEach((x) => x.remove());
    champ.classList.remove("invalide");
    groupe.forEach((x) => { x.removeAttribute("aria-invalid"); x.removeAttribute("aria-describedby"); });
  }

  function activerValidationSortie(form) {
    form.noValidate = true;
    // Une erreur disparaît dès que le champ est corrigé (pendant la frappe) ; une nouvelle
    // erreur n'apparaît qu'en quittant le champ. Évite les sauts de mise en page au clic suivant.
    form.addEventListener("input", (e) => effacerSiCorrige(e.target));
    form.addEventListener("change", (e) => effacerSiCorrige(e.target));
    form.addEventListener("focusout", (e) => {
      const el = e.target;
      if (!el.matches("input, select, textarea") || el.type === "radio") return;
      const champ = el.closest(".champ");
      if (!champ) return;
      const msg = messageValidite(el);
      const avaitErreur = champ.classList.contains("invalide");
      el.dataset.touche = "1";
      if (msg && (el.value || avaitErreur)) {
        // Une erreur déjà affichée reste en place (pas de saut de mise en page) jusqu'à correction.
        erreurSousChamp(el, msg);
        return;
      }
      $$(".erreur-champ", champ).forEach((x) => x.remove());
      champ.classList.remove("invalide");
      el.removeAttribute("aria-invalid");
    });
  }

  /* --------------------------------------------------------- Stepper */
  class Stepper {
    /** form contient des <section data-etape="0" data-titre="…">. Brouillon sauvegardé localement. */
    constructor(form, { cleBrouillon, auChangement, auRecap } = {}) {
      this.form = form;
      form._stepper = this;
      this.etapes = $$("[data-etape]", form);
      this.i = 0;
      this.cle = cleBrouillon;
      this.auChangement = auChangement;
      this.auRecap = auRecap;
      const zone = form.closest(".stepper-grille") || form.parentElement;
      this.titre = $(".etape-titre", zone);
      this.numero = $(".etape-n", zone);
      this.barre = $(".progression span", zone);
      this.liste = $(".etapes-liste", zone);
      if (this.liste) {
        this.liste.innerHTML = this.etapes.map((e, i) => `<li><span class="num">${i + 1}</span>${esc(e.dataset.titre)}</li>`).join("");
      }
      this.prec = $("[data-prec]", form);
      this.suiv = $("[data-suiv]", form);
      this.envoi = $("[data-envoi]", form);
      this.prec.addEventListener("click", () => this.aller(this.i - 1));
      this.suiv.addEventListener("click", () => { if (validerChamps(this.etapes[this.i])) this.aller(this.i + 1); });
      form.addEventListener("click", (e) => {
        const m = e.target.closest("[data-modifier]");
        if (m) this.aller(+m.dataset.modifier);
      });
      activerValidationSortie(form);
      this.restaurer();
      form.addEventListener("input", () => this.sauver());
      this.aller(0, false);
    }
    etapeCourante() { return this.etapes[this.i]; }
    aller(i, focus = true) {
      if (i < 0 || i >= this.etapes.length) return;
      this.i = i;
      this.etapes.forEach((e, k) => (e.hidden = k !== i));
      const n = this.etapes.length;
      if (this.numero) this.numero.textContent = `Étape ${i + 1} sur ${n}`;
      if (this.titre) this.titre.textContent = this.etapes[i].dataset.titre;
      if (this.barre) this.barre.style.width = `${((i + 1) / n) * 100}%`;
      if (this.liste) $$("li", this.liste).forEach((li, k) => {
        li.toggleAttribute("aria-current", k === i);
        if (k === i) li.setAttribute("aria-current", "step");
        li.classList.toggle("faite", k < i);
      });
      this.prec.hidden = i === 0;
      this.suiv.hidden = i === n - 1;
      if (this.envoi) this.envoi.hidden = i !== n - 1;
      if (this.etapes[i].dataset.recap !== undefined && this.auRecap) this.auRecap(lireFormulaire(this.form), this.etapes[i]);
      if (this.auChangement) this.auChangement(i);
      if (focus) {
        const t = this.titre || this.etapes[i];
        t.tabIndex = -1;
        t.focus();
        window.scrollTo({ top: 0 });
      }
    }
    sauver() {
      if (!this.cle) return;
      try {
        const valeurs = {};
        $$("input, select, textarea", this.form).forEach((el) => {
          if (!el.name || el.type === "password" || el.type === "file") return;
          if (el.type === "radio") { if (el.checked) valeurs[el.name] = el.value; } else valeurs[el.name] = el.value;
        });
        localStorage.setItem(this.cle, JSON.stringify(valeurs));
      } catch (e) { /* stockage indisponible */ }
    }
    restaurer() {
      if (!this.cle) return;
      let valeurs = null;
      try { valeurs = JSON.parse(localStorage.getItem(this.cle) || "null"); } catch (e) { /* ignore */ }
      if (!valeurs) return;
      Object.entries(valeurs).forEach(([nom, v]) => {
        $$(`[name="${CSS.escape(nom)}"]`, this.form).forEach((el) => {
          if (el.type === "radio") el.checked = el.value === v; else if (!el.readOnly && el.type !== "file") el.value = v;
        });
      });
      this.brouillonRestaure = true;
    }
    effacerBrouillon() { try { localStorage.removeItem(this.cle); } catch (e) { /* ignore */ } }
  }

  /* --------------------------------------------------------- Divers */
  async function soumettre(bouton, action) {
    const libelle = bouton.innerHTML;
    bouton.disabled = true;
    bouton.innerHTML = "Envoi…";
    try { return await action(); } finally { bouton.disabled = false; bouton.innerHTML = libelle; }
  }

  function badge(code, libelle) { return `<span class="badge b-${esc(code)}">${esc(libelle)}</span>`; }

  async function copier(texte, bouton) {
    try {
      await navigator.clipboard.writeText(texte);
    } catch (e) {
      const t = document.createElement("textarea");
      t.value = texte; document.body.appendChild(t); t.select(); document.execCommand("copy"); t.remove();
    }
    if (bouton) { const a = bouton.innerHTML; bouton.innerHTML = icone("ok") + "Copié"; setTimeout(() => (bouton.innerHTML = a), 2000); }
  }

  /* Menu repliable (agent / admin) */
  function initMenu() {
    const btn = $(".btn-menu"), nav = $(".nav-laterale"), voile = $(".voile");
    if (!btn || !nav) return;
    const basculer = (ouvrir) => {
      nav.classList.toggle("ouverte", ouvrir);
      voile.hidden = !ouvrir;
      btn.setAttribute("aria-expanded", ouvrir);
      if (ouvrir) $("a", nav).focus(); else btn.focus();
    };
    btn.addEventListener("click", () => basculer(!nav.classList.contains("ouverte")));
    voile.addEventListener("click", () => basculer(false));
    document.addEventListener("keydown", (e) => { if (e.key === "Escape" && nav.classList.contains("ouverte")) basculer(false); });
  }

  async function deconnexion() {
    await api("/auth/deconnexion/", { methode: "POST" }).catch(() => {});
    location.href = "/connexion/";
  }

  document.addEventListener("DOMContentLoaded", () => {
    initMenu();
    $$("[data-deconnexion]").forEach((b) => b.addEventListener("click", deconnexion));
    $$("[data-afficher-mdp]").forEach((b) => b.addEventListener("click", () => {
      const input = b.parentElement.querySelector("input");
      const visible = input.type === "text";
      input.type = visible ? "password" : "text";
      b.setAttribute("aria-label", visible ? "Afficher le mot de passe" : "Masquer le mot de passe");
      b.innerHTML = icone(visible ? "oeil" : "oeil-barre");
    }));
    rafraichirCloche();
    setInterval(rafraichirCloche, 60000);
    // Toast transmis par la page précédente (après une redirection)
    try {
      const t = JSON.parse(sessionStorage.getItem("toast") || "null");
      if (t) { sessionStorage.removeItem("toast"); toast(t.titre, t.message, { lien: t.lien }); }
    } catch (e) { /* ignore */ }
  });

  function toastApresRedirection(titre, message, lien = "") {
    try { sessionStorage.setItem("toast", JSON.stringify({ titre, message, lien })); } catch (e) { /* ignore */ }
  }

  window.EC = { $, $$, esc, icone, api, ErreurApi, modale, confirmer, afficherErreur, toast, toastApresRedirection,
    lireFormulaire, effacerErreurs, afficherErreursChamps, validerChamps, activerValidationSortie, Stepper,
    soumettre, badge, copier, rafraichirCloche };
})();
