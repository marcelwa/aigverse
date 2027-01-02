# Copyright (c) 2025 Chair for Design Automation, TUM
# All rights reserved.
#
# SPDX-License-Identifier: MIT
#
# Licensed under the MIT License

"""Sphinx configuration file."""

from __future__ import annotations

import re
from importlib import metadata
from pathlib import Path
from posixpath import relpath
from shutil import copyfile
from typing import TYPE_CHECKING
from urllib.parse import quote

from docutils import nodes
from sphinx import addnodes
from sphinx_llm.txt import resolve_markdown_targets

if TYPE_CHECKING:
    from sphinx.application import Sphinx

try:
    version = metadata.version("aigverse")
except metadata.PackageNotFoundError:
    msg = "aigverse must be installed to build the documentation"
    raise ModuleNotFoundError(msg) from None

# Filter git details from version
release = version.split("+")[0]

project = "aigverse"
author = "Marcel Walter, Technical University of Munich"
language = "en"
project_copyright = "2025, Marcel Walter, Technical University of Munich"

master_doc = "index"

templates_path = ["_templates"]
html_css_files = ["custom.css"]

extensions = [
    "myst_nb",
    "autoapi.extension",
    "sphinx.ext.autodoc",
    "sphinx.ext.intersphinx",
    "sphinx.ext.napoleon",
    "sphinx_copybutton",
    "sphinx_design",
    "sphinx_llm.txt",
    "sphinxext.opengraph",
    "sphinx.ext.viewcode",
    "sphinxcontrib.inkscapeconverter",
]

llms_txt_description = (
    f"aigverse {release} is a Python library for working with logic networks, synthesis, and optimization."
)
llms_txt_markdown_docinfo = True
markdown_anchor_sections = True
markdown_anchor_signatures = True
# Export after HTML so notebook outputs and published assets are ready.
llms_txt_build_parallel = False

source_suffix = [".rst", ".md"]

exclude_patterns = [
    "_build",
    "**.ipynb_checkpoints",
    "**.jupyter_cache",
    "**jupyter_execute",
    "Thumbs.db",
    ".DS_Store",
    ".env",
    ".venv",
]

pygments_style = "colorful"

intersphinx_mapping = {
    "python": ("https://docs.python.org/3", None),
    "networkx": ("https://networkx.org/documentation/stable/", None),
    "numpy": ("https://numpy.org/doc/stable/", None),
}

myst_enable_extensions = [
    "amsmath",
    "colon_fence",
    "substitution",
    "deflist",
    "dollarmath",
]
myst_substitutions = {
    "version": version,
}
myst_heading_anchors = 3
nitpicky = True
nitpick_ignore = [
    # a TypeVar and the Ellipsis in variadic tuple annotations are not documentable targets
    ("py:class", "AigT"),
    ("py:class", "aigverse.abc._runner.AigT"),
    # autoapi stringifies `tuple[str, ...]` as `tuple[str, Ellipsis]`, and then
    # nitpicky mode cannot resolve `Ellipsis` as a class. The annotation is fine.
    ("py:class", "Ellipsis"),
    # `gia.stats` returns the `AbcStats` documented at `aigverse.abc.AbcStats`,
    # but autoapi stringifies the annotation to the defining private module.
    ("py:class", "aigverse.abc._stats.AbcStats"),
    # the same for `run_many`'s `AbcError`, documented at `aigverse.abc.AbcError`.
    ("py:class", "aigverse.abc._errors.AbcError"),
    # and for the `Command` the wrappers build, documented at `aigverse.abc.Command`.
    ("py:class", "aigverse.abc._runner.Command"),
    # and for the wrappers' base, documented at `aigverse.abc.CommandWrapper`;
    # autoapi references a base class with `py:obj`.
    ("py:obj", "aigverse.abc._runner.CommandWrapper"),
]

# -- Options for {MyST}NB ----------------------------------------------------

nb_execution_mode = "cache"
nb_mime_priority_overrides = [
    # builder name, mime type, priority
    ("latex", "image/svg+xml", 15),
    ("llms-markdown", "text/markdown", 0),
    ("llms-markdown", "image/svg+xml", 1),
    ("llms-markdown", "image/png", 2),
    ("llms-markdown", "text/plain", 3),
]

copybutton_prompt_text = r"(?:\(\.?venv\) )?(?:\[.*\] )?\$ "
copybutton_prompt_is_regexp = True
copybutton_line_continuation_character = "\\"

modindex_common_prefix = ["aigverse."]

autoapi_dirs = ["../python/aigverse"]
autoapi_python_use_implicit_namespaces = True
autoapi_root = "api"
autoapi_add_toctree_entry = False
autoapi_ignore = [
    "*/**/_version.py",
    "*/**/test/*",
]
autoapi_options = [
    "members",
    "imported-members",
    "show-inheritance",
    "special-members",
    "undoc-members",
]
autoapi_keep_files = True
add_module_names = False
toc_object_entries_show_parents = "hide"
python_use_unqualified_type_names = True
napoleon_google_docstring = True
napoleon_numpy_docstring = False

