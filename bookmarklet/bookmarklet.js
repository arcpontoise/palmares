/*
 * Bookmarklet body: downloads the palmares displayed on the page as
 * LICENCE_SAISON.json (functions from extraire_palmares.js).
 */
const resultat = extrairePalmares(document);
if (resultat.erreur) {
  alert(resultat.erreur);
  return;
}
const releve = resultat.releve;
telecharger(document, releve);
bandeau(
  document,
  releve.nom + " (" + releve.licence + "), saison " + releve.saison + " : " + releve.lignes.length + " performance(s).",
  "#1b5e20",
);
