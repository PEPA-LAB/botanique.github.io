# LBIR1151 — Biologie végétale, le site du cours

Site statique (Quarto) qui publie le cours LBIR1151 en accès libre : capsules vidéo YouTube, slides, notes Obsidian, questions bilan, cartes mémoire et quiz Moodle convertis. Hébergement gratuit sur GitHub Pages.

## Comment le contenu est organisé

| Dossier / fichier | Contenu | Qui l'édite |
|---|---|---|
| `vault/` | Les notes Obsidian du cours (`01-Introduction/`, `02-Regne_Vegetal/`… et `assets/` pour les images) | Vous, dans Obsidian |
| `chapitres.yml` | Le plan du cours : titres, vidéos YouTube, slides, notes liées à chaque vidéo, questions du quiz | Vous |
| `transcriptions/<chapitre>/<capsule>.md` | Transcriptions des vidéos | Vous |
| `slides/<chapitre>/<capsule>.pdf` | Slides exportées en PDF (`scripts/slides_to_pdf.sh`) | Script |
| `data/quiz/` | Questions Moodle converties (`scripts/moodle_to_json.py`) | Script |
| `index.qmd`, `methode.qmd`, `licence.qmd` | Pages fixes | Vous |
| `assets/` | Style, moteur de quiz, suivi de progression | Rarement |
| `notes/`, `chapitres/`, `_sidebar.yml` | **Générés** par `scripts/build.py` à chaque publication, ne pas éditer | Script |

## Ajouter un chapitre complet (vidéos, slides, quiz)

1. **Vidéos** : dans `chapitres.yml`, ajoutez un bloc `capsules` au chapitre (copiez celui du chapitre 04). L'identifiant YouTube est ce qui suit `v=` dans l'adresse.
2. **Transcriptions** : déposez les `.txt` dans `transcriptions/<chapitre>/` en les renommant `<capsule>.md` (ex. `5.1.md`).
3. **Slides** : `scripts/slides_to_pdf.sh "<dossier des pptx>" 06`.
4. **Quiz** : listez les identifiants Moodle des questions sous `quiz:`. Pour les retrouver : `python -c "import json; [print(k, q['category'], q['name']) for k, q in json.load(open('data/quiz/questions.json')).items()]"`.
5. Publiez (voir plus bas).

Après un nouvel export Moodle (format **Moodle XML**) : `python scripts/moodle_to_json.py export.xml data/quiz`.

## Voir le site sur son ordinateur

Il faut [Quarto](https://quarto.org/docs/get-started/) et Python avec `pyyaml` et `pillow` (`pip install pyyaml pillow`).

```bash
python scripts/build.py --vault vault
quarto preview
```

## Publier sur GitHub Pages (première fois)

1. Créez un compte sur <https://github.com> puis un dépôt **public** nommé `lbir1151` (sans README).
2. Installez [GitHub Desktop](https://desktop.github.com), choisissez *File > Add local repository* et pointez ce dossier, puis *Publish repository*.
3. Sur github.com, dans le dépôt : *Settings > Pages > Build and deployment > Source* : **GitHub Actions**.
4. Dans `_quarto.yml`, remplacez `VOTRE-COMPTE` par votre nom d'utilisateur GitHub.

Ensuite, chaque *Commit* + *Push* dans GitHub Desktop reconstruit et republie le site en 2 à 3 minutes (onglet *Actions* du dépôt pour suivre). Adresse : `https://<votre-compte>.github.io/lbir1151/`.

## Garder les notes Obsidian synchronisées

Le plus simple : faites de `vault/` le dossier du cours dans votre coffre. Par exemple, déplacez ce dépôt à côté du coffre et remplacez `vault/` par un lien vers `LAGROsse_vault_working 2/LBIR1151` — ou, à l'inverse, ouvrez `vault/` comme dossier dans Obsidian. Les notes que vous modifiez sont alors celles qui sont publiées au prochain *Push*.

## Identité visuelle

Le site suit la charte graphique UCLouvain (01/2026) : fond blanc, typographie Montserrat, bleu nuit `#00214e` pour les titres et le pied de page, couleur de la Faculté des bioingénieurs (`#008193`, Pantone 7712) pour les liens et boutons, cyan `#5db3e6` et bleu gris `#9cb7d4` en appoint. Les couleurs sont réglées en tête de `assets/style.scss`.

Le logo officiel n'est pas inclus : téléchargez-le depuis la charte, déposez-le dans `assets/` et activez la ligne `logo:` dans `_quarto.yml`.

## Ce que fait le site

- **Progression** : bouton « Marquer comme vue » sous chaque vidéo, meilleur score du quiz. Stocké dans le navigateur de l'étudiant (`localStorage`), rien n'est envoyé.
- **Quiz** : QCM (une ou plusieurs réponses), réponse courte (jokers `*` Moodle, tolérance aux accents), appariement, mise en ordre, glisser-déposer sur image (texte et marqueurs), menus déroulants dans le texte, sélection de mots. Corrigé après chaque question, puis possibilité de refaire uniquement les questions ratées.
- **Cartes mémoire** : générées à partir de la section « Définition synthétique » de chaque note.
- **Liens Obsidian** : `[[Note]]`, `[[Note|alias]]`, `[[Note#Section]]`, images `![[image.png]]`, blocs `> [!FAQ]-` dépliables, surlignage `==texte==`.