# -- Options for HTML output -------------------------------------------------
html_theme = "furo"
html_static_path = ["_static"]
html_theme_options = {
    "light_logo": "aigverse_logo_light_mode.svg",
    "dark_logo": "aigverse_logo_dark_mode.svg",
    "source_repository": "https://github.com/marcelwa/aigverse/",
    "source_branch": "main",
    "source_directory": "docs/",
    "navigation_with_keys": True,
}

# -- Options for LaTeX output ------------------------------------------------

numfig = True
numfig_secnum_depth = 0

sd_fontawesome_latex = True
image_converter_args = ["-density", "300"]
latex_engine = "pdflatex"
latex_documents = [
    (
        master_doc,
        "aigverse.tex",
        r"\texttt{aigverse}\\{\Large A Python library for working with logic networks, synthesis, and optimization}",
        r"Marcel Walter\\Technical University of Munich",
        "howto",
        False,
    ),
]
latex_logo = "_static/aigverse_logo_light_mode.png"
latex_elements = {
    "papersize": "a4paper",
    "releasename": "Version",
    "printindex": r"\footnotesize\raggedright\printindex",
    "tableofcontents": "",
    "sphinxsetup": "iconpackage=fontawesome",
    "extrapackages": r"\usepackage{qrcode,graphicx,calc,amsthm,etoolbox,flushend,mathtools}",
    "preamble": r"""
\patchcmd{\thebibliography}{\addcontentsline{toc}{section}{\refname}}{}{}{}
\DeclarePairedDelimiter\abs{\lvert}{\rvert}
\DeclarePairedDelimiter\mket{\lvert}{\rangle}
\DeclarePairedDelimiter\mbra{\langle}{\rvert}
\DeclareUnicodeCharacter{03C0}{$\pi$}

\newcommand*{\ket}[1]{\ensuremath{\mket{\mkern1mu#1}}}
\newcommand*{\bra}[1]{\ensuremath{\mbra{\mkern1mu#1}}}
\newtheorem{example}{Example}
\clubpenalty=10000
\widowpenalty=10000
\interlinepenalty 10000
\def\subparagraph{} % because IEEE classes don't define this, but titlesec assumes it's present
""",
    "extraclassoptions": r"journal, onecolumn",
    "fvset": r"\fvset{fontsize=\small}",
    "figure_align": "htb",
}
latex_domain_indices = False
latex_docclass = {
    "howto": "IEEEtran",
}


def resolve_markdown_links(app: Sphinx, doctree: nodes.document, _docname: str) -> None:
    """Point exported Markdown at its anchors and the HTML build's assets.

    Args:
        app: The Sphinx application.
        doctree: The resolved document tree.
        _docname: The document's path relative to the source directory.
    """
    if app.builder.name != "llms-markdown":
        return

    for link in doctree.findall(nodes.reference):
        if "refid" in link:
            link["internal"] = True
    for image in doctree.findall(nodes.image):
        asset = app.env.images.get(image["uri"])
        if asset is not None:
            image["uri"] = "sphinx-local-asset:" + quote(f"_images/{asset[1]}")
    for download in doctree.findall(addnodes.download_reference):
        if "filename" in download:
            download["refuri"] = "sphinx-local-asset:" + quote(f"_downloads/{download['filename']}")


def publish_markdown_assets(app: Sphinx, exception: Exception | None) -> None:
    """Publish missing images and resolve asset URLs at each Markdown output location.

    Args:
        app: The Sphinx application.
        exception: The build failure, if any.
    """
    output = Path(app.outdir)
    if exception or app.builder.name not in {"html", "dirhtml"} or not (output / "llms.txt").is_file():
        return

    # The exporter materializes document links separately but leaves asset URLs untouched.
    # Resolve only the asset destinations marked by the Markdown doctree hook.
    pages = {output / "llms.txt", output / "llms-full.txt"}
    for docname in app.env.found_docs:
        targets, _ = resolve_markdown_targets(app.builder.name, docname, app.config.llms_txt_suffix_mode, output)
        pages.update(targets.values())

    for page in pages:
        if not page.is_file():
            continue
        content = page.read_text(encoding="utf-8")
        directory = page.parent.relative_to(output).as_posix()
        updated = re.sub(
            r"(?<=\]\()sphinx-local-asset:(_(?:images|downloads)/[^\s)]+)",
            lambda match, directory=directory: relpath(match[1], directory),
            content,
        )
        if updated != content:
            page.write_text(updated, encoding="utf-8")

    for uri, (_, name) in app.env.images.items():
        source = Path(app.srcdir) / uri
        target = output / "_images" / name
        if source.is_file() and not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            copyfile(source, target)


def setup(app: Sphinx) -> None:
    """Configure Markdown export links."""
    app.connect("doctree-resolved", resolve_markdown_links)
    app.connect("build-finished", publish_markdown_assets, priority=110)
