"""
Builds role-partenaire.pdf from role-partenaire.md.

    cd cosomis/docs/role-partenaire && ../../venv/bin/python build.py

1. renders the Graphviz diagrams (diagrams/*.dot -> images/schema-*.png),
2. converts the markdown to a styled HTML page,
3. prints it to PDF with headless Google Chrome.

Needs: `dot` (Graphviz), Google Chrome / Chromium, the `markdown` package
(already in the project's virtualenv). The markdown file is the source to
edit; the HTML and the PDF are regenerated.
"""

import pathlib
import shutil
import subprocess
import sys

import markdown

HERE = pathlib.Path(__file__).resolve().parent
SOURCE = HERE / "role-partenaire.md"
HTML = HERE / "role-partenaire.html"
PDF = HERE / "role-partenaire.pdf"

CSS = """
@page { size: A4; margin: 16mm 14mm 18mm 14mm; }
body { font-family: "Source Sans Pro", "Helvetica Neue", Arial, sans-serif; color: #1f2933;
       font-size: 11pt; line-height: 1.45; }
h1 { color: #007a2f; font-size: 22pt; margin: 0 0 4pt; }
h2 { color: #007a2f; font-size: 15pt; border-bottom: 2px solid #d1ecdc; padding-bottom: 3pt;
     margin-top: 18pt; page-break-after: avoid; }
h3 { font-size: 12.5pt; margin-top: 14pt; page-break-after: avoid; }
p, li { orphans: 3; widows: 3; }
img { display: block; max-width: 100%; max-height: 120mm; margin: 8pt auto; border: 1px solid #e5e7eb;
      border-radius: 4px; page-break-inside: avoid; }
img[src*="schema-"] { border: none; max-height: 150mm; }
blockquote { background: #fff7e6; border-left: 4px solid #b45309; margin: 10pt 0; padding: 6pt 10pt; }
blockquote p { margin: 0; }
table { border-collapse: collapse; width: 100%; font-size: 9.5pt; margin: 8pt 0; page-break-inside: avoid; }
th, td { border: 1px solid #d1d5db; padding: 4pt 6pt; vertical-align: top; }
th { background: #e8f5ec; text-align: left; }
td:not(:first-child) { text-align: center; }
hr { border: none; border-top: 1px solid #e5e7eb; margin: 14pt 0; }
em { color: #4b5563; }
"""


def render_diagrams():
    if not shutil.which("dot"):
        print("Graphviz (dot) not found: keeping the existing diagram images.")
        return
    for source in sorted((HERE / "diagrams").glob("*.dot")):
        target = HERE / "images" / f"schema-{source.stem}.png"
        subprocess.run(["dot", "-Tpng", "-Gdpi=150", str(source), "-o", str(target)], check=True)


def render_html():
    body = markdown.markdown(SOURCE.read_text(encoding="utf-8"), extensions=["tables", "sane_lists"])
    HTML.write_text(
        f'<!doctype html><html lang="fr"><head><meta charset="utf-8">'
        f"<title>L'espace partenaire de la plateforme</title><style>{CSS}</style></head>"
        f"<body>{body}</body></html>",
        encoding="utf-8",
    )


def render_pdf():
    chrome = next((shutil.which(name) for name in
                   ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser") if shutil.which(name)),
                  None)
    if chrome is None:
        sys.exit("Google Chrome / Chromium not found: open role-partenaire.html and print it to PDF.")
    subprocess.run([chrome, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    f"--print-to-pdf={PDF}", HTML.as_uri()], check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    render_diagrams()
    render_html()
    render_pdf()
    print(f"OK: {PDF.relative_to(HERE.parent.parent)}")
