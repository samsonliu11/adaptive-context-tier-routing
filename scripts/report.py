"""Fill report/src/report.*.md and the README from report/numbers.json and typeset the reports.

Usage: report.py [--no-pdf]. Needs markdown-it-py, and XeLaTeX for the PDFs.
Stops if a name is unknown, or if the languages do not cite the same numbers, tables, figures and sections.
"""
import json
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LANGS = {"en": None, "zh-CN": "Songti SC", "zh-TW": "Songti TC"}
data = json.loads((ROOT / "report/numbers.json").read_text())
NAME = re.compile(r"\{\{(.+?)\}\}")


def references():
    text = (ROOT / "references/references.md").read_text()
    items = [x.replace("](../", "](../") for x in text.splitlines() if re.match(r"\d+\. ", x)]
    assert [int(x.split(".")[0]) for x in items] == list(range(1, len(items) + 1))
    return "\n".join(items)


def fill(text):
    def value(m):
        kind, _, key = m[1].partition(":")
        if m[1] == "references":
            return references()
        if kind == "rows" and (key in data["tables"] or "--draft" not in sys.argv):
            return "\n".join(data["tables"][key])
        if kind == "cells":
            table, _, row = key.partition(".")
            return " | ".join(data["tables"][table][row])
        if "--draft" in sys.argv and m[1] not in data["numbers"]:
            return "TODO"
        return data["numbers"][m[1]]["text"]
    return NAME.sub(value, text)


def shape(text):
    """What must agree between the languages."""
    plain = re.sub(r"```.*?```", "", text, flags=re.S)
    body = NAME.sub(" ", plain.split("\n", 6)[-1])
    literal = Counter(re.findall(r"(?<![\w.#/`-])\$?\d+(?:,\d{3})*(?:\.\d+)?%?(?![\w/`-])", re.sub(r"\]\([^)]*\)|`[^`]*`|\d+ 年 \d+ 月 \d+ 日|\d+ (?:March|December) \d+", " ", body)))
    return dict(names=Counter(NAME.findall(text)), images=re.findall(r"!\[.*?\]\((.*?)\)", text), sections=len(re.findall(r"^## ", text, re.M)), subsections=len(re.findall(r"^### ", text, re.M)),
                code=re.findall(r"```math\n(.*?)```", text, re.S), rows=len(re.findall(r"^\|", text, re.M)), cited=Counter(re.findall(r"\[(\d+(?:[–, ]+\d+)*)\](?!\()", text)), literal=literal)


