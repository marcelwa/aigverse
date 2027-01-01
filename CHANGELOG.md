<!-- Entries in each category are sorted by merge time, with the latest PRs appearing first. -->

# Changelog

All notable changes to this project will be documented in this file.

The format is based on a mixture of [Keep a Changelog] and [Common Changelog].
This project adheres to [Semantic Versioning], with the exception that minor
releases may include breaking changes.

## [Unreleased]

### Fixed

- 🐛 Preserve notebook figures, API anchors, and asset links in Markdown documentation ([#682]) ([**@marcelwa**])

## [0.2.0] - 2026-12-26

See the [upgrade guide](UPGRADING.md#020) for migration instructions.

### Added

- ✨ Add ABC `if`/`&if` LUT mapping and AIG/k-LUT transfer through raw scripts and batches
  ([#591]) ([**@marcelwa**])
- ✨ Add heuristic, classic, and SAT LUT mapping, k-LUT simulation, cleanup, and AIG conversion, and equivalence
  checking between AIGs and k-LUT networks ([#590]) ([**@marcelwa**])
- ✨ Add combinational k-LUT networks with named, depth, and fanout views and BLIF import/export
  ([#589]) ([**@marcelwa**])

### Changed

- ⚡ Reduce temporary allocations when exporting an AIG with `to_networkx` ([#635]) ([**@marcelwa**])

### Fixed

- 🐛 Keep the names of partially named AIGs in ABC's GIA store ([#591]) ([**@marcelwa**])
- 🐛 Reject non-integer and above-`INT_MAX` numeric options in every ABC wrapper instead of passing them to
  ABC ([#591]) ([**@marcelwa**])
- 🐛 Reject truth-table simulation of networks with 32 or more primary inputs with a `ValueError` ([#590])
  ([**@marcelwa**])
- 🐛 Raise an error instead of crashing or returning a wrong index when `AigCut` or an index or register lookup receives
  a node or signal that does not fit, no longer count register inputs in `po_index()` of a `SequentialAig`, and refuse
  to pickle named, depth, and fanout views ([#662]) ([**@marcelwa**])
- 🐛 Report correct levels and fanouts for inputs and dangling gates in `DepthAig`, `FanoutAig`, and
  `to_graph_tensors`, and raise an error from `po_index()` and all name accessors, including `has_name` and
  `set_output_name`, for signals and outputs that do not exist ([#660]) ([**@marcelwa**])
- 🐛 Keep stable ABI wheels built on Python 3.15 importable on older supported versions and
  prevent reuse of incompatible editable wheels ([#659]) ([**@marcelwa**])
- 🐛 Pickle and index-list encode AIGs with inputs created after gates or optimized in place instead of crashing, and
  raise `ValueError` for cuts whose leaves do not cover the root ([#667]) ([**@marcelwa**])
- 🐛 Return correct results from `simulate`, `simulate_nodes`, and `simulate_sequential` instead of crashing or
  computing wrong values when in-place optimization leaves gates that precede their fanins ([#666])
  ([**@marcelwa**])
- 🐛 Write correct AIGER files, and thus pass correct networks to ABC, for networks with inputs created after gates or
  optimized in place, and raise `ValueError` for unpaired registers and names with line breaks ([#663]) ([**@marcelwa**])
- 🐛 Connect each register input to its own register output in `SequentialAig.to_edge_list()`, and raise `ValueError`
  for a register input without a register output ([#664]) ([**@marcelwa**])
- 🐛 Make `clone()` and copies of named, depth, fanout, and sequential AIG views independent of their source, and
  keep the source network of a depth or fanout view alive ([#641]) ([**@marcelwa**])
- 🐛 Raise `IndexError` for out-of-range AIG nodes, signals, and interface indices instead of crashing or
  returning another node's data ([#640]) ([**@marcelwa**])
- 📝 Correct type annotations for filesystem paths and native network data, and declare the standard
  typing backport ([#635]) ([**@marcelwa**])

## [0.1.8] - 2026-11-24

See the [upgrade guide](UPGRADING.md#018) for migration instructions.

### Added

- 📝 Link the ASPDAC paper and provide its BibTeX citation ([#609]) ([**@marcelwa**])
- ✨ Support Python 3.15, including free-threaded wheels and concurrent read-only network operations ([#439])
  ([**@marcelwa**])

### Changed

- ⚡ Avoid copying truth tables when returning results from `simulate_nodes` ([#601])
  ([**@marcelwa**])
- 💥 Require Python 3.11 or newer and raise the ordinary Stable ABI wheel floor to Python 3.11 ([#439])
  ([**@marcelwa**])
- 💥 Update `abc.gia.resub` to ABC's current switches and remove `max_support` and `max_divisors`
  ([#584]) ([**@marcelwa**])

### Fixed

- 🐛 Keep ABC GIA output compatible with the native AIGER reader and reject Verilog files without a `top` module ([#597])
  ([**@marcelwa**])
- 🔒 Require a fixed Pillow release in contributor environments ([#588]) ([**@marcelwa**])
- 🐛 Use a NumPy version with Python 3.15 wheels when resolving minimum dependencies ([#439])
  ([**@marcelwa**])

## [0.1.7] - 2026-10-21

### Fixed

- 🔒 Require patched uv tooling and document CA trust updates needed to protect
  downloads from the eMudhra compromise ([#565]) ([**@marcelwa**])

## [0.1.6] - 2026-10-13

### Added

- 👷 Add Python and C++ coverage reports with separate Codecov checks and a local
  `coverage` nox session ([#554]) ([**@marcelwa**])
- ✨ Expose each ABC command wrapper's switch translation as `.cmd(...)`, which builds
  the `abc.Command` the wrapper would run instead of running it, so a parameterized
  command reaches `run_script` and `run_many` as itself rather than as a hand-written
  switch string ([#486]) ([**@marcelwa**])
- 📝 Add an ABC example to the README ([#489]) ([**@marcelwa**])
- 👷 Add a `cpp-lint` nox session that reproduces the `🚨 Clang-Tidy` check locally, running
  the same `cpp-linter` invocation CI runs over the files that differ from `origin/main`
  ([#488]) ([**@marcelwa**])
- ✨ Add `run_many` to the `aigverse.abc` bridge, running one ABC script over many
  networks in parallel and reporting each failure in place instead of losing the
  batch to the first bad design ([#467]) ([**@marcelwa**])

### Changed

- 🔧 Drop the global `CMAKE_POSITION_INDEPENDENT_CODE` override; mockturtle now builds its
  own archives as position-independent code ([#501]) ([**@marcelwa**])
- 👷 Run native Linux CI and Read the Docs on Ubuntu 26.04 with the runner's default
  compiler ([#513]) ([**@marcelwa**])
- 🔧 Stop the extensions from re-exporting the internals of the static libraries they
  embed ([#490]) ([**@marcelwa**])
- ⚡️ Run `examples/abc_recipe_study.py`'s sweep as one batch per recipe instead of one
  ABC call at a time, with a new `--jobs` flag. Its CSV loses the `seconds` column,
  which a concurrent run cannot measure per item ([#467]) ([**@marcelwa**])
- ⚡️ Release the GIL in the `generators` bindings, so random and structured
  network construction overlaps across threads instead of blocking every other
  worker ([#478]) ([**@marcelwa**])
- ⚡️ Release the GIL in the `io` bindings, so reading networks and writing AIGER
  overlaps across threads instead of serializing against every other worker
  ([#477], [#481]) ([**@marcelwa**])

### Fixed

- 🐛 Allow equivalence checking of empty and constant AIGs in Debug builds
  ([#554]) ([**@marcelwa**])
- 🐛 Avoid MinGW GCC link-time optimization crashes when building the Python
  extensions ([#553]) ([**@marcelwa**])
- 🐛 Hide C++ implementation symbols from Linux extensions while preserving
  nanobind's shared exception ABI ([#531]) ([**@marcelwa**])
- 📝 Correct the README's Stable ABI and free-threading claims ([#489]) ([**@marcelwa**])
- 🐛 Stop `equivalence_checking`, `aig_cut_rewriting`, `balancing`, and `cleanup_dangling`
  from returning silently wrong results when several threads call them on one shared
  network. Each wrote traversal state into the caller's network through a mockturtle view
  while the GIL was released ([#483]) ([**@marcelwa**])
- 🐛 Look the ABC executable up on `PATH` once per `run_script` call instead of twice.
  The second lookup ran after ABC finished purely to name the binary in an error, so a
  binary that disappeared mid-run discarded a successful result ([#467])
  ([**@marcelwa**])

## [0.1.5] - 2026-08-24

### Added

- ✨ Add `simulate_sequential`, which runs a `SequentialAig` over a number of clock
  cycles from its reset state and returns the primary output values and the register
  values per cycle ([#458]) ([**@marcelwa**])
- 👷 Run `nox -s minimums` in CI across the full platform matrix, so the declared
  dependency floors are actually installed and tested instead of only claimed
  ([#453]) ([**@marcelwa**])
- ✨ Add a `--full` flag to the `tests` and `minimums` nox sessions that installs
  every optional dependency group and selects every marker, replacing the
  implicit `CI` environment check ([#453]) ([**@marcelwa**])
- ✨ Add an `examples/` directory of standalone, PEP 723 scripts that run with
  `uv run` and no setup, starting with an ABC recipe study that asks whether one
  best recipe exists ([#410]) ([**@marcelwa**])
- 👷 Smoke-run the examples in the ABC workflow, so a library change that breaks
  one is caught by CI rather than by the next person to run it ([#410])
  ([**@marcelwa**])
- ✨ Support `SequentialAig` in the `aigverse.abc` bridge, carrying registers
  through ABC along with their reset values in the classic namespace ([#406])
  ([**@marcelwa**])

### Changed

- 👷 Restructure CI into a thin `ci.yml` caller over one reusable workflow per
  concern, gated by change detection and aggregated into a single required
  `🚦 Check` ([#422]) ([**@marcelwa**])
- ⚡️ Adopt nanobind 3.0's split mode, so one `abi3` wheel per platform covers
  every supported Python from 3.10 up instead of three. Cold build time drops
  3.15x and the shipped payload 4.3x; the extensions themselves shrink 26% by no
  longer each carrying their own copy of the nanobind library, which is now the
  separate `nanobind-backend` runtime dependency. Free-threaded interpreters are
  not supported until Python 3.15 brings them a stable ABI ([#463])
  ([**@marcelwa**])
- ⚡️ Build the extension once per wheel tag in the `tests` and `minimums` nox
  sessions instead of once per interpreter, so interpreters sharing a tag reuse
  one wheel rather than each getting a purpose-built one ([#456])
  ([**@marcelwa**])

### Fixed

- 🐛 Refuse an AIGER file with latches in `read_aiger_into_aig` and
  `read_ascii_aiger_into_aig`, which used to segfault or silently drop the
  registers, and point users at the sequential reader instead ([#457])
  ([**@marcelwa**])
- 👷 Cache Windows compiles. `scikit-build-core` defaults to the Visual Studio
  generator, which ignores `CMAKE_<LANG>_COMPILER_LAUNCHER`, so the compiler
  cache was configured on Windows and then never invoked -- every job rebuilt
  every translation unit once per interpreter. Windows now builds with Ninja and
  caches with `sccache`, whose MSVC support, unlike ccache's, actually hits
  ([#456]) ([**@marcelwa**])
- 🐛 Forward `-h` and `--help` to `sphinx-build` in the `docs` nox session, which
  its own argument parser used to intercept ([#453]) ([**@marcelwa**])
- 🐛 Gate the `numpy` and `torch` floors by Python version. Both predate every
  interpreter in the matrix except 3.10, so resolving them as the lowest direct
  versions fell back to a NumPy source build that fails and to a PyTorch release
  with no installable distribution ([#453]) ([**@marcelwa**])

## [0.1.4] - 2026-08-19

### Added

- 📝 Add a changelog and an upgrade guide to the documentation ([#448])
  ([**@marcelwa**])
- ✨ Add the `aigverse.abc` module, a bridge that runs the optimization scripts
  and commands of an externally installed ABC ([#405]) ([**@marcelwa**])

### Changed

- 🔧 Raise the CMake policy upper bound to 4.4, so the project no longer runs
  under three-release-old policy defaults on CMake 4.2-4.4 ([#447])
  ([**@marcelwa**])
- 🔧 Add `Developers`, `Information Technology`, and
  `Software Development :: Libraries :: Python Modules` trove classifiers, so
  `aigverse` surfaces on PyPI for its non-research audience too ([#447])
  ([**@marcelwa**])
- 🔧 Derive the version from `vcs-versioning` instead of `setuptools-scm`,
  dropping the transitive `setuptools` dependency from every wheel build
  ([#447]) ([**@marcelwa**])
- 🔧 Drop the no-op submodule checkout steps from `.readthedocs.yaml` and
  `docs/DevelopmentGuide.md`; the project has no submodules ([#447])
  ([**@marcelwa**])
- ⬆️ Update `nanobind` to version 2.15.0 ([#430], [#445])

### Fixed

- 🏷️ Fix the one-hot encoding annotations in the NetworkX adapter, which pinned
  `int8` regardless of the `dtype` the caller passed ([#435]) ([**@marcelwa**])

## [0.1.3] - 2026-08-04

### Added

- ✨ Add a benchmark loader that fetches and caches the EPFL suite on demand
  ([#409]) ([**@marcelwa**])
- ✨ Emit `llms.txt` and `llms-full.txt` from the documentation build, so agents
  read the docs as markdown instead of scraping HTML ([#417]) ([**@marcelwa**])
- 📝 Add a visualization page to the documentation ([#419]) ([**@marcelwa**])

### Changed

- 👷 Track the pinned `mockturtle` revision with a Renovate custom manager
  ([#404]) ([**@marcelwa**])

### Fixed

- 🐛 Raise `IndexError` instead of segfaulting on an out-of-range node ID
  ([#420]) ([**@marcelwa**])
- 🐛 Fix the named AIG example in the AIG documentation ([#407])
  ([**@marcelwa**])
- 👷 Drop the `cp313t-*` `cibuildwheel` skip selector, which matched a group the
  project never enables and made every wheel job warn ([#421]) ([**@marcelwa**])

## [0.1.2] - 2026-07-24

### Added

- ✨ Add cut enumeration over AIGs ([#368]) ([**@wjrforcyber**])
- ✨ Add `to_graph_tensors`, which exports an AIG as DLPack sparse tensors for
  zero-copy interop with PyTorch, JAX, and TensorFlow ([#308]) ([**@marcelwa**])
- 👷 Add a Zizmor workflow that scans the GitHub Actions workflows and uploads
  its findings to code scanning ([#392]) ([**@marcelwa**])
- 📝 Add `AGENTS.md` and `WORKFLOW.md` to steer agentic coding tools ([#382])
  ([**@marcelwa**])
- 📝 Document edge lists in the AIG guide ([#389]) ([**@marcelwa**])
- 📝 Document the gitmoji convention for commit messages and pull request titles
  ([#390]) ([**@marcelwa**])

### Changed

- ⬆️ Update `mockturtle` to the latest `mnt` revision ([#388]) ([**@marcelwa**])
- ⬆️ Update `nanobind` to version 2.13.0 ([#369])

### Fixed

- 🐛 Fix ASCII AIGER parsing for constant outputs ([#394]) ([**@marcelwa**])
- 📝 Fix role rendering and broken links in the documentation, and the PyTorch
  sparse tensor warning it raised ([#395]) ([**@marcelwa**])

## [0.1.1] - 2026-05-18

### Fixed

- 🐛 Stop `to_edge_list` from collapsing duplicate primary outputs ([#358])
  ([**@marcelwa**])

## [0.1.0] - 2026-05-09

_If you are upgrading: please see [`UPGRADING.md`](UPGRADING.md#010)._

### Added

- ✨ Expose the network generators through the new `aigverse.generators` module
  ([#305]) ([**@marcelwa**])
- 📝 Add docstrings to every module and symbol ([#303]) ([**@marcelwa**])

### Changed

- 💥 Split the monolithic package into the `networks`, `algorithms`, `io`, and
  `utils` extension modules ([#285]) ([**@marcelwa**])
- 💥 Rework the API to be Pythonic: the optimization passes return a new cleaned
  `Aig` by default and take `inplace`, and `cleanup_dangling` moves to
  `aigverse.algorithms` ([#298]) ([**@marcelwa**])
- 💥 Make every optimization parameter except the input network keyword-only
  ([#306]) ([**@marcelwa**])
- ♻️ Migrate the bindings from `pybind11` to `nanobind` ([#297])
  ([**@marcelwa**])
- 🔧 Modernize the tooling and adopt the Scientific Python repo review ([#314],
  [#335]) ([**@marcelwa**])
- ✅ Restructure the test suite around markers and shared fixtures ([#313])
  ([**@marcelwa**])
- 📝 Streamline the README and the documentation ([#334]) ([**@marcelwa**])

### Fixed

- 🐛 Fix the `stubgen` pattern file so the generated stubs come out as intended
  ([#336]) ([**@marcelwa**])

<!-- Version links -->

[unreleased]: https://github.com/marcelwa/aigverse/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/marcelwa/aigverse/releases/tag/v0.2.0
[0.1.8]: https://github.com/marcelwa/aigverse/releases/tag/v0.1.8
[0.1.7]: https://github.com/marcelwa/aigverse/releases/tag/v0.1.7
[0.1.6]: https://github.com/marcelwa/aigverse/releases/tag/v0.1.6
[0.1.5]: https://github.com/marcelwa/aigverse/releases/tag/v0.1.5
[0.1.4]: https://github.com/marcelwa/aigverse/releases/tag/v0.1.4
[0.1.3]: https://github.com/marcelwa/aigverse/releases/tag/v0.1.3
[0.1.2]: https://github.com/marcelwa/aigverse/releases/tag/v0.1.2
[0.1.1]: https://github.com/marcelwa/aigverse/releases/tag/v0.1.1
[0.1.0]: https://github.com/marcelwa/aigverse/releases/tag/v0.1.0

<!-- PR links -->

[#682]: https://github.com/marcelwa/aigverse/pull/682
[#667]: https://github.com/marcelwa/aigverse/pull/667
[#666]: https://github.com/marcelwa/aigverse/pull/666
[#664]: https://github.com/marcelwa/aigverse/pull/664
[#663]: https://github.com/marcelwa/aigverse/pull/663
[#662]: https://github.com/marcelwa/aigverse/pull/662
[#660]: https://github.com/marcelwa/aigverse/pull/660
[#659]: https://github.com/marcelwa/aigverse/pull/659
[#641]: https://github.com/marcelwa/aigverse/pull/641
[#640]: https://github.com/marcelwa/aigverse/pull/640
[#635]: https://github.com/marcelwa/aigverse/pull/635
[#609]: https://github.com/marcelwa/aigverse/pull/609
[#601]: https://github.com/marcelwa/aigverse/pull/601
[#597]: https://github.com/marcelwa/aigverse/pull/597
[#591]: https://github.com/marcelwa/aigverse/pull/591
[#590]: https://github.com/marcelwa/aigverse/pull/590
[#589]: https://github.com/marcelwa/aigverse/pull/589
[#588]: https://github.com/marcelwa/aigverse/pull/588
[#584]: https://github.com/marcelwa/aigverse/pull/584
[#565]: https://github.com/marcelwa/aigverse/pull/565
[#554]: https://github.com/marcelwa/aigverse/pull/554
[#553]: https://github.com/marcelwa/aigverse/pull/553
[#501]: https://github.com/marcelwa/aigverse/pull/501
[#531]: https://github.com/marcelwa/aigverse/pull/531
[#439]: https://github.com/marcelwa/aigverse/pull/439
[#513]: https://github.com/marcelwa/aigverse/pull/513
[#490]: https://github.com/marcelwa/aigverse/pull/490
[#489]: https://github.com/marcelwa/aigverse/pull/489
[#488]: https://github.com/marcelwa/aigverse/pull/488
[#486]: https://github.com/marcelwa/aigverse/pull/486
[#483]: https://github.com/marcelwa/aigverse/pull/483
[#481]: https://github.com/marcelwa/aigverse/pull/481
[#467]: https://github.com/marcelwa/aigverse/pull/467
[#478]: https://github.com/marcelwa/aigverse/pull/478
[#477]: https://github.com/marcelwa/aigverse/pull/477
[#463]: https://github.com/marcelwa/aigverse/pull/463
[#458]: https://github.com/marcelwa/aigverse/pull/458
[#457]: https://github.com/marcelwa/aigverse/pull/457
[#456]: https://github.com/marcelwa/aigverse/pull/456
[#453]: https://github.com/marcelwa/aigverse/pull/453
[#448]: https://github.com/marcelwa/aigverse/pull/448
[#447]: https://github.com/marcelwa/aigverse/pull/447
[#445]: https://github.com/marcelwa/aigverse/pull/445
[#435]: https://github.com/marcelwa/aigverse/pull/435
[#430]: https://github.com/marcelwa/aigverse/pull/430
[#422]: https://github.com/marcelwa/aigverse/pull/422
[#421]: https://github.com/marcelwa/aigverse/pull/421
[#420]: https://github.com/marcelwa/aigverse/pull/420
[#419]: https://github.com/marcelwa/aigverse/pull/419
[#417]: https://github.com/marcelwa/aigverse/pull/417
[#410]: https://github.com/marcelwa/aigverse/pull/410
[#409]: https://github.com/marcelwa/aigverse/pull/409
[#407]: https://github.com/marcelwa/aigverse/pull/407
[#406]: https://github.com/marcelwa/aigverse/pull/406
[#405]: https://github.com/marcelwa/aigverse/pull/405
[#404]: https://github.com/marcelwa/aigverse/pull/404
[#395]: https://github.com/marcelwa/aigverse/pull/395
[#394]: https://github.com/marcelwa/aigverse/pull/394
[#392]: https://github.com/marcelwa/aigverse/pull/392
[#390]: https://github.com/marcelwa/aigverse/pull/390
[#389]: https://github.com/marcelwa/aigverse/pull/389
[#388]: https://github.com/marcelwa/aigverse/pull/388
[#382]: https://github.com/marcelwa/aigverse/pull/382
[#369]: https://github.com/marcelwa/aigverse/pull/369
[#368]: https://github.com/marcelwa/aigverse/pull/368
[#358]: https://github.com/marcelwa/aigverse/pull/358
[#336]: https://github.com/marcelwa/aigverse/pull/336
[#335]: https://github.com/marcelwa/aigverse/pull/335
[#334]: https://github.com/marcelwa/aigverse/pull/334
[#314]: https://github.com/marcelwa/aigverse/pull/314
[#313]: https://github.com/marcelwa/aigverse/pull/313
[#308]: https://github.com/marcelwa/aigverse/pull/308
[#306]: https://github.com/marcelwa/aigverse/pull/306
[#305]: https://github.com/marcelwa/aigverse/pull/305
[#303]: https://github.com/marcelwa/aigverse/pull/303
[#298]: https://github.com/marcelwa/aigverse/pull/298
[#297]: https://github.com/marcelwa/aigverse/pull/297
[#285]: https://github.com/marcelwa/aigverse/pull/285

<!-- Contributor -->

[**@marcelwa**]: https://github.com/marcelwa
[**@wjrforcyber**]: https://github.com/wjrforcyber

<!-- General links -->

[Keep a Changelog]: https://keepachangelog.com/en/1.1.0/
[Common Changelog]: https://common-changelog.org
[Semantic Versioning]: https://semver.org/spec/v2.0.0.html
