/* Blocs de formulaire réutilisés par les demandes de naissance et de mariage. */
(function () {
  "use strict";
  const { esc } = EC;

  /** Champs d'identité d'une personne, nommés `${p}.nom`, `${p}.prenoms`… */
  function blocPersonne(p, { sexe = null, cniRequise = false, avecProfession = true } = {}) {
    const id = (c) => `${p}-${c}`;
    return `
      <input type="hidden" name="${p}.id" id="${id("id")}" data-vide="null">
      <div class="grille-2">
        <div class="champ"><label for="${id("nom")}">Nom</label>
          <input id="${id("nom")}" name="${p}.nom" required maxlength="60" autocomplete="off"></div>
        <div class="champ"><label for="${id("prenoms")}">Prénoms</label>
          <input id="${id("prenoms")}" name="${p}.prenoms" required maxlength="100" autocomplete="off"></div>
        <div class="champ"><label for="${id("cni")}">Numéro de CNI${cniRequise ? "" : " (si disponible)"}</label>
          <input id="${id("cni")}" name="${p}.numero_cni" inputmode="numeric" pattern="[0-9]{9,17}" ${cniRequise ? "required" : ""}
                 data-msg-format="Le numéro de CNI comporte de 9 à 17 chiffres." data-vide="null"></div>
        ${sexe ? `<input type="hidden" name="${p}.sexe" value="${sexe}">` : `
        <div class="champ"><label for="${id("sexe")}">Sexe</label>
          <select id="${id("sexe")}" name="${p}.sexe" required><option value="">Choisir…</option><option value="M">Masculin</option><option value="F">Féminin</option></select></div>`}
        <div class="champ"><label for="${id("dn")}">Date de naissance</label>
          <input id="${id("dn")}" name="${p}.date_naissance" type="date" required></div>
        <div class="champ"><label for="${id("ln")}">Lieu de naissance</label>
          <input id="${id("ln")}" name="${p}.lieu_naissance" required maxlength="100"></div>
        <div class="champ"><label for="${id("nat")}">Nationalité</label>
          <input id="${id("nat")}" name="${p}.nationalite" value="Camerounaise" maxlength="50"></div>
        ${avecProfession ? `<div class="champ"><label for="${id("prof")}">Profession (facultatif)</label>
          <input id="${id("prof")}" name="${p}.profession" maxlength="80"></div>
        <div class="champ"><label for="${id("adr")}">Domicile (facultatif)</label>
          <input id="${id("adr")}" name="${p}.adresse" maxlength="150"></div>` : ""}
      </div>`;
  }

  /** Préremplit un bloc avec l'identité du citoyen connecté (pas de ressaisie, WCAG 3.3.7) et le verrouille. */
  function remplirAvecMoi(form, p, moi, verrouiller = true) {
    const champs = { id: moi.id, nom: moi.nom, prenoms: moi.prenoms, numero_cni: moi.numero_cni || "",
      sexe: moi.sexe, date_naissance: moi.date_naissance.split("/").reverse().join("-"),
      lieu_naissance: moi.lieu_naissance, nationalite: moi.nationalite, profession: moi.profession, adresse: moi.adresse };
    Object.entries(champs).forEach(([c, v]) => {
      const el = form.querySelector(`[name="${p}.${c}"]`);
      if (!el) return;
      el.value = v ?? "";
      if (c !== "id") { el.readOnly = verrouiller; if (el.tagName === "SELECT") el.disabled = verrouiller; }
    });
  }

  function viderBloc(form, p) {
    form.querySelectorAll(`[name^="${p}."]`).forEach((el) => {
      el.readOnly = false; el.disabled = false;
      if (el.type !== "hidden" || el.name.endsWith(".id")) el.value = el.name.endsWith("nationalite") ? "Camerounaise" : "";
    });
  }

  function activerBloc(form, p, actif) {
    const bloc = form.querySelector(`[data-bloc="${p}"]`);
    if (bloc) bloc.hidden = !actif;
    form.querySelectorAll(`[name^="${p}."]`).forEach((el) => (el.disabled = !actif));
  }

  const date = (d) => (d ? d.split("-").reverse().join("/") : "—");

  function recapPersonne(o) {
    if (!o) return [["", "Non déclaré"]];
    return [["Nom", o.nom], ["Prénoms", o.prenoms], ["CNI", o.numero_cni], ["Né(e) le", date(o.date_naissance)],
      ["À", o.lieu_naissance], ["Profession", o.profession]].filter(([, v]) => v);
  }

  function blocRecap(titre, etape, lignes) {
    return `<div class="recap-bloc"><div class="haut"><h3 style="margin:0">${esc(titre)}</h3>
      <button type="button" class="btn discret compact" data-modifier="${etape}" aria-label="Modifier : ${esc(titre)}">Modifier</button></div>
      <dl class="dl">${lignes.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v || "—")}</dd>`).join("")}</dl></div>`;
  }

  /** Retire les champs vides / id nul pour que l'API reçoive des objets propres. */
  function nettoyer(o) {
    if (!o || typeof o !== "object") return o;
    Object.keys(o).forEach((k) => { if (o[k] === null || o[k] === "") delete o[k]; else if (typeof o[k] === "object") nettoyer(o[k]); });
    return o;
  }

  window.Formulaires = { blocPersonne, remplirAvecMoi, viderBloc, activerBloc, recapPersonne, blocRecap, date, nettoyer };
})();
