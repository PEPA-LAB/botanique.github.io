#!/usr/bin/env python3
"""Génère les pages Quarto du site à partir du coffre Obsidian et de chapitres.yml.

    python scripts/build.py --vault vault

À lancer avant « quarto render » (le workflow GitHub le fait automatiquement).
Fichiers générés (à ne pas éditer à la main, ils sont réécrits à chaque fois) :
    notes/*.qmd, chapitres/**, assets/img/*, _sidebar.yml, _chapitres-liste.md
"""
import argparse
import html
import json
import os
import re
import shutil
import unicodedata
from pathlib import Path

import yaml

try:
    from PIL import Image
except ImportError:  # sans Pillow, les images sont copiées telles quelles
    Image = None

ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------- utilitaires
def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()


def pandoc_id(s):
    """Identifiant de titre tel que Pandoc le calcule (accents conservés)."""
    s = re.sub(r"[^\w\s-]", "", s.strip().lower())
    return re.sub(r"\s+", "-", s)


def read_note(path):
    text = path.read_text(encoding="utf-8")
    meta = {}
    m = re.match(r"^---\n(.*?)\n---\n?", text, re.S)
    if m:
        try:
            meta = yaml.safe_load(m.group(1)) or {}
        except yaml.YAMLError:
            meta = {}
        text = text[m.end():]
    return meta, text


def yaml_str(s):
    return json.dumps(s, ensure_ascii=False)


def rel(from_dir, target):
    """Chemin relatif d'un fichier de sortie (dans from_dir) vers target (relatif à la racine)."""
    return os.path.relpath(ROOT / target, ROOT / from_dir).replace(os.sep, "/")


# ------------------------------------------------------------ conversion md
CALLOUTS = {
    "faq": "tip", "question": "tip", "help": "tip", "tip": "tip", "hint": "tip",
    "example": "note", "note": "note", "info": "note", "abstract": "note", "summary": "note",
    "quote": "note", "warning": "warning", "caution": "caution", "attention": "warning",
    "danger": "important", "important": "important", "success": "tip", "check": "tip",
}
DEFAULT_TITLES = {"faq": "Voir la réponse", "example": "Exemple", "question": "Voir la réponse"}


