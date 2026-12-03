/*
 * Userscript body: chains the manual consultation of the palmares listed in
 * liste_travail.yaml (functions from extraire_palmares.js).
 * When a palmares of the list is displayed, it downloads its JSON, removes
 * it from the queue and pre-fills the next licence and season. It never
 * submits the form and sends no request: every search is the user's click
 * (or Enter key), and two searches are at least DELAI_MS apart.
 */
const CLE_FILE = "palmaresFfta.file";
const CLE_ENVOI = "palmaresFfta.dernierEnvoi";
const DELAI_MS = 10000;

const lire = (cle, defaut) => {
  try {
    const valeur = localStorage.getItem(cle);
    return valeur === null ? defaut : JSON.parse(valeur);
  } catch (erreur) {
    return defaut;
  }
};
const ecrire = (cle, valeur) => {
  try {
    localStorage.setItem(cle, JSON.stringify(valeur));
  } catch (erreur) {
    /* storage unavailable: the queue only lives in this page */
  }
};
const lireFile = () => lire(CLE_FILE, []);
const ecrireFile = (file) => ecrire(CLE_FILE, file);

/* Reads the entries of liste_travail.yaml (format written by palmares_pontoise.py) */
const analyserListe = (contenu) => {
  const file = [];
  const motif = /saison:\s*'?(\d{4})'?\s*\n\s*licence:\s*'?(\d{7}[A-Z])'?\s*\n\s*nom:\s*(.*)$/gm;
  let m = motif.exec(contenu);
  while (m !== null) {
    const nom = m[3].trim().replace(/^'(.*)'$/, "$1").replace(/''/g, "'");
    file.push({ saison: m[1], licence: m[2], nom: nom });
    m = motif.exec(contenu);
  }
  return file;
};

const panneau = document.createElement("div");
panneau.style.cssText =
  "position:fixed;bottom:1em;right:1em;z-index:99999;width:24em;padding:.8em 1em;background:#fff;color:#222;" +
  "border:2px solid #1b5e20;border-radius:6px;font:13px/1.4 sans-serif;box-shadow:0 2px 8px rgba(0,0,0,.3);";
let message = "";

const champ = document.getElementById("CodeLicencie");
const selectSaison = document.getElementById("SaisonAnnee");
const bouton = document.getElementById("sendForm");
const formulaire = bouton ? bouton.form : null;
let minuterie = null;

/* Keeps the submit button disabled until DELAI_MS after the previous search */
const attendreDelai = () => {
  minuterie = null;
  const reste = DELAI_MS - (Date.now() - lire(CLE_ENVOI, 0));
  if (reste > 0) {
    bouton.disabled = true;
    bouton.value = "Valider (" + Math.ceil(reste / 1000) + " s)";
    minuterie = setTimeout(attendreDelai, Math.min(reste, 1000));
    return;
  }
  bouton.disabled = false;
  bouton.value = "Valider";
  bouton.focus();
};

const preparer = () => {
  const file = lireFile();
  if (!file.length) {
    return;
  }
  ["Nom", "Prenom"].forEach((id) => {
    const autre = document.getElementById(id);
    if (autre) {
      autre.value = "";
    }
  });
  champ.value = file[0].licence;
  selectSaison.value = file[0].saison;
  if (minuterie === null) {
    attendreDelai();
  }
};

const ajouter = (parent, balise, contenu) => {
  const el = document.createElement(balise);
  if (contenu) {
    el.textContent = contenu;
  }
  parent.appendChild(el);
  return el;
};

const afficher = () => {
  const file = lireFile();
  panneau.textContent = "";
  ajouter(panneau, "b", "Assistant palmarès FFTA");
  if (message) {
    ajouter(panneau, "div", message).style.margin = ".4em 0";
  }
  if (file.length) {
    const suivant = file[0];
    ajouter(panneau, "div", file.length + " palmarès à consulter.");
    ajouter(panneau, "div", "Suivant : " + suivant.nom + " (" + suivant.licence + "), saison " + suivant.saison);
    ajouter(panneau, "div", "Appuyer sur Entrée (ou Valider) dès que le bouton est actif.").style.color = "#1b5e20";
  } else {
    ajouter(panneau, "div", "Liste vide : charger liste_travail.yaml (python3 palmares_pontoise.py --liste).");
  }
  const actions = ajouter(panneau, "div");
  actions.style.marginTop = ".5em";
  const choix = ajouter(actions, "input");
  choix.type = "file";
  choix.accept = ".yaml,.yml";
  choix.style.display = "none";
  choix.addEventListener("change", () => {
    const fichier = choix.files[0];
    if (!fichier) {
      return;
    }
    fichier.text().then((contenu) => {
      const nouvelle = analyserListe(contenu);
      ecrireFile(nouvelle);
      message = nouvelle.length + " palmarès chargés depuis " + fichier.name + ".";
      preparer();
      afficher();
    });
  });
  const boutons = [
    ["Charger la liste…", () => choix.click()],
    [
      "Passer",
      () => {
        const reste = lireFile();
        const saute = reste.shift();
        ecrireFile(reste);
        message = saute ? "Passé : " + saute.nom + " (" + saute.licence + ") " + saute.saison + "." : "";
        preparer();
        afficher();
      },
    ],
    [
      "Vider",
      () => {
        ecrireFile([]);
        message = "Liste vidée.";
        afficher();
      },
    ],
  ];
  boutons.forEach(([libelle, action]) => {
    const b = ajouter(actions, "button", libelle);
    b.type = "button";
    b.style.marginRight = ".4em";
    b.addEventListener("click", action);
  });
};

if (pageCaptcha(document)) {
  message = "Vérification de sécurité demandée : la valider, patienter quelques minutes, puis reprendre.";
  document.body.appendChild(panneau);
  afficher();
} else if (champ && selectSaison && formulaire) {
  formulaire.addEventListener("submit", (evenement) => {
    if (Date.now() - lire(CLE_ENVOI, 0) < DELAI_MS) {
      evenement.preventDefault();
      return;
    }
    ecrire(CLE_ENVOI, Date.now());
  });
  const resultat = extrairePalmares(document);
  if (resultat.releve) {
    const releve = resultat.releve;
    const file = lireFile();
    const reste = file.filter((x) => !(x.licence === releve.licence && x.saison === releve.saison));
    if (reste.length < file.length) {
      telecharger(document, releve);
      ecrireFile(reste);
      message =
        "Enregistré : " + releve.nom + " (" + releve.licence + "), saison " + releve.saison + ", " +
        releve.lignes.length + " performance(s).";
      if (!reste.length) {
        message += " Liste terminée : lancer python3 palmares_pontoise.py.";
      }
    } else if (file.length) {
      message = "Palmarès affiché hors liste : non enregistré (bookmarklet si besoin).";
    }
  }
  document.body.appendChild(panneau);
  preparer();
  afficher();
}
