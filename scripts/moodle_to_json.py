#!/usr/bin/env python3
"""Convertit un export « Format Moodle XML » en fichiers JSON lisibles par assets/quiz/quiz.js.

Usage :
    python scripts/moodle_to_json.py export_moodle.xml data/quiz

Produit :
    data/quiz/questions.json   toutes les questions, indexées par identifiant Moodle
    data/quiz/img/...          images (fonds de glisser-déposer, illustrations)

Les questions sont ensuite associées aux chapitres dans chapitres.yml (clé `quiz`).
Types gérés : multichoice, multichoiceset, shortanswer, matching, ordering,
ddimageortext, ddmarker, gapselect, combined (sous-questions selectmenu), wordselect.
"""
import base64
import html
import json
import re
import sys
import unicodedata
from pathlib import Path
import xml.etree.ElementTree as ET


def slug(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower() or "x"


def txt(el, path, default=""):
    n = el.find(path)
    return (n.text or "") if n is not None and n.text is not None else default


def clean_html(s):
    s = s or ""
    s = s.replace(" ", " ")
    s = re.sub(r"(<br\s*/?>\s*)+(</p>)", r"\2", s)
    for _ in range(2):
        s = re.sub(r"<p>\s*</p>", "", s)
        s = re.sub(r"<div>\s*<br\s*/?>\s*</div>", "", s)
        s = re.sub(r"(\s*<br\s*/?>)+\s*(?=$|</div>|</p>)", "", s.strip())
    s = re.sub(r' class=""', "", s)
    return s.strip()


def plain(s):
    return html.unescape(re.sub(r"<[^>]+>", "", s or "")).replace(" ", " ").strip()


class Converter:
    def __init__(self, outdir):
        self.out = Path(outdir)
        self.imgdir = self.out / "img"
        self.imgdir.mkdir(parents=True, exist_ok=True)

    def save_files(self, parent, qid):
        """Enregistre les <file> base64 d'un élément ; renvoie {nom: chemin relatif}."""
        m = {}
        for f in parent.findall("file"):
            name = f.get("name")
            data = base64.b64decode(f.text or "")
            stem, _, ext = name.rpartition(".")
            fn = f"{qid}-{slug(stem)}.{ext.lower()}"
            (self.imgdir / fn).write_bytes(data)
            m[name] = f"img/{fn}"
        return m

    def rich(self, el, qid):
        """Texte HTML d'un élément (questiontext, answer, subquestion) avec ses images."""
        if el is None:
            return ""
        files = self.save_files(el, qid)
        s = txt(el, "text")

        def repl(mo):
            raw = html.unescape(mo.group(1)).split("?")[0]
            from urllib.parse import unquote
            name = unquote(raw)
            return f'src="{{IMG}}/{files[name]}"' if name in files else mo.group(0)

        s = re.sub(r'src="@@PLUGINFILE@@/([^"]+)"', repl, s)
        return clean_html(s)

    def convert(self, q, qid, category):
        t = q.get("type")
        d = {
            "id": qid,
            "type": t,
            "category": category,
            "name": txt(q, "name/text"),
            "text": self.rich(q.find("questiontext"), qid),
            "feedback": clean_html(txt(q, "generalfeedback/text")),
        }
        fn = getattr(self, "q_" + t, None)
        if fn is None:
            d["unsupported"] = True
        else:
            fn(q, d)
        return d

    # --- types -------------------------------------------------------------
    def _answers(self, q, d):
        return [
            {"html": self.rich(a, d["id"]), "fraction": float(a.get("fraction", 0)),
             "feedback": clean_html(txt(a, "feedback/text"))}
            for a in q.findall("answer")
        ]

    def q_multichoice(self, q, d):
        d["answers"] = self._answers(q, d)
        single = txt(q, "single", "true").strip().lower() in ("true", "1")
        d["multiple"] = not single
        d["shuffle"] = txt(q, "shuffleanswers", "true").strip().lower() in ("true", "1", "")

    def q_multichoiceset(self, q, d):
        d["answers"] = self._answers(q, d)
        d["multiple"] = True
        d["allOrNothing"] = True
        d["type"] = "multichoice"
        d["shuffle"] = True

    def q_shortanswer(self, q, d):
        d["answers"] = [{"text": txt(a, "text").strip(), "fraction": float(a.get("fraction", 0))}
                        for a in q.findall("answer")]
        d["caseSensitive"] = txt(q, "usecase", "0").strip() == "1"

    def q_matching(self, q, d):
        pairs = []
        for s in q.findall("subquestion"):
            pairs.append({"html": self.rich(s, d["id"]), "answer": txt(s, "answer/text").strip()})
        d["pairs"] = [p for p in pairs if p["html"]]
        d["choices"] = sorted({p["answer"] for p in pairs})

    def q_ordering(self, q, d):
        ans = sorted(q.findall("answer"), key=lambda a: float(a.get("fraction", 0)))
        d["items"] = [plain(txt(a, "text")) for a in ans]
        d["layout"] = txt(q, "layouttype", "VERTICAL").strip().lower()

    def _bg(self, q, d):
        files = self.save_files(q, d["id"])
        d["background"] = next(iter(files.values()), None)

    def q_ddimageortext(self, q, d):
        self._bg(q, d)
        drags = []
        for g in q.findall("drag"):
            item = {"no": int(txt(g, "no")), "text": plain(txt(g, "text")),
                    "group": int(txt(g, "draggroup", "1") or 1),
                    "infinite": g.find("infinite") is not None}
            f = self.save_files(g, f'{d["id"]}-drag{item["no"]}')
            if f:
                item["image"] = next(iter(f.values()))
            drags.append(item)
        d["drags"] = drags
        d["drops"] = [{"no": int(txt(p, "no")), "choice": int(txt(p, "choice")),
                       "x": int(float(txt(p, "xleft"))), "y": int(float(txt(p, "ytop")))}
                      for p in q.findall("drop")]

    def q_ddmarker(self, q, d):
        self._bg(q, d)
        d["drags"] = [{"no": int(txt(g, "no")), "text": plain(txt(g, "text")),
                       "count": int(txt(g, "noofdrags", "1") or 1)} for g in q.findall("drag")]
        zones = []
        for p in q.findall("drop"):
            shape = txt(p, "shape").strip()
            coords = txt(p, "coords").replace(" ", "")
            z = {"shape": shape, "choice": int(txt(p, "choice"))}
            if shape == "rectangle":
                (x, y), (w, h) = [list(map(float, c.split(","))) for c in coords.split(";")]
                z.update(x=x, y=y, w=w, h=h)
            elif shape == "circle":
                (x, y), r = coords.split(";")[0].split(","), coords.split(";")[1]
                z.update(x=float(x), y=float(y), r=float(r))
            else:  # polygon
                z["points"] = [list(map(float, c.split(","))) for c in coords.split(";") if c]
            zones.append(z)
        d["zones"] = zones

    def q_gapselect(self, q, d):
        d["options"] = [{"text": plain(txt(o, "text")), "group": int(txt(o, "group", "1") or 1)}
                        for o in q.findall("selectoption")]

    def q_combined(self, q, d):
        subs = {}
        for s in q.findall("subquestions/question"):
            key = txt(s, "name/text").strip()
            st = s.get("type")
            if st == "gapselect":
                subs[key] = {"type": "select",
                             "options": [plain(txt(o, "text")) for o in s.findall("selectoption")]}
            elif st in ("multichoice", "multichoiceset", "multiresponse"):
                subs[key] = {"type": "check", "answers": [
                    {"html": self.rich(a, d["id"]), "fraction": float(a.get("fraction", 0))}
                    for a in s.findall("answer")]}
            else:
                subs[key] = {"type": "unsupported", "qtype": st}
        d["subs"] = subs
        if any(s["type"] == "unsupported" for s in subs.values()):
            d["unsupported"] = True

    def q_wordselect(self, q, d):
        d["intro"] = clean_html(txt(q, "introduction"))
        d["delims"] = txt(q, "delimitchars", "[]").strip() or "[]"


def main(src, outdir):
    parser = ET.XMLParser(target=ET.TreeBuilder(insert_comments=True))
    root = ET.parse(src, parser).getroot()
    conv = Converter(outdir)
    questions, category, pending_id = {}, "", None
    for node in root:
        if node.tag is ET.Comment:
            m = re.search(r"question:\s*(\d+)", node.text or "")
            pending_id = m.group(1) if m else None
            continue
        if node.get("type") == "category":
            category = txt(node, "category/text").replace("$course$/top/", "")
            continue
        qid = pending_id or slug(txt(node, "name/text"))
        questions[qid] = conv.convert(node, qid, category)
        pending_id = None
    out = Path(outdir) / "questions.json"
    out.write_text(json.dumps(questions, ensure_ascii=False, indent=1))
    n_uns = sum(1 for q in questions.values() if q.get("unsupported"))
    print(f"{len(questions)} questions → {out} ({n_uns} non prises en charge)")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "data/quiz")