class Converter:
    def __init__(self, vault, notes, images_out):
        self.vault = vault
        self.notes = notes            # stem -> info
        self.images_out = images_out  # dossier de sortie des images
        self.assets = {p.name: p for p in vault.rglob("*") if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp")}
        self.missing = set()
        self.used = set()

    def image(self, name, opts):
        name = name.strip()
        src = self.assets.get(name)
        if not src:
            self.missing.add(name)
            return ""
        webp = Image is not None and src.suffix.lower() in (".png", ".jpg", ".jpeg")
        out = slug(src.stem) + (".webp" if webp else src.suffix.lower())
        if out not in self.used:
            self.images_out.mkdir(parents=True, exist_ok=True)
            if webp:  # images plus légères pour le web (≈ 4 fois moins lourdes)
                im = Image.open(src)
                im.thumbnail((1600, 1600))
                im.save(self.images_out / out, "WEBP", quality=85, method=4)
            else:
                shutil.copy2(src, self.images_out / out)
            self.used.add(out)
        attr = ""
        if opts and re.fullmatch(r"\d+(x\d+)?", opts.strip()):
            attr = "{width=" + opts.strip().split("x")[0] + "px}"
        return f"![](/assets/img/{out}){attr}"

    def link(self, target, alias):
        target, _, section = target.partition("#")
        label = alias or (section if not target else self.notes.get(target.strip(), {}).get("title", target.replace("-", " ")))
        info = self.notes.get(target.strip())
        if not target:
            return label
        if not info:
            return label
        anchor = "#" + pandoc_id(section) if section else ""
        return f"[{label}](/notes/{info['slug']}.qmd{anchor})"

    def inline(self, text):
        text = re.sub(r"!\[\[([^\]|]+?)(?:\|([^\]]*))?\]\]",
                      lambda m: self.image(m.group(1), m.group(2)) if re.search(r"\.(png|jpe?g|gif|svg|webp)$", m.group(1), re.I)
                      else self.link(m.group(1), m.group(2)), text)
        text = re.sub(r"\[\[([^\]|]+?)(?:\|([^\]]*))?\]\]", lambda m: self.link(m.group(1), m.group(2)), text)
        text = re.sub(r"==([^=\n]+)==", r"[\1]{.mark}", text)
        return text

    def callouts(self, text):
        lines, out, i = text.split("\n"), [], 0
        head = re.compile(r"^>\s*\[!(\w+)\]([-+]?)\s*(.*)$")
        while i < len(lines):
            m = head.match(lines[i])
            if not m:
                out.append(lines[i]); i += 1; continue
            kind, fold, title = m.group(1).lower(), m.group(2), m.group(3).strip()
            title = re.sub(r"^[^\w«\"(]+", "", title).strip() or DEFAULT_TITLES.get(kind, "")
            body = []
            i += 1
            while i < len(lines) and lines[i].startswith(">"):
                body.append(re.sub(r"^>\s?", "", lines[i])); i += 1
            attrs = [f".callout-{CALLOUTS.get(kind, 'note')}"]
            if fold:
                attrs.append(f'collapse="{"true" if fold == "-" else "false"}"')
            if title:
                attrs.append(f"title={yaml_str(title)}")
            out += ["", "::: {" + " ".join(attrs) + "}", self.callouts("\n".join(body)), ":::", ""]
        return "\n".join(out)

    @staticmethod
    def blocks(text):
        """Obsidian tolère titres et listes collés au paragraphe précédent ; Pandoc veut une ligne vide."""
        out, prev, fence = [], "", False
        item = re.compile(r"^\s*([-*+]|\d+[.)])\s")
        for line in text.split("\n"):
            if line.lstrip().startswith(("```", "~~~")):
                fence = not fence
            if not fence and prev.strip():
                if re.match(r"^#{1,6}\s", line) or (item.match(line) and not item.match(prev) and not prev.startswith((" ", "\t", ">"))) \
                        or (line.startswith("|") and not prev.startswith("|")) or line.startswith(":::"):
                    out.append("")
            out.append(line)
            prev = line
        return "\n".join(out)

    # Sections des notes Obsidian qui ne sont pas publiées sur le site
    SKIP_SECTIONS = ("Pourquoi c'est important", "Notes qui référencent celle-ci")

    def body(self, text):
        text = re.sub(r"^\s*# .*\n", "", text, count=1)  # le titre H1 est dans l'en-tête
        for name in self.SKIP_SECTIONS:
            text = re.sub(r"^##\s+" + re.escape(name) + r".*?(?=^#{1,2}\s|\Z)", "", text, flags=re.S | re.M)
            # même titre sous forme d'encadré Obsidian : > [!example]- Pourquoi c'est important
            text = re.sub(r"^>\s*\[!\w+\][-+]?\s*" + re.escape(name) + r".*\n(?:>.*(?:\n|\Z))*", "", text, flags=re.M)
        return self.blocks(self.inline(self.callouts(text))).strip() + "\n"


def section(text, name):
    m = re.search(r"^##\s+" + re.escape(name) + r"\s*\n(.*?)(?=^##\s|\Z)", text, re.S | re.M)
    return m.group(1).strip() if m else ""


def md_to_plain_html(s):
    """Rendu minimal (gras, italique, liens Obsidian) pour les cartes mémoire."""
    s = re.sub(r"!\[\[[^\]]+\]\]", "", s)
    s = re.sub(r"\[\[([^\]|]+?)(?:\|([^\]]*))?\]\]", lambda m: m.group(2) or m.group(1).split("#")[0].replace("-", " "), s)
    s = html.escape(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![*\w])\*(?!\s)(.+?)(?<!\s)\*(?!\w)", r"<em>\1</em>", s)
    return "<p>" + "</p><p>".join(p.strip() for p in s.split("\n\n") if p.strip()) + "</p>"


# ------------------------------------------------------------------- build
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--vault", default="vault", help="dossier du coffre Obsidian du cours")
    args = ap.parse_args()
    vault = (ROOT / args.vault).resolve() if not Path(args.vault).is_absolute() else Path(args.vault)
    cfg = yaml.safe_load((ROOT / "chapitres.yml").read_text(encoding="utf-8"))

    for d in ("notes", "chapitres", "assets/img"):
        shutil.rmtree(ROOT / d, ignore_errors=True)
        (ROOT / d).mkdir(parents=True)

    # 1. index des notes
    notes, chapters = {}, []
    for ch in cfg["chapitres"]:
        folder = vault / ch["dossier"]
        ch["notes"], ch["synthese"], ch["bilan"] = [], None, None
        for p in sorted(folder.glob("*.md")) if folder.exists() else []:
            meta, text = read_note(p)
            if p.stem.startswith("synthese-"):
                ch["synthese"] = (meta, text); continue
            if p.stem.startswith("questions-bilan-"):
                ch["bilan"] = (meta, text); continue
            info = {"stem": p.stem, "slug": slug(p.stem), "title": meta.get("title") or p.stem.replace("-", " "),
                    "text": text, "chapter": ch}
            info["definition"] = section(text, "Définition synthétique")
            notes[p.stem] = info
            ch["notes"].append(info)
        chapters.append(ch)

    conv = Converter(vault, notes, ROOT / "assets/img")

    # 2. pages des notes
    for info in notes.values():
        ch = info["chapter"]
        desc = re.sub(r"\s+", " ", re.sub(r"\[\[([^\]|]+?)(?:\|([^\]]*))?\]\]", lambda m: m.group(2) or m.group(1), re.sub(r"!\[\[[^\]]+\]\]", "", info["definition"]))).replace("**", "")
        front = ["---", f"title: {yaml_str(info['title'])}",
                 f"subtitle: {yaml_str('Chapitre ' + str(int(ch['id'])) + ', ' + ch['titre'])}"]
        if desc:
            front.append(f"description: {yaml_str(desc[:300])}")
        front += ["---", ""]
        caps = [c for c in ch.get("capsules", []) if info["stem"] in c.get("notes", [])]
        foot = ""
        if caps:
            foot = "\n\n::: {.lb-seealso}\n**Dans les vidéos :** " + ", ".join(
                f"[{c['id']} {c['titre']}](/chapitres/{ch['id']}/capsule-{slug(c['id'])}.qmd)" for c in caps) + "\n:::\n"
        (ROOT / "notes" / f"{info['slug']}.qmd").write_text("\n".join(front) + conv.body(info["text"]) + foot, encoding="utf-8")

    # 3. pages des chapitres
    sidebar = []
    for ch in chapters:
        cid = ch["id"]
        d = ROOT / "chapitres" / cid
        d.mkdir(parents=True, exist_ok=True)
        here = f"chapitres/{cid}"
        caps = ch.get("capsules", [])
        num = int(cid)
        sub = f"Chapitre {num}"
        contents = [{"href": f"{here}/index.qmd", "text": "Vue d'ensemble"}]

        # capsules
        cap_items = []
        for k, c in enumerate(caps):
            cs = slug(c["id"])
            key = f"{cid}-{c['id']}"
            lines = ["---", f"title: {yaml_str(c['id'] + ' ' + c['titre'])}",
                     f"subtitle: {yaml_str(sub + ', ' + ch['titre'])}", "---", "",
                     f"{{{{< video https://www.youtube.com/embed/{c['youtube']} title={yaml_str(c['titre'])} aspect-ratio=\"16x9\" >}}}}", "",
                     "```{=html}",
                     '<div class="lb-capsule-actions">',
                     f'  <button type="button" class="lb-seen" data-key="{key}" aria-pressed="false">Marquer comme vue</button>']
            if c.get("slides") and (ROOT / c["slides"]).exists():
                lines.append(f'  <a class="lb-link" href="{rel(here, c["slides"])}" download>Télécharger les slides (PDF)</a>')
            lines += ["</div>", "```", ""]
            linked = [notes[n] for n in c.get("notes", []) if n in notes]
            if linked:
                lines += ["## Les notions de cette capsule", ""]
                for n in linked:
                    defi = re.sub(r"\s+", " ", re.sub(r"\[\[([^\]|]+?)(?:\|([^\]]*))?\]\]", lambda m: m.group(2) or m.group(1), re.sub(r"!\[\[[^\]]+\]\]", "", n["definition"])))
                    lines.append(f"[{n['title']}](/notes/{n['slug']}.qmd)\n: {defi or ' '}\n")
            if c.get("slides") and (ROOT / c["slides"]).exists():
                lines += ["## Slides", "", "```{=html}",
                          f'<details class="lb-slides"><summary>Afficher les slides dans la page</summary>'
                          f'<object data="{rel(here, c["slides"])}" type="application/pdf" aria-label="Slides de la capsule {c["id"]}">'
                          f'<p>Votre navigateur n\'affiche pas les PDF ici. <a href="{rel(here, c["slides"])}">Ouvrir les slides</a>.</p></object></details>',
                          "```", ""]
            if c.get("transcription") and (ROOT / c["transcription"]).exists():
                lines += ["## Transcription", "", '::: {.callout-note collapse="true" title="Lire la transcription de la vidéo"}',
                          (ROOT / c["transcription"]).read_text(encoding="utf-8").strip(), ":::", ""]
            (d / f"capsule-{cs}.qmd").write_text("\n".join(lines), encoding="utf-8")
            cap_items.append({"href": f"{here}/capsule-{cs}.qmd", "text": f"{c['id']} {c['titre']}"})
        if cap_items:
            contents.append({"section": "Capsules vidéo", "contents": cap_items})

        if ch["synthese"]:
            (d / "synthese.qmd").write_text(f"---\ntitle: \"Synthèse\"\nsubtitle: {yaml_str(sub + ', ' + ch['titre'])}\n---\n\n" + conv.body(ch["synthese"][1]), encoding="utf-8")
            contents.append({"href": f"{here}/synthese.qmd", "text": "Synthèse"})
        if ch["notes"]:
            contents.append({"section": "Notes", "contents": [{"href": f"notes/{n['slug']}.qmd", "text": n["title"]} for n in ch["notes"]]})
        if ch["bilan"]:
            (d / "questions-bilan.qmd").write_text(f"---\ntitle: \"Questions bilan\"\nsubtitle: {yaml_str(sub + ', ' + ch['titre'])}\n---\n\n"
                                                   "Essayez de répondre de tête avant d'ouvrir chaque réponse.\n\n" + conv.body(ch["bilan"][1]), encoding="utf-8")
            contents.append({"href": f"{here}/questions-bilan.qmd", "text": "Questions bilan"})
        cards = [{"front": n["title"], "back": md_to_plain_html(n["definition"])} for n in ch["notes"] if n["definition"]]
        if cards:
            (d / "cartes.qmd").write_text(
                f"---\ntitle: \"Cartes mémoire\"\nsubtitle: {yaml_str(sub + ', ' + ch['titre'])}\ntoc: false\n---\n\n"
                f"Un terme du chapitre au recto, sa définition au verso. Retournez la carte en cliquant dessus.\n\n"
                "```{=html}\n<div class=\"lb-cards\"><script type=\"application/json\">" + json.dumps(cards, ensure_ascii=False).replace("</", "<\\/")
                + f"</script></div>\n<script src=\"{rel(here, 'assets/quiz/quiz.js')}\"></script>\n```\n", encoding="utf-8")
            contents.append({"href": f"{here}/cartes.qmd", "text": "Cartes mémoire"})
        if ch.get("quiz"):
            ids = ",".join(str(i) for i in ch["quiz"])
            (d / "quiz.qmd").write_text(
                f"---\ntitle: \"Quiz\"\nsubtitle: {yaml_str(sub + ', ' + ch['titre'])}\ntoc: false\n---\n\n"
                "Ces questions viennent des tests Moodle du cours. Votre meilleur score reste enregistré dans ce navigateur.\n\n"
                f"```{{=html}}\n<div class=\"lb-quiz\" data-src=\"{rel(here, 'data/quiz/questions.json')}\" data-ids=\"{ids}\" data-key=\"ch{cid}\">Chargement des questions…</div>\n"
                f"<script src=\"{rel(here, 'assets/quiz/quiz.js')}\"></script>\n```\n", encoding="utf-8")
            contents.append({"href": f"{here}/quiz.qmd", "text": "Quiz"})

        # vue d'ensemble du chapitre
        L = ["---", f"title: {yaml_str(ch['titre'])}", f"subtitle: {yaml_str(sub)}",
             f"description: {yaml_str(ch.get('sous_titre', ''))}", "page-layout: article", "---", "",
             ch.get("sous_titre", ""), ""]
        if ch.get("objectifs"):
            L += ["## À la fin de ce chapitre, vous saurez", ""] + [f"- {o}" for o in ch["objectifs"]] + [""]
        if caps:
            L += ["## Les capsules vidéo", "",
                  f"Suivez-les dans l'ordre. Comptez une dizaine de minutes par vidéo, plus le temps de relire les notes.", "",
                  "```{=html}", f'<p class="lb-progress" data-keys="{",".join(cid + "-" + c["id"] for c in caps)}"></p>', '<ol class="lb-caps">']
            for c in caps:
                L.append(f'<li data-key="{cid}-{c["id"]}"><a href="capsule-{slug(c["id"])}.html">'
                         f'<img src="https://i.ytimg.com/vi/{c["youtube"]}/mqdefault.jpg" alt="" loading="lazy" width="160" height="90">'
                         f'<span class="lb-cap-num">{c["id"]}</span><span class="lb-cap-title">{html.escape(c["titre"])}</span></a></li>')
            L += ["</ol>", "```", ""]
        L += ["## Réviser", "", '::: {.lb-revise}']
        if ch["synthese"]:
            L.append("[Synthèse](synthese.qmd)\n: Le chapitre en quelques pages, à relire après les vidéos.\n")
        if ch["bilan"]:
            L.append("[Questions bilan](questions-bilan.qmd)\n: Des questions ouvertes, avec leur réponse à déplier.\n")
        if cards:
            L.append(f"[Cartes mémoire](cartes.qmd)\n: {len(cards)} termes à connaître, avec leur définition.\n")
        if ch.get("quiz"):
            L.append(f"[Quiz](quiz.qmd)\n: {len(ch['quiz'])} questions corrigées automatiquement.\n")
        L += [":::", ""]
        if ch["notes"]:
            L += ["## Les notes du chapitre", "", "::: {.lb-notes-list}"]
            L += [f"- [{n['title']}](/notes/{n['slug']}.qmd)" for n in ch["notes"]]
            L += [":::", ""]
        (d / "index.qmd").write_text("\n".join(L), encoding="utf-8")
        sidebar.append({"section": f"{num}. {ch['titre']}", "href": f"{here}/index.qmd", "contents": contents})
        ch["n_caps"] = len(caps)

    # 4. sidebar + liste des chapitres pour l'accueil
    (ROOT / "_sidebar.yml").write_text(yaml.safe_dump({"website": {"sidebar": {
        "style": "docked", "search": True, "collapse-level": 1,
        "contents": [{"href": "index.qmd", "text": "Accueil"}, {"href": "methode.qmd", "text": "Comment suivre le cours"}] + sidebar}}},
        allow_unicode=True, sort_keys=False), encoding="utf-8")
    rows = ['```{=html}', '<ol class="lb-chapters">']
    for ch in chapters:
        bits = []
        if ch["n_caps"]:
            bits.append(f"{ch['n_caps']} vidéo" + ("s" if ch["n_caps"] > 1 else ""))
        if ch["notes"]:
            n = len(ch["notes"]); bits.append(f"{n} note" + ("s" if n > 1 else ""))
        if ch.get("quiz"):
            bits.append("quiz")
        status = "" if ch["n_caps"] else '<span class="lb-soon">Vidéos et quiz bientôt en ligne</span>'
        rows.append(f'<li><a href="chapitres/{ch["id"]}/index.html"><span class="lb-ch-num">{int(ch["id"])}</span>'
                    f'<span class="lb-ch-body"><span class="lb-ch-title">{html.escape(ch["titre"])}</span>'
                    f'<span class="lb-ch-sub">{html.escape(ch.get("sous_titre", ""))}</span>'
                    f'<span class="lb-ch-meta">{", ".join(bits)}{status}</span></span></a></li>')
    rows += ["</ol>", "```"]
    (ROOT / "_chapitres-liste.md").write_text("\n".join(rows) + "\n", encoding="utf-8")

    print(f"{len(notes)} notes, {len(chapters)} chapitres, {len(conv.used)} images copiées.")
    if conv.missing:
        print("Images introuvables dans le coffre :", ", ".join(sorted(conv.missing)))


if __name__ == "__main__":
    main()
