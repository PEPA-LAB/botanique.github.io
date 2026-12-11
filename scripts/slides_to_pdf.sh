#!/usr/bin/env bash
# Convertit les .pptx d'un chapitre en PDF allégés pour le site.
#   scripts/slides_to_pdf.sh <dossier_pptx> <chapitre>
#   ex. : scripts/slides_to_pdf.sh "~/.../4_tissus_primaires" 04
# Nécessite LibreOffice (soffice) ; les images sont ramenées à 150 dpi.
# Les fichiers doivent s'appeler COURS_<n°capsule>_....pptx (ex. COURS_3.2_...pptx).
set -euo pipefail
src="$1"; ch="$2"; out="slides/$ch"; tmp="$(mktemp -d)"
mkdir -p "$out"
for f in "$src"/COURS_*.pptx; do
  id=$(basename "$f" | sed -E 's/^COURS_([0-9]+\.[0-9]+).*/\1/')
  [[ "$(basename "$f")" == *-1.pptx ]] && continue   # doublons « -1 »
  soffice --headless --convert-to 'pdf:impress_pdf_Export:{"ReduceImageResolution":{"type":"boolean","value":"true"},"MaxImageResolution":{"type":"long","value":"150"},"Quality":{"type":"long","value":"80"},"ExportNotes":{"type":"boolean","value":"false"}}' --outdir "$tmp" "$f" >/dev/null
  mv "$tmp/$(basename "${f%.pptx}").pdf" "$out/$id.pdf"
  echo "$id → $out/$id.pdf ($(du -h "$out/$id.pdf" | cut -f1))"
done
rm -rf "$tmp"
