# `aigverse` - A Python Library for Logic Networks, Synthesis, and Optimization

```{raw} latex
\begin{abstract}
```

`aigverse` is an open-source C++17 and Python infrastructure library for working with logic networks, synthesis, and
optimization in Python-first workflows.

It builds directly upon the [EPFL Logic Synthesis Libraries](https://arxiv.org/abs/1805.05121),
particularly [mockturtle](https://github.com/lsils/mockturtle), [kitty](https://github.com/lsils/kitty),
and [lorina](https://github.com/hriener/lorina), and exposes these mature C++ capabilities through an idiomatic Python
interface. This allows users to run synthesis workflows from Python without reimplementing core algorithms there. The
result is reusable support for And-Inverter Graph (AIG) construction and manipulation, optimization and equivalence
checking, dataset generation, and export into graph and numeric representations for downstream data science and ML
pipelines.

Key features include:

- Efficient logic representation using And-Inverter Graphs (AIGs) and k-LUT networks
- Support for various file formats (AIGER, Verilog, Bench, PLA, BLIF)
- High-performance C++ backend with a Pythonic interface
- Optional adapters for graph and numeric interoperability in machine learning and data science workflows
- Comprehensive tools for logic synthesis and optimization
- On-demand access to standard benchmark suites (e.g., EPFL), downloaded once and cached locally
- An optional bridge to an externally installed [ABC](https://github.com/berkeley-abc/abc) for its optimization scripts

`aigverse` is designed as reusable bridge infrastructure rather than as a full end-to-end EDA toolchain.

This documentation provides a comprehensive guide to the `aigverse` library, including
{doc}`installation instructions <installation>`, a {doc}`quickstart guide <aigs>`, and detailed
{doc}`API documentation <api/aigverse/index>`.
The source code of `aigverse` is publicly available on GitHub
at [marcelwa/aigverse](https://github.com/marcelwa/aigverse), while pre-built binaries are available
via [PyPI](https://pypi.org/project/aigverse/) for all major operating systems and all modern Python versions.

````{seealso}
For the design and technical details of `aigverse`, see our [ASPDAC 2027 paper](https://www.cda.cit.tum.de/files/eda/2027_aspdac_aigverse_unified_infrastructure_for_machine_learning_driven_logic_synthesis.pdf).
If you use `aigverse` in your research, please cite:

```bibtex
@inproceedings{walter2027aigverse,
  author    = {Marcel Walter and Isabella Venancia Gardner and Robert Wille},
  title     = {{aigverse}: A Unified Infrastructure for Machine Learning-Driven Logic Synthesis},
  booktitle = {32nd Asia and South Pacific Design Automation Conference (ASPDAC '27)},
  year      = {2027},
  publisher = {Association for Computing Machinery},
  doi       = {10.1145/3840404.3848264}
}
```
````

````{only} latex
```{note}
A live version of this document is available at [aigverse.readthedocs.io](https://aigverse.readthedocs.io).
```
````

```{raw} latex
\end{abstract}

\sphinxtableofcontents
```

```{toctree}
:hidden:

self
```

```{toctree}
:maxdepth: 2
:caption: User Guide

installation
aigs
kluts
truth_tables
algorithms
generators
benchmarks
abc
machine_learning
visualization
CHANGELOG
UPGRADING
```

````{only} not latex
```{toctree}
:maxdepth: 2
:titlesonly:
:caption: Developers
:glob:

contributing
support
DevelopmentGuide
```
````

```{toctree}
:hidden:
:caption: Python API Reference

api/aigverse/index
```
