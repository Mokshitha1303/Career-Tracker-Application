import os
import re
import subprocess
import tempfile


class LatexCompileError(Exception):
    """Raised when Tectonic fails to compile the given LaTeX source."""


# pdfTeX-only commands that the XeTeX engine Tectonic uses doesn't understand.
# They only affect PDF glyph-to-unicode accessibility, not the visual output, so
# we comment them out so common templates (e.g. "Jake's Resume") compile cleanly.
_PDFTEX_ONLY = re.compile(
    r"^[ \t]*\\(input\{glyphtounicode\}|pdfgentounicode\s*=\s*\d+).*$",
    re.MULTILINE,
)


def sanitize_for_xetex(source):
    """Neutralize pdfTeX-only commands that break compilation under XeTeX/Tectonic."""
    return _PDFTEX_ONLY.sub(lambda m: "% " + m.group(0).lstrip(), source)


def compile_latex(source):
    """Compile LaTeX source into PDF bytes using Tectonic."""
    source = sanitize_for_xetex(source)

    with tempfile.TemporaryDirectory() as tmp_dir:
        tex_path = os.path.join(tmp_dir, "resume.tex")
        pdf_path = os.path.join(tmp_dir, "resume.pdf")

        with open(tex_path, "w", encoding="utf-8") as f:
            f.write(source)

        result = subprocess.run(
            ["tectonic", "-X", "compile", tex_path, "--outdir", tmp_dir],
            capture_output=True,
            text=True,
        )

        if result.returncode != 0 or not os.path.exists(pdf_path):
            raise LatexCompileError(result.stderr.strip() or "LaTeX compilation failed.")

        with open(pdf_path, "rb") as f:
            return f.read()


DEFAULT_TEMPLATE = r"""\documentclass[11pt]{article}
\usepackage[margin=0.7in]{geometry}
\pagestyle{empty}

\begin{document}

\begin{center}
{\Large \textbf{Your Name}}\\
your.email@example.com \quad | \quad (555) 555-5555 \quad | \quad linkedin.com/in/yourname
\end{center}

\section*{Education}
\textbf{University Name} \hfill City, State \\
Degree, Major \hfill Month Year -- Month Year

\section*{Experience}
\textbf{Job Title} \hfill Month Year -- Month Year \\
Company Name, City, State
\begin{itemize}
\item Describe your accomplishment with a strong action verb and a measurable result.
\item Add another bullet point here.
\end{itemize}

\section*{Projects}
\textbf{Project Name} \textbar{} Tools/Languages \hfill Month Year
\begin{itemize}
\item Describe what you built and the impact it had.
\end{itemize}

\section*{Technical Skills}
\textbf{Programming:} \\
\textbf{Tools:}

\end{document}
"""
