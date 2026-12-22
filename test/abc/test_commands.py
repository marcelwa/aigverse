"""Tests for the individual ABC command wrappers.

Each wrapper builds its command through `cmd()`, so the argument translation is
asserted directly on the command it returns, without ABC and without a shim. That
a call actually issues the command it built is pinned separately, against a
stand-in ABC that always fails and therefore carries the generated script on the
raised error.
"""

from __future__ import annotations

import inspect
import sys
from operator import attrgetter
from typing import TYPE_CHECKING

import pytest

from aigverse import abc
from aigverse.abc import (
    AbcExecutionError,
    Command,
    CommandWrapper,
    balance,
    gia,
    if_,
    orchestrate,
    refactor,
    resub,
    rewrite,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from aigverse.networks import Aig, NamedKlut

# The fake-ABC shims rely on the executable bit, which does not carry over on Windows.
requires_posix = pytest.mark.skipif(sys.platform == "win32", reason="the fake ABC shims rely on POSIX executable bits")

_FAILING = 'print("** cmd error: stop right there")'


def _command_for(run: Callable[[], object]) -> str:
    """Runs a wrapper against a failing ABC and returns the script it generated.

    Args:
        run: A zero-argument callable invoking the wrapper under test.

    Returns:
        The full ABC script the bridge assembled.
    """
    with pytest.raises(AbcExecutionError) as excinfo:
        run()
    return excinfo.value.command


@pytest.mark.parametrize(
    ("build", "expected"),
    [
        (balance.cmd, "balance"),
        (lambda: balance.cmd(minimize_levels=False), "balance -l"),
        (lambda: balance.cmd(exor=True, duplicate=True), "balance -d -x"),
        (lambda: balance.cmd(duplicate_critical=True), "balance -s"),
        (lambda: refactor.cmd(min_saved=0), "refactor -M 0"),
        (lambda: resub.cmd(min_saved=0, odc_levels=2), "resub -M 0 -F 2"),
        (rewrite.cmd, "rewrite"),
        (lambda: rewrite.cmd(zero_cost=True), "rewrite -z"),
        (lambda: rewrite.cmd(preserve_levels=False), "rewrite -l"),
        (refactor.cmd, "refactor"),
        (lambda: refactor.cmd(max_support=12, zero_cost=True), "refactor -N 12 -z"),
        (resub.cmd, "resub"),
        (lambda: resub.cmd(max_cut_size=6), "resub -K 6"),
        (lambda: resub.cmd(max_cut_size=12, max_inserts=2), "resub -K 12 -N 2"),
        (if_.cmd, "if -K 6 -C 8"),
        (
            lambda: if_.cmd(
                cut_size=4,
                cut_limit=12,
                area_oriented_mapping=True,
                area_flow_rounds=0,
                ela_rounds=3,
                delay_relaxation=20,
            ),
            "if -K 4 -C 12 -F 0 -A 3 -R 20 -a",
        ),
    ],
    ids=[
        "balance-default",
        "balance-no-level-minimization",
        "balance-exor-and-duplication",
        "balance-duplicate-critical",
        "refactor-min-saved",
        "resub-min-saved-and-odc",
        "rewrite-default",
        "rewrite-zero-cost",
        "rewrite-no-level-preservation",
        "refactor-default",
        "refactor-support-and-zero-cost",
        "resub-default",
        "resub-cut-size",
        "resub-cut-size-and-inserts",
        "if-default",
        "if-all-options",
    ],
)
def test_options_translate_to_abc_switches(build: Callable[[], Command], expected: str) -> None:
    """Keyword arguments must map onto exactly the ABC switches they claim to.

    Args:
        build: Builds the command of the wrapper under test.
        expected: The ABC command the wrapper is expected to build.
    """
    assert str(build()) == expected


def test_level_switch_is_inverted() -> None:
    """ABC's `-l` toggles a default of "preserve levels", so it must appear only
    when preservation is switched off -- getting this backwards silently changes
    what every wrapper optimizes for.
    """
    assert " -l" not in str(rewrite.cmd(preserve_levels=True))
    assert " -l" in str(rewrite.cmd(preserve_levels=False))


@pytest.mark.parametrize(
    ("build", "message"),
    [
        (lambda: refactor.cmd(max_support=0), "max_support must be between 1 and 15"),
        (lambda: resub.cmd(max_cut_size=3), "max_cut_size must be between 4 and 16"),
        (lambda: resub.cmd(max_cut_size=17), "max_cut_size must be between 4 and 16"),
        (lambda: resub.cmd(max_inserts=4), "max_inserts must be between 0 and 3"),
        (lambda: if_.cmd(cut_size=1), "cut_size must be between 2 and 32"),
        (lambda: gia.if_.cmd(cut_limit=4096), "cut_limit must be between 1 and 4095"),
        (lambda: if_.cmd(delay_relaxation=-1), "delay_relaxation must be at least 0"),
        (lambda: gia.if_.cmd(cut_size=2.5), "cut_size must be an integer"),  # ty: ignore[invalid-argument-type]
        (lambda: if_.cmd(ela_rounds=2**31), "ela_rounds must be an integer no larger than 2147483647"),
    ],
    ids=[
        "refactor-support",
        "resub-cut-too-small",
        "resub-cut-too-large",
        "resub-inserts",
        "if-cut-too-small",
        "gia-if-cut-limit-too-large",
        "if-negative-relaxation",
        "gia-if-non-integer",
        "if-above-int-max",
    ],
)
def test_out_of_range_options_are_rejected(build: Callable[[], Command], message: str) -> None:
    """Values ABC would reject are caught while the command is built, before any
    process could be started.

    Args:
        build: Builds the command with an out-of-range option.
        message: Expected substring of the raised error.
    """
    with pytest.raises(ValueError, match=message):
        build()


@pytest.mark.parametrize(
    ("build", "expected"),
    [
        (gia.balance.cmd, "&b"),
        (lambda: gia.balance.cmd(delay_only=True, and_only=True), "&b -d -a"),
        (lambda: gia.balance.cmd(max_fanout=64, strict_area=True), "&b -N 64 -s"),
        (gia.resub.cmd, "&resub"),
        (
            lambda: gia.resub.cmd(
                max_cut_size=12, max_inserts=0, min_saved=2, fast=True, preserve_levels=False, abc_verbose=True
            ),
            "&resub -K 12 -N 0 -M 2 -f -l -v",
        ),
        (gia.dc2.cmd, "&dc2"),
        (lambda: gia.dc2.cmd(update_levels=False), "&dc2 -l"),
        (gia.syn2.cmd, "&syn2"),
        (lambda: gia.syn2.cmd(delay_relaxation=0), "&syn2 -R 0"),
        (lambda: gia.syn2.cmd(old_algorithm=True, coarsen=False), "&syn2 -a -k"),
        (gia.syn3.cmd, "&syn3"),
        (gia.syn4.cmd, "&syn4"),
        (lambda: gia.fraig.cmd(conflict_limit=100), "&fraig -C 100"),
        (gia.if_.cmd, "&st; &if -K 6 -C 8"),
        (
            lambda: gia.if_.cmd(
                cut_size=4,
                cut_limit=12,
                area_oriented_mapping=True,
                area_flow_rounds=0,
                ela_rounds=3,
                delay_relaxation=20,
            ),
            "&st; &if -K 4 -C 12 -F 0 -A 3 -R 20 -a",
        ),
    ],
    ids=[
        "gia-balance-default",
        "gia-balance-delay-and-only",
        "gia-balance-fanout-and-strict-area",
        "gia-resub-default",
        "gia-resub-limits",
        "gia-dc2-default",
        "gia-dc2-no-level-update",
        "gia-syn2-default",
        "gia-syn2-relaxation-zero",
        "gia-syn2-old-and-no-coarsening",
        "gia-syn3",
        "gia-syn4",
        "gia-fraig-conflict-limit",
        "gia-if-default",
        "gia-if-all-options",
    ],
)
def test_gia_options_translate_to_abc_switches(build: Callable[[], Command], expected: str) -> None:
    """The `&`-space wrappers must build exactly the commands they claim to.

    Args:
        build: Builds the command of the wrapper under test.
        expected: The ABC command the wrapper is expected to build.
    """
    assert str(build()) == expected


def test_delay_relaxation_of_zero_is_not_dropped() -> None:
    """`0` is a meaningful relaxation ratio and must survive the `None` default."""
    assert "-R 0" in str(gia.syn2.cmd(delay_relaxation=0))


@pytest.mark.parametrize(
    ("build", "message"),
    [
        (lambda: gia.resub.cmd(max_inserts=-1), "max_inserts must be between 0 and 4"),
        (lambda: gia.syn2.cmd(delay_relaxation=-1), "delay_relaxation must be at least 0"),
        (lambda: gia.fraig.cmd(conflict_limit=-1), "conflict_limit must be at least 0"),
    ],
    ids=["gia-resub-inserts", "gia-syn2-relaxation", "gia-fraig-conflicts"],
)
def test_negative_gia_options_are_rejected(build: Callable[[], Command], message: str) -> None:
    """Negative limits are caught while the command is built.

    Args:
        build: Builds the command with a negative option.
        message: Expected substring of the raised error.
    """
    with pytest.raises(ValueError, match=message):
        build()


@pytest.mark.parametrize(
    ("build", "expected"),
    [
        (orchestrate.cmd, "orchestrate"),
        (lambda: orchestrate.cmd(max_cut_size=12), "orchestrate -K 12"),
        # every one of these three toggles a default of "on" for orchestrate
        (lambda: orchestrate.cmd(preserve_levels=False), "orchestrate -l"),
        (lambda: orchestrate.cmd(zero_cost_rewrite=False), "orchestrate -z"),
        (lambda: orchestrate.cmd(zero_cost_refactor=False), "orchestrate -Z"),
        (gia.deepsyn.cmd, "&deepsyn"),
        (lambda: gia.deepsyn.cmd(timeout=30, seed=7), "&deepsyn -T 30 -S 7"),
        (lambda: gia.deepsyn.cmd(patience=5, two_input_luts=True, optimize=True), "&deepsyn -J 5 -t -o"),
        (
            lambda: gia.transduction.cmd(fanin_sort=2, mspf=True, preserve_levels=True),
            "&transduction -V 0 -S 2 -m -l",
        ),
        (lambda: gia.transtoch.cmd(mspf=False, resub_shared=False), "&transtoch -V 0 -m -g"),
        (gia.transduction.cmd, "&transduction -V 0"),
        (lambda: gia.transduction.cmd(transduction_type=8), "&transduction -V 0 -T 8"),
        (gia.transtoch.cmd, "&transtoch -V 0"),
        (lambda: gia.transtoch.cmd(restarts=2, threads=4), "&transtoch -V 0 -N 2 -P 4"),
    ],
    ids=[
        "orchestrate-default",
        "orchestrate-cut-size",
        "orchestrate-no-level-preservation",
        "orchestrate-no-zero-cost-rewrite",
        "orchestrate-no-zero-cost-refactor",
        "deepsyn-default",
        "deepsyn-budget-and-seed",
        "deepsyn-patience-luts-optimize",
        "transduction-sort-mspf-levels",
        "transtoch-no-mspf-no-shared",
        "transduction-default",
        "transduction-type",
        "transtoch-default",
        "transtoch-restarts-and-threads",
    ],
)
def test_high_effort_options_translate_to_abc_switches(build: Callable[[], Command], expected: str) -> None:
    """The high-effort wrappers must build exactly the commands they claim to.

    Args:
        build: Builds the command of the wrapper under test.
        expected: The ABC command the wrapper is expected to build.
    """
    assert str(build()) == expected


def test_orchestrate_zero_cost_defaults_are_not_inverted() -> None:
    """`orchestrate` enables zero-cost replacements by default, unlike `rewrite`.

    Emitting `-z`/`-Z` for the default would turn them off, quietly making
    `orchestrate` weaker than ABC intends. Worth its own test because the two
    commands read the same switch in opposite directions.
    """
    default = str(orchestrate.cmd())
    assert " -z" not in default
    assert " -Z" not in default

    # ... whereas the standalone command has to be asked for it
    assert " -z" in str(rewrite.cmd(zero_cost=True))


@pytest.mark.parametrize(
    ("build", "message"),
    [
        (lambda: orchestrate.cmd(max_cut_size=3), "max_cut_size must be between 4 and 16"),
        (lambda: orchestrate.cmd(odc_levels=-1), "odc_levels must be at least 0"),
        (lambda: gia.deepsyn.cmd(seed=101), "seed must be between 0 and 100"),
        (lambda: gia.deepsyn.cmd(timeout=-1), "timeout must be at least 0"),
        (lambda: gia.transduction.cmd(transduction_type=9), "transduction_type must be between 0 and 8"),
        (lambda: gia.transtoch.cmd(threads=0), "threads must be at least 1"),
    ],
    ids=["orch-cut", "orch-odc", "deepsyn-seed", "deepsyn-budget", "transduction-type", "transtoch-threads"],
)
def test_high_effort_out_of_range_options_are_rejected(build: Callable[[], Command], message: str) -> None:
    """Values ABC would reject are caught while the command is built.

    Args:
        build: Builds the command with an out-of-range option.
        message: Expected substring of the raised error.
    """
    with pytest.raises(ValueError, match=message):
        build()


def test_a_command_is_hashable_and_compares_by_its_text() -> None:
    """A command is frozen, so it can key a table of results and two builds of the
    same options are the same command.
    """
    assert rewrite.cmd(zero_cost=True) == rewrite.cmd(zero_cost=True)
    assert rewrite.cmd(zero_cost=True) != rewrite.cmd()
    assert {rewrite.cmd(zero_cost=True): "row"}[Command("rewrite -z")] == "row"


@pytest.mark.parametrize(
    ("call", "build"),
    [
        (lambda ntk, exe: balance(ntk, duplicate=True, binary=exe), lambda: balance.cmd(duplicate=True)),
        (lambda ntk, exe: rewrite(ntk, zero_cost=True, binary=exe), lambda: rewrite.cmd(zero_cost=True)),
        (lambda ntk, exe: refactor(ntk, max_support=12, binary=exe), lambda: refactor.cmd(max_support=12)),
        (lambda ntk, exe: resub(ntk, max_cut_size=12, binary=exe), lambda: resub.cmd(max_cut_size=12)),
        (lambda ntk, exe: orchestrate(ntk, odc_levels=2, binary=exe), lambda: orchestrate.cmd(odc_levels=2)),
        (lambda ntk, exe: if_(ntk, ela_rounds=0, binary=exe), lambda: if_.cmd(ela_rounds=0)),
    ],
    ids=["balance", "rewrite", "refactor", "resub", "orchestrate", "if"],
)
@requires_posix
def test_a_call_issues_the_command_it_builds(
    call: Callable[[Aig, Path], object],
    build: Callable[[], Command],
    and_aig: Aig,
    fake_abc: Callable[[str], Path],
) -> None:
    """Calling a wrapper must send ABC exactly what its `cmd()` returns.

    Args:
        call: Invokes the wrapper under test with a network and a binary.
        build: Builds the command the same options are expected to produce.
        and_aig: A minimal two-input AND network.
        fake_abc: Factory for the stand-in ABC executable.
    """
    shim = fake_abc(_FAILING)
    script = _command_for(lambda: call(and_aig, shim))

    # the generated script wraps the command in the read and write steps
    assert f"; {build()}; " in script


@pytest.mark.parametrize(
    ("call", "build"),
    [
        (lambda ntk, exe: gia.balance(ntk, max_fanout=64, binary=exe), lambda: gia.balance.cmd(max_fanout=64)),
        (
            lambda ntk, exe: gia.resub(
                ntk,
                max_cut_size=12,
                max_inserts=2,
                min_saved=2,
                fast=True,
                preserve_levels=False,
                abc_verbose=True,
                binary=exe,
            ),
            lambda: gia.resub.cmd(
                max_cut_size=12, max_inserts=2, min_saved=2, fast=True, preserve_levels=False, abc_verbose=True
            ),
        ),
        (lambda ntk, exe: gia.dc2(ntk, update_levels=False, binary=exe), lambda: gia.dc2.cmd(update_levels=False)),
        (lambda ntk, exe: gia.syn2(ntk, delay_relaxation=0, binary=exe), lambda: gia.syn2.cmd(delay_relaxation=0)),
        (lambda ntk, exe: gia.syn3(ntk, binary=exe), gia.syn3.cmd),
        (lambda ntk, exe: gia.syn4(ntk, binary=exe), gia.syn4.cmd),
        (lambda ntk, exe: gia.fraig(ntk, conflict_limit=100, binary=exe), lambda: gia.fraig.cmd(conflict_limit=100)),
        (lambda ntk, exe: gia.deepsyn(ntk, seed=7, binary=exe), lambda: gia.deepsyn.cmd(seed=7)),
        (
            lambda ntk, exe: gia.transduction(ntk, fanin_sort=2, binary=exe),
            lambda: gia.transduction.cmd(fanin_sort=2),
        ),
        (lambda ntk, exe: gia.transtoch(ntk, restarts=2, binary=exe), lambda: gia.transtoch.cmd(restarts=2)),
        (lambda ntk, exe: gia.if_(ntk, cut_size=4, binary=exe), lambda: gia.if_.cmd(cut_size=4)),
    ],
    ids=["balance", "resub", "dc2", "syn2", "syn3", "syn4", "fraig", "deepsyn", "transduction", "transtoch", "if"],
)
@requires_posix
def test_a_gia_call_issues_its_command_through_the_gia_transfer(
    call: Callable[[Aig, Path], object],
    build: Callable[[], Command],
    and_aig: Aig,
    fake_abc: Callable[[str], Path],
) -> None:
    """A `&`-space call must send what it built, and reach ABC through `&read`.

    Against the classic store the command would silently see nothing.

    Args:
        call: Invokes the wrapper under test with a network and a binary.
        build: Builds the command the same options are expected to produce.
        and_aig: A minimal two-input AND network.
        fake_abc: Factory for the stand-in ABC executable.
    """
    shim = fake_abc(_FAILING)
    script = _command_for(lambda: call(and_aig, shim))

    assert f"; {build()}; " in script
    # Not anchored to the start: a resource file registered via AIGVERSE_ABC_RC
    # prepends a `source` step to what ABC is actually asked to run.
    assert "&read in.aig" in script
    assert "read_aiger" not in script
    assert script.endswith(("&write -n out.aig", "&put; write_blif out.blif"))


def test_a_call_rejects_an_out_of_range_option_before_it_needs_abc(
    and_aig: Aig,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A bad option must be a `ValueError` even where no ABC is installed, which
    only holds while the call builds its command before resolving a binary.

    Args:
        and_aig: A minimal two-input AND network.
        monkeypatch: Used to hide any installed ABC.
    """
    monkeypatch.delenv("AIGVERSE_ABC", raising=False)
    monkeypatch.setenv("PATH", "")

    with pytest.raises(ValueError, match="max_support must be between 1 and 15"):
        refactor(and_aig, max_support=0)


_WRAPPERS = {
    "if_": if_,
    "balance": balance,
    "rewrite": rewrite,
    "refactor": refactor,
    "resub": resub,
    "orchestrate": orchestrate,
    "gia.balance": gia.balance,
    "gia.if_": gia.if_,
    "gia.resub": gia.resub,
    "gia.dc2": gia.dc2,
    "gia.syn2": gia.syn2,
    "gia.syn3": gia.syn3,
    "gia.syn4": gia.syn4,
    "gia.fraig": gia.fraig,
    "gia.deepsyn": gia.deepsyn,
    "gia.transduction": gia.transduction,
    "gia.transtoch": gia.transtoch,
}


@pytest.mark.parametrize("wrapper", _WRAPPERS.values(), ids=_WRAPPERS)
def test_a_call_offers_exactly_the_options_its_command_builds(wrapper: CommandWrapper) -> None:
    """A call forwards its options to `cmd()` by hand, so the two signatures must
    agree, apart from the network and the run parameters, or an option added to one
    side is silently unreachable from the other.

    Args:
        wrapper: The wrapper under test.
    """
    assert callable(wrapper)
    call = inspect.signature(wrapper).parameters
    build = inspect.signature(wrapper.cmd).parameters

    forwarded = set(call) - {"ntk", "verbose", "binary"}
    # deepsyn's `timeout` is an ABC switch; everywhere else it is the run limit
    if "timeout" not in build:
        forwarded.discard("timeout")
    assert set(build) == forwarded
    for name, parameter in build.items():
        assert parameter.default == call[name].default, name


@pytest.mark.parametrize("name", _WRAPPERS)
def test_a_wrapper_reprs_as_its_public_name(name: str) -> None:
    """A wrapper shows up in a traceback or a recipe table by the name it is reached
    by, not by an object address.

    Args:
        name: The wrapper's name below `aigverse.abc`.
    """
    wrapper = _WRAPPERS[name]
    assert isinstance(wrapper, CommandWrapper)
    assert repr(wrapper) == f"aigverse.abc.{name}"


@pytest.mark.parametrize(
    "name",
    [
        *(name for name in _WRAPPERS if not name.endswith("if_")),
        *("resyn", "resyn2", "resyn3", "resyn2rs", "compress", "compress2", "compress2rs", "dc2", "stats", "gia.stats"),
    ],
)
def test_aig_only_functions_reject_klut_input(name: str, named_klut_basic: NamedKlut, tmp_path: Path) -> None:
    """Only the mappers and the raw entry points take a k-LUT network.

    Args:
        name: The function's name below `aigverse.abc`.
        named_klut_basic: A small k-LUT network.
        tmp_path: Holds no ABC, so the rejection must come before discovery.
    """
    with pytest.raises(TypeError, match="expected an Aig, got NamedKlut"):
        attrgetter(name)(abc)(named_klut_basic, binary=tmp_path / "missing")
