/*
 * Shared parsing of the "Consulter un palmares" page (extranet FFTA), used by
 * the bookmarklet (bookmarklet.js) and the userscript (assistant.js), both
 * built by generer_bookmarklet.py. Only reads the page already displayed:
 * no request is ever sent. Same parsing as parse_palmares() in
 * palmares_pontoise.py: keep both in sync.
 */
const FORMAT = "palmares-ffta/1";
const PICTOS_FRANCE = ["France.gif", "Coupe-fr.png"];
const MARQUEURS_CAPTCHA = ["captcha-container", "altcha-widget"];
const texte = (el) => (el ? el.textContent.trim() : "");

const pageCaptcha = (doc) => MARQUEURS_CAPTCHA.some((marqueur) => doc.documentElement.innerHTML.includes(marqueur));

const extrairePalmares = (doc) => {
  const titre = /Palmarès de (.+?) \((\d{7}[A-Z])\)(?: - (.+))?/.exec(texte(doc.querySelector("h5.mxgt")));
  if (!titre) {
    return { erreur: "Palmarès introuvable : afficher d'abord un palmarès (Consulter un palmarès > Valider)." };
  }
  /* The "selected" attribute is the season sent to the server */
  const option = doc.querySelector("#SaisonAnnee option[selected]");
  const saison = option ? option.value : "";
  if (!/^\d{4}$/.test(saison)) {
    return { erreur: "Saison consultée introuvable sur la page." };
  }

  const lignes = [];
  doc.querySelectorAll("table.crh").forEach((table) => {
    const officielle = !/non.officielle/i.test(texte(table.querySelector("thead")));
    let discipline = "";
    let sousCategorie = "";
    table.querySelectorAll("tbody tr").forEach((row) => {
      const h3 = row.querySelector("h3");
      if (h3) {
        discipline = texte(h3);
        return;
      }
      if (row.classList.contains("clmt")) {
        sousCategorie = texte(row.querySelector("a"));
        return;
      }
      if (!row.classList.contains("epRow")) {
        return;
      }
      const cells = row.querySelectorAll("td");
      if (cells.length < 3) {
        return;
      }
      /* Some rows (recent Beursault, old seasons) have no place column */
      const avecPlace = cells.length >= 4;
      const date = /\d{2}\/\d{2}\/\d{4}/.exec(texte(cells[0]));
      const pointsTexte = texte(avecPlace ? cells[3] : cells[cells.length - 1]);
      const points = /\d+/.exec(pointsTexte);
      const pictos = Array.from(cells[0].querySelectorAll("img"), (img) =>
        (img.getAttribute("src") || "").split("/").pop(),
      );
      lignes.push({
        discipline: discipline,
        sous_categorie: sousCategorie,
        categorie_officielle: officielle,
        date: date ? date[0] : texte(cells[0]),
        concours: texte(cells[1]),
        place: avecPlace ? texte(cells[2]) : "",
        points: points ? points[0] : pointsTexte,
        resultat_id: row.getAttribute("data-rid") || "",
        championnat_france: pictos.some((picto) => PICTOS_FRANCE.includes(picto)),
      });
    });
  });

  return {
    releve: {
      format: FORMAT,
      licence: titre[2],
      nom: titre[1],
      club: titre[3] || "",
      saison: saison,
      extrait_le: new Date().toISOString(),
      page: location.origin + location.pathname,
      lignes: lignes,
    },
  };
};

/* Builds the JSON file in the browser (Blob) and saves it: no request */
const telecharger = (doc, releve) => {
  const blob = new Blob([JSON.stringify(releve, null, 2)], { type: "application/json" });
  const lien = doc.createElement("a");
  lien.href = URL.createObjectURL(blob);
  lien.download = releve.licence + "_" + releve.saison + ".json";
  doc.body.appendChild(lien);
  lien.click();
  lien.remove();
  setTimeout(() => URL.revokeObjectURL(lien.href), 1000);
};

const bandeau = (doc, message, couleur) => {
  const div = doc.createElement("div");
  div.textContent = message;
  div.style.cssText =
    "position:fixed;top:1em;right:1em;z-index:99999;padding:.8em 1.2em;color:#fff;font:14px sans-serif;border-radius:4px;background:" +
    couleur +
    ";";
  doc.body.appendChild(div);
  setTimeout(() => div.remove(), 5000);
};
