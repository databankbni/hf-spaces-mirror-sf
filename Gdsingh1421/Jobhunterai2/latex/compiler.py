import os
import subprocess
import tempfile


def compile_latex_to_pdf(latex_source: str) -> bytes:
    """Compiles LaTeX -> PDF using pdflatex. Returns raw PDF bytes."""
    with tempfile.TemporaryDirectory() as tmp:
        tex_path = os.path.join(tmp, "resume.tex")
        pdf_path = os.path.join(tmp, "resume.pdf")
        with open(tex_path, "w", encoding="utf-8") as f:
            f.write(latex_source)

        # Two passes for correct references
        for _ in range(2):
            proc = subprocess.run(
                [
                    "pdflatex",
                    "-interaction=nonstopmode",
                    "-halt-on-error",
                    "-output-directory", tmp,
                    tex_path,
                ],
                capture_output=True,
                text=True,
            )
        if not os.path.exists(pdf_path):
            log = proc.stdout[-2000:] if proc else ""
            raise RuntimeError(f"pdflatex failed:\n{log}")
        with open(pdf_path, "rb") as f:
            return f.read()
