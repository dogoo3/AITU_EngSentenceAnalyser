
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
LaTeX PDF Creator
-----------------
- Reads a base LaTeX file (e.g., example.tex).
- Provides helper functions to add \rubyboth{} entries and corresponding Korean translations.
- Injects the generated content into the document body of the base .tex file.
- Optionally compiles the .tex to PDF if LaTeX tools are installed.
"""

import re
import shutil
import subprocess
from pathlib import Path
from typing import Optional, List

class LaTeXBuilder:
    """
    Builder that accumulates LaTeX code for sentences made of \rubyboth{...}{...}{...}
    followed by a translated (Korean) line.
    """
    def __init__(self):
        self.lines: List[str] = []
        self._sentence_open = False  # whether we've started a sentence (for \noindent)

    def add_rubyboth(self, sentence: str, up: str, down: str):
        """
        Insert a \rubyboth triple. When a new sentence starts, prefix with \noindent.
        After each \rubyboth, add a space so the next word continues naturally.
        """
        # Start a new sentence with \noindent when not open
        if not self._sentence_open:
            self.lines.append(r"\noindent " + self._rubyboth(sentence, up, down))
            self._sentence_open = True
        else:
            self.lines[-1] += " " + self._rubyboth(sentence, up, down)

    def add_standard_sentence(self, sentence_translate: str):
        """
        Close the current English sentence, leave a blank line, then add the Korean translation.
        Also leave a trailing blank line to separate from the next sentence.
        """
        if self._sentence_open:
            # Finish the current line (already in lines[-1])
            self.lines.append("")  # blank line
            self.lines.append(sentence_translate.strip())
            self.lines.append("")  # trailing blank line after translation
            self._sentence_open = False
        else:
            # If no English sentence was started, still add the translation neatly.
            self.lines.append(sentence_translate.strip())
            self.lines.append("")

    @staticmethod
    def _rubyboth(a: str, b: str, c: str) -> str:
        return r"\rubyboth{" + LaTeXBuilder._escape(a) + "}{" + LaTeXBuilder._escape(b) + "}{" + LaTeXBuilder._escape(c) + "}"

    @staticmethod
    def _escape(text: str) -> str:
        # Minimal LaTeX escaping for common characters
        repl = {
            "\\": r"\textbackslash{}",
            "&": r"\&",
            "%": r"\%",
            "$": r"\$",
            "#": r"\#",
            "_": r"\_",
            "{": r"\{",
            "}": r"\}",
            "~": r"\textasciitilde{}",
            "^": r"\textasciicircum{}",
        }
        out = []
        for ch in text:
            out.append(repl.get(ch, ch))
        return "".join(out)

    def build(self) -> str:
        """Return the accumulated LaTeX body as a single string with newlines."""
        # Remove trailing blank lines
        while self.lines and self.lines[-1] == "":
            self.lines.pop()
        return "\n".join(self.lines) + "\n"

def inject_into_document(base_tex_path: Path, generated_body: str, out_tex_path: Optional[Path] = None) -> Path:
    """
    Read base_tex_path, replace content between \begin{document} ... \end{document} with generated_body,
    and write to out_tex_path (or alongside base with suffix _out.tex if None).
    """
    base_tex = Path(base_tex_path).read_text(encoding="utf-8")
    pattern = re.compile(r"(\\begin\{document\})(.*?)(\\end\{document\})", re.DOTALL)
    m = pattern.search(base_tex)
    if not m:
        raise ValueError("Could not find \\begin{document} ... \\end{document} block in the base .tex")

    new_tex = base_tex[:m.start(2)] + "\n" + generated_body + "\n" + base_tex[m.end(2):]
    if out_tex_path is None:
        out_tex_path = base_tex_path.with_name(base_tex_path.stem + "_out.tex")
    Path(out_tex_path).write_text(new_tex, encoding="utf-8")
    return out_tex_path

def compile_pdf(tex_path: Path, engine: Optional[str] = None, runs: int = 2, cwd: Optional[Path] = None) -> Optional[Path]:
    """
    Compile a .tex into PDF using latexmk (preferred) or xelatex/pdflatex fallback.
    Returns the PDF path if compilation succeeds, otherwise None.
    """
    tex_path = Path(tex_path)
    workdir = cwd or tex_path.parent
    pdf_path = workdir / (tex_path.stem + ".pdf")

    # Prefer latexmk if available
    if shutil.which("latexmk"):
        cmd = ["latexmk", "-pdf", "-interaction=nonstopmode", "-halt-on-error", tex_path.name]
        try:
            subprocess.run(cmd, cwd=workdir, check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            return pdf_path if pdf_path.exists() else None
        except subprocess.CalledProcessError as e:
            print("latexmk failed. Output:\n", e.stdout.decode("utf-8", "ignore"))
            return None

    # Fallback to xelatex or pdflatex
    chosen = engine or ("xelatex" if shutil.which("xelatex") else "pdflatex")
    if not shutil.which(chosen):
        print("No LaTeX engine found (latexmk/xelatex/pdflatex). Skipping compilation.")
        return None

    ok = True
    for i in range(max(1, runs)):
        try:
            subprocess.run([chosen, "-interaction=nonstopmode", tex_path.name], cwd=workdir, check=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        except subprocess.CalledProcessError as e:
            print(f"{chosen} run {i+1} failed. Output:\n", e.stdout.decode("utf-8", "ignore"))
            ok = False
            break
    return pdf_path if ok and pdf_path.exists() else None

def demo_build(base_tex: Path) -> Path:
    """
    Demonstration that follows the provided example:
      add_rubyboth(...)
      add_translate_sentence(...)
    """
    b = LaTeXBuilder()
    # Example 1
    b.add_rubyboth("Apple", "애플", "사과")
    b.add_rubyboth("is", "이즈", "는")
    b.add_rubyboth("taste.", "테이스트", "맛있다.")
    b.add_standard_sentence("첫 번째 문장의 한국어 번역을 작성합니다")
    # Example 2
    b.add_rubyboth("Second sentence", "세컨드 센텐스", "두 번째 문장")
    b.add_rubyboth("is", "이즈", "는")
    b.add_rubyboth("very difficult.", "베리 디피컬트", "매우 어렵습니다.")
    b.add_standard_sentence("두 번째 문장의 한국어 번역을 작성합니다")

    body = b.build()
    out_tex = inject_into_document(base_tex, body)
    print(f"out_tex:{out_tex}")
    return out_tex

def main():
    import argparse
    p = argparse.ArgumentParser(description="Generate LaTeX body with \\rubyboth and compile to PDF.")
    p.add_argument("--base", type=Path, default=Path("example.tex"), help="Base .tex file with preamble and document env.")
    p.add_argument("--out", type=Path, default=None, help="Optional output .tex path (defaults to <base>_out.tex)")
    p.add_argument("--engine", type=str, default=None, help="latexmk/xelatex/pdflatex override")
    p.add_argument("--no-compile", action="store_true", help="Only write the .tex, do not compile to PDF.")
    p.add_argument("--demo", action="store_true", help="Use the demo content from the instruction example.")
    args = p.parse_args()

    base = args.base
    if not base.exists():
        raise SystemExit(f"Base .tex not found: {base}")

    print(f"args.engine : {args.engine}")
    if args.demo:
        out_tex = demo_build(base)
        if args.out:
            # If user specified an out path, copy to it
            Path(args.out).write_text(Path(out_tex).read_text(encoding="utf-8"), encoding="utf-8")
            out_tex = args.out
    else:
        # Build is empty by default unless the user edits below for their own content generation.
        b = LaTeXBuilder()
        # === BEGIN: user can add their content via function calls ===
        # Example:
        b.add_rubyboth("Hello", "헬로", "안녕")
        b.add_rubyboth("world!", "월드", "세계!")
        b.add_standard_sentence("안녕하세요, 세상!")
        # ===  END ====================================================
        body = b.build()
        out_tex = inject_into_document(base, body, args.out)

    print(f"[OK] Wrote: {out_tex}")
    if not args.no_compile:
        pdf = compile_pdf(out_tex, engine=args.engine)
        if pdf:
            print(f"[OK] PDF: {pdf}")
        else:
            print("[WARN] PDF was not created (LaTeX toolchain missing or compilation failed).")

# ==========================================================
# User-convenience wrapper functions requested by the user
# ==========================================================

def init_latexbuilder():
    """
    Create and return a new LaTeXBuilder instance.
    """
    return LaTeXBuilder()


def input_detail_sentence(b: LaTeXBuilder, word: str, ingredient: str, word_kor: str):
    """
    Add a detailed ruby sentence component.
    Equivalent to calling: b.add_rubyboth(word, ingredient, word_kor)
    """
    b.add_rubyboth(word, ingredient, word_kor)


def input_standard_sentence(b: LaTeXBuilder, sentence_kor: str):
    """
    Add a Korean translation sentence.
    Equivalent to calling: b.add_standard_sentence(sentence_kor)
    """
    b.add_standard_sentence(sentence_kor)


def make_new_tex(
    b: LaTeXBuilder,
    base_tex_path,
    out_tex_path=None,
    compile_pdf_flag=False,
    engine=None
):
    """
    Build the LaTeX body from the builder, inject it into the base .tex file,
    optionally compile the PDF.

    Parameters
    ----------
    b : LaTeXBuilder
        LaTeX builder containing accumulated sentences.
    base_tex_path : str or Path
        Path to base .tex file having preamble and \begin{document} ... \end{document}
    out_tex_path : str or Path, optional
        Where to write the new .tex. Default: <base>_out.tex
    compile_pdf_flag : bool
        If True, compile to PDF using latexmk/xelatex/pdflatex.
    engine : str, optional
        Compile engine override for compile_pdf().

    Returns
    -------
    Path
        Path to the generated .tex file
    Optional[Path]
        PDF path if compiled, else None
    """
    base_tex_path = Path(base_tex_path)
    body = b.build()

    # Make new .tex file
    out_tex = inject_into_document(base_tex_path, body, out_tex_path)

    pdf_path = None
    if compile_pdf_flag:
        pdf_path = compile_pdf(out_tex, engine=engine)

    return out_tex, pdf_path

# .tex file의 경로를 입력하면 pdf를 만들어 주는 함수
def make_pdf_base_tex(file_path):
    pdf = compile_pdf(file_path)
    if pdf:
        print(f"[OK] PDF: {pdf}")
    else:
        print("[WARN] PDF was not created (LaTeX toolchain missing or compilation failed).")

#     from latex_pdf_creator import (
#     init_latexbuilder,
#     input_detail_sentence,
#     input_standard_sentence,
#     make_new_tex
# )

# b = init_latexbuilder()

# input_detail_sentence(b, "Apple", "애플", "사과")
# input_detail_sentence(b, "is", "이즈", "는")
# input_detail_sentence(b, "good.", "굳", "좋다.")
# input_standard_sentence(b, "사과는 좋습니다.")

# make_new_tex(
#     b,
#     base_tex_path="example.tex",
#     out_tex_path="example_output.tex",
#     compile_pdf_flag=True
# )
if __name__ == "__main__":
    make_pdf_base_tex("example_out.tex")
    # main()