SPECIAL = {"\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "$": r"\$", "&": r"\&", "#": r"\#", "%": r"\%", "_": r"\_", "^": r"\^{}", "~": r"\~{}"}
def tex(s): return "".join(SPECIAL.get(c, c) for c in s)


def inline(token):
    out = []
    for t in token.children or []:
        if t.type == "text":
            out.append(tex(t.content))
        elif t.type == "code_inline":
            out.append(r"{\codefont " + re.sub(r"(?<=[/_.\-])(?=\w)|(?<=\b[0-9a-f]{20})(?=[0-9a-f]{20}\b)", r"\\allowbreak{}", tex(t.content)) + "}")
        elif t.type in ("softbreak", "hardbreak"):
            out.append("\n")
        elif t.type == "link_open":
            url = t.attrGet("href")
            out.append(r"\href{" + url.replace("%", r"\%").replace("#", r"\#") + "}{" if url.startswith("http") else "{")
        elif t.type == "html_inline":
            out.append({"<sub>": r"\textsubscript{", "</sub>": "}"}[t.content])
        else:
            out.append({"strong_open": r"\textbf{", "em_open": r"\emph{", "strong_close": "}", "em_close": "}", "link_close": "}"}.get(t.type, ""))
    return "".join(out)


def width(s):
    return sum(2 if ord(c) > 0x2E80 else 1 for c in s)


def table(tokens):
    grid, align = [], []
    for t in tokens:
        if t.type == "tr_open":
            grid.append([])
        elif t.type in ("th_open", "td_open") and len(grid) == 1:
            align.append("right" in (t.attrGet("style") or ""))
        elif t.type == "inline":
            grid[-1].append((inline(t), re.sub(r"[*`]", "", t.content)))
    n = len(align)
    word = lambda s: max((width(w) if ord(w[0]) < 0x2E80 else 4 for w in s.split()), default=1)
    whole = [max(width(r[c][1]) for r in grid) for c in range(n)]
    body = [max((width(r[c][1]) for r in grid[1:]), default=1) for c in range(n)]
    least = [max(word(r[c][1]) for r in grid) for c in range(n)]
    want = [max(least[c], body[c], min(whole[c], 14)) + 2.2 for c in range(n)]
    size, room = next(((s, w) for s, w in ((r"\small", 98), (r"\footnotesize", 110), (r"\scriptsize", 126)) if sum(want) <= w), (r"\scriptsize", 126))
    if sum(want) > room:  # wrap the widest text columns
        for _ in range(400):
            c = max(range(n), key=lambda c: want[c] - least[c] - 2.2)
            if sum(want) <= room or want[c] <= least[c] + 2.2:
                break
            want[c] -= 1
    scale = min(1.0, .985 / (sum(want) / room))
    cols = "".join(rf">{{\{'raggedleft' if align[c] else 'raggedright'}\arraybackslash}}p{{\dimexpr{scale * want[c] / room:.4f}\linewidth-2\tabcolsep\relax}}" for c in range(n))
    lines = [" & ".join(x for x, _ in r) + r" \\" for r in grid]
    return rf"{{{size}\setlength{{\tabcolsep}}{{4pt}}\noindent\begin{{tabular}}{{@{{}}{cols}@{{}}}}" + "\n\\toprule\n" + lines[0] + "\n\\midrule\n" + "\n".join(lines[1:]) + "\n\\bottomrule\n\\end{tabular}\\par}\\medskip\n"


def latex(text, font):
    from markdown_it import MarkdownIt
    tokens = MarkdownIt("commonmark").enable("table").parse(text)
    out, i, title = [], 0, ""
    while i < len(tokens):
        t = tokens[i]
        if t.type == "heading_open":
            body = inline(tokens[i + 1])
            if t.tag == "h1":
                title = body
                out.append(rf"{{\LARGE\bfseries {body}\par}}\bigskip")
            else:
                out.append((r"\section*{" if t.tag == "h2" else r"\subsection*{") + body + "}" + rf"\addcontentsline{{toc}}{{{'section' if t.tag == 'h2' else 'subsection'}}}{{{body}}}")
            i += 3
            continue
        if t.type == "paragraph_open":
            kids = tokens[i + 1].children
            if len(kids) == 1 and kids[0].type == "image":
                out.append(rf"\begin{{center}}\includegraphics[width=.97\linewidth]{{{(ROOT / 'report' / kids[0].attrGet('src')).resolve()}}}\end{{center}}\nopagebreak")
            elif re.match(r"\*(Table|Figure|表|图|圖) ?\d", tokens[i + 1].content):
                table_next = not re.match(r"\*(Figure|图|圖)", tokens[i + 1].content)
                out.append(r"{\small " + inline(tokens[i + 1]) + r"\par}" + (r"\nopagebreak\smallskip" if table_next else r"\medskip"))
            else:
                hidden = t.hidden
                out.append(inline(tokens[i + 1]) + ("" if hidden else "\n"))
            i += 3
            continue
        if t.type == "table_open":
            j = next(k for k in range(i, len(tokens)) if tokens[k].type == "table_close")
            out.append(table(tokens[i:j]))
            i = j + 1
            continue
        if t.type == "fence":
            if t.info == "math":
                out.append("\\[\n" + t.content.strip() + "\n\\]")
            else:
                out.append("{\\scriptsize\n\\begin{verbatim}\n" + t.content + "\\end{verbatim}}")
        else:
            out.append({"bullet_list_open": r"\begin{itemize}", "bullet_list_close": r"\end{itemize}", "ordered_list_open": r"\begin{enumerate}", "ordered_list_close": r"\end{enumerate}", "list_item_open": r"\item "}.get(t.type, ""))
        i += 1
    cjk = "" if not font else rf"\usepackage{{xeCJK}}\setCJKmainfont[BoldFont={{{font} Bold}},ItalicFont={{{font}}}]{{{font}}}\setCJKsansfont{{{font}}}\setCJKmonofont{{{font}}}"
    return rf"""\documentclass[10pt,a4paper]{{article}}
\usepackage[margin=2.3cm]{{geometry}}
\usepackage{{amsmath,graphicx,booktabs,array,enumitem,fancyhdr,fontspec}}
\setmainfont{{Times New Roman}}\newfontfamily\codefont[Scale=.84]{{Menlo}}\setmonofont[Scale=.84]{{Menlo}}
{cjk}
\usepackage{{xcolor}}\definecolor{{link}}{{HTML}}{{1F5FAD}}\usepackage[colorlinks,urlcolor=link,linkcolor=black,pdftitle={{{title}}},pdfauthor={{Samson Liu}}]{{hyperref}}
\setlength{{\parindent}}{{0pt}}\setlength{{\parskip}}{{4.8pt plus 1pt}}\setlist{{itemsep=1pt,parsep=0pt,topsep=2pt,leftmargin=1.5em}}
\emergencystretch=6em \pagestyle{{fancy}}\fancyhf{{}}\renewcommand{{\headrulewidth}}{{0pt}}\cfoot{{\thepage}}
\begin{{document}}
""" + "\n".join(out) + "\n\\end{document}\n"


def main():
    sources = {k: (ROOT / f"report/src/report.{k}.md").read_text() for k in LANGS if (ROOT / f"report/src/report.{k}.md").exists()}
    want, bad = shape(sources["en"]), False
    for k, s in sources.items():
        for part, v in shape(s).items():
            if v != want[part]:
                bad = True
                more = (v - want[part], want[part] - v) if isinstance(v, Counter) else (v, want[part])
                print(f"{k}: {part} differs from en: only here {more[0]}, only in en {more[1]}")
    if bad:
        sys.exit("the languages disagree")
    for k, s in sources.items():
        text = fill(s)
        assert "{{" not in text
        (ROOT / f"report/report.{k}.md").write_text(text)
        if "--no-pdf" in sys.argv:
            continue
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "r.tex").write_text(latex(text, LANGS[k]))
            for _ in range(2):
                r = subprocess.run(["xelatex", "-interaction=nonstopmode", "-halt-on-error", "r.tex"], cwd=tmp, capture_output=True, text=True, errors="replace")
                if r.returncode:
                    sys.exit(f"{k}: " + r.stdout[-1800:])
            log = (Path(tmp) / "r.log").read_text(errors="replace")
            missing = set(re.findall(r"Missing character: There is no (.) ", log))
            wide = [float(x) for x in re.findall(r"Overfull \\hbox \(([\d.]+)pt", log)]
            (ROOT / f"report/report.{k}.pdf").write_bytes((Path(tmp) / "r.pdf").read_bytes())
            pages = re.search(r"Output written on r\.pdf \((\d+ pages?)", r.stdout)[1]
            print(f"{k}: {pages}, missing glyphs {sorted(missing) or 'none'}, lines too wide by more than 3pt: {sum(x > 3 for x in wide)}")
    (ROOT / "README.md").write_text(fill((ROOT / "report/src/readme.template.md").read_text()))
    print(f"{len(want['names'])} names, {sum(want['names'].values())} uses, the same in {', '.join(sources)}")


main()
