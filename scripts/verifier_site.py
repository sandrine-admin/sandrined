#!/usr/bin/env python3
"""
Vérification qualité des pages du site sandrinede.com.

Contrôles bloquants (le pipeline échoue s'il y en a un) :
  1. Les ancres internes (#id) pointent vers un id qui existe dans la page
  2. Les fichiers locaux liés (href / src) existent dans le dépôt
  3. Aucun id n'est utilisé deux fois dans une même page
  4. Chaque image a un attribut alt (accessibilité)
  5. Chaque lien externe ouvert dans un nouvel onglet a rel="noopener" (sécurité)
  6. Les balises structurantes sont bien fermées (section, article, ul, ol, pre…)

Usage : python3 scripts/verifier_site.py index.html documentation.html …
Sans argument, vérifie tous les fichiers .html à la racine du dépôt.
"""
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse, unquote

RACINE = Path(__file__).resolve().parent.parent
A_FERMER = {"section", "article", "details", "ul", "ol", "pre", "dl", "table", "nav", "aside", "main", "header", "footer"}


class Analyse(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids = {}          # id -> numéro de ligne de la 1re apparition
        self.doublons = []     # (id, ligne)
        self.liens = []        # (attribut, valeur, ligne)
        self.sans_alt = []     # ligne
        self.blank_sans_noopener = []  # (href, ligne)
        self.pile = []         # balises structurantes ouvertes
        self.erreurs_structure = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        ligne = self.getpos()[0]
        if "id" in a and a["id"]:
            if a["id"] in self.ids:
                self.doublons.append((a["id"], ligne))
            else:
                self.ids[a["id"]] = ligne
        for attr in ("href", "src"):
            if a.get(attr):
                self.liens.append((attr, a[attr].strip(), ligne))
        if tag == "img" and "alt" not in a:
            self.sans_alt.append(ligne)
        if tag == "a" and a.get("target") == "_blank":
            rel = (a.get("rel") or "").split()
            if "noopener" not in rel and "noreferrer" not in rel:
                self.blank_sans_noopener.append((a.get("href", ""), ligne))
        if tag in A_FERMER:
            self.pile.append((tag, ligne))

    def handle_endtag(self, tag):
        if tag not in A_FERMER:
            return
        if self.pile and self.pile[-1][0] == tag:
            self.pile.pop()
        else:
            ouvert = self.pile[-1] if self.pile else ("rien", 0)
            self.erreurs_structure.append(
                f"ligne {self.getpos()[0]} : </{tag}> ferme <{ouvert[0]}> ouvert ligne {ouvert[1]}")


def verifier(fichier: Path):
    erreurs = []
    p = Analyse()
    p.feed(fichier.read_text(encoding="utf-8"))
    p.close()

    for ident, ligne in p.doublons:
        erreurs.append(f"ligne {ligne} : id en double « {ident} »")

    for attr, valeur, ligne in p.liens:
        url = urlparse(valeur)
        if url.scheme in ("http", "https", "mailto", "tel", "data", "javascript") or valeur.startswith("//"):
            continue
        if valeur.startswith("#"):
            cible = unquote(valeur[1:])
            if cible and cible not in p.ids:
                erreurs.append(f"ligne {ligne} : ancre introuvable {valeur}")
            continue
        chemin = unquote(url.path)
        if not chemin:
            continue
        local = (RACINE / chemin.lstrip("/")) if chemin.startswith("/") else (fichier.parent / chemin)
        if local.is_dir():
            local = local / "index.html"
        if not local.exists():
            erreurs.append(f"ligne {ligne} : fichier introuvable {attr}=\"{valeur}\"")
        elif url.fragment and local.suffix == ".html":
            autre = Analyse()
            autre.feed(local.read_text(encoding="utf-8"))
            if unquote(url.fragment) not in autre.ids:
                erreurs.append(f"ligne {ligne} : ancre introuvable dans {chemin} : #{url.fragment}")

    for ligne in p.sans_alt:
        erreurs.append(f"ligne {ligne} : image sans attribut alt")
    for href, ligne in p.blank_sans_noopener:
        erreurs.append(f"ligne {ligne} : lien target=\"_blank\" sans rel=\"noopener\" ({href})")
    erreurs.extend(p.erreurs_structure)
    for tag, ligne in p.pile:
        erreurs.append(f"ligne {ligne} : <{tag}> jamais fermé")
    return erreurs


def main():
    fichiers = [Path(f) for f in sys.argv[1:]] or sorted(RACINE.glob("*.html"))
    total = 0
    for f in fichiers:
        erreurs = verifier(f)
        total += len(erreurs)
        etat = "OK" if not erreurs else f"{len(erreurs)} problème(s)"
        print(f"== {f.name} : {etat}")
        for e in erreurs:
            print(f"   - {e}")
    print(f"\nTotal : {total} problème(s) sur {len(fichiers)} page(s)")
    sys.exit(1 if total else 0)


if __name__ == "__main__":
    main()
