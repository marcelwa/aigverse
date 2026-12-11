"""LUT mapping and representation transfer through the external ABC bridge."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from aigverse import abc, algorithms
from aigverse.networks import Aig, Klut, NamedAig, NamedKlut, SequentialAig

if TYPE_CHECKING:
    from collections.abc import Callable
    from types import ModuleType

# The ABC-free tests stub `subprocess.run` rather than use `fake_abc`, whose shims need
# POSIX executable bits, so they run on every platform.


@pytest.mark.usefixtures("abc_available")
@pytest.mark.parametrize("namespace", [abc, abc.gia], ids=["classic", "gia"])
@pytest.mark.parametrize("named", [False, True])
def test_mapping_round_trip(namespace: ModuleType, named_klut_basic: NamedKlut, *, named: bool) -> None:
    """Mapping keeps function, LUT size, names, and the source network."""
    source = named_klut_basic
    a = source.pi_at(0)
    source.create_pi("unused")
    source.create_xor(a, source.pi_at(2))
    for signal, name in (
        (source.po_at(0), "duplicate"),
        (source.create_not(source.po_at(0)), "negated"),
        (a, "direct"),
        (source.get_constant(False), "zero"),
        (source.get_constant(True), "one"),
    ):
        source.create_po(signal, name)
    if not named:
        source = Klut(source)
    before = algorithms.simulate(source)
    original_size = source.size
    aig = algorithms.convert_klut_to_aig(source)
    mapped = namespace.if_(aig, cut_size=2)
    remapped = namespace.if_(source, cut_size=2)
    scripted = namespace.run_script(source, namespace.if_.cmd(cut_size=2), output_type="klut")
    for result in (mapped, remapped, scripted):
        assert type(result) is (NamedKlut if named else Klut)
        assert algorithms.equivalence_checking(aig, result) is True
        assert algorithms.simulate(result) == before
        assert all(result.fanin_size(node) <= 2 for node in result.gates())
        if named:
            assert [result.get_name(result.pi_at(i)) for i in range(3)] == ["a", "b", "unused"]
            assert [result.get_output_name(i) for i in range(6)] == [
                "out",
                "duplicate",
                "negated",
                "direct",
                "zero",
                "one",
            ]
    assert source.size == original_size
    assert algorithms.simulate(source) == before


@pytest.mark.usefixtures("abc_available")
@pytest.mark.parametrize("mapper", [abc.if_, abc.gia.if_], ids=["classic", "gia"])
def test_mapping_named_return_types(mapper: abc.If | abc.gia.If, named_klut_basic: NamedKlut) -> None:
    """Names resembling ABC-generated identifiers survive mapping."""
    named_klut_basic.set_name(named_klut_basic.pi_at(0), "new_n3")
    named_klut_basic.set_name(named_klut_basic.pi_at(1), "pi0")
    named_klut_basic.set_output_name(0, "n1")
    named_klut_basic.create_po(named_klut_basic.po_at(0), "po0")
    named_klut_basic.create_po(named_klut_basic.get_constant(False), "[0]")
    mapped: NamedKlut = mapper(algorithms.convert_klut_to_aig(named_klut_basic))
    remapped: NamedKlut = mapper(named_klut_basic)
    for result in (mapped, remapped):
        assert [result.get_name(n) for n in result.pis()] == ["new_n3", "pi0"]
        assert [result.get_output_name(i) for i in range(result.num_pos)] == ["n1", "po0", "[0]"]
        assert algorithms.simulate(result) == algorithms.simulate(named_klut_basic)


@pytest.mark.usefixtures("abc_available")
@pytest.mark.parametrize("namespace", [abc, abc.gia], ids=["classic", "gia"])
def test_lut_batch_keeps_input_order_and_namedness(
    namespace: ModuleType, and_aig: Aig, named_klut_basic: NamedKlut
) -> None:
    """A LUT batch returns results in input order, each as named as its input."""
    results = namespace.run_many([and_aig, named_klut_basic], namespace.if_.cmd(), output_type="klut", jobs=2)
    assert [type(result) for result in results] == [Klut, NamedKlut]
    assert all(algorithms.equivalence_checking(and_aig, result) for result in results)


@pytest.mark.usefixtures("abc_available")
@pytest.mark.parametrize(("namespace", "command"), [(abc, "strash"), (abc.gia, "&st")])
@pytest.mark.parametrize("named", [False, True])
def test_lut_input_can_explicitly_unmap_to_aig(
    namespace: ModuleType, command: str, named_klut_basic: NamedKlut, *, named: bool
) -> None:
    """LUT input comes back as an AIG once a script unmaps it."""
    source = named_klut_basic if named else Klut(named_klut_basic)
    result = namespace.run_script(source, command)
    assert type(result) is (NamedAig if named else Aig)
    assert algorithms.equivalence_checking(source, result) is True
    if named:
        assert result.get_name(result.make_signal(result.pi_at(0))) == "a"
        assert result.get_output_name(0) == "out"


@pytest.mark.usefixtures("abc_available")
@pytest.mark.parametrize(("namespace", "command"), [(abc.gia, "&ps"), (abc.gia, "&b"), (abc, "print_stats")])
@pytest.mark.parametrize("named", [False, True])
def test_default_aig_output_follows_native_store_behavior(
    namespace: ModuleType, command: str, named_klut_basic: NamedKlut, *, named: bool
) -> None:
    """Without unmapping, only the GIA store can write LUT input back as an AIG."""
    source = named_klut_basic if named else Klut(named_klut_basic)
    if namespace is abc:
        with pytest.raises(abc.AbcExecutionError, match="structurally hashed"):
            namespace.run_script(source, command)
        return
    result = namespace.run_script(source, command)
    assert type(result) is (NamedAig if named else Aig)
    assert algorithms.equivalence_checking(source, result) is True
    if named:
        assert [result.get_name(result.make_signal(result.pi_at(i))) for i in range(2)] == ["a", "b"]
        assert result.get_output_name(0) == "out"


@pytest.mark.parametrize(
    ("namespace", "lut_input", "read_command"),
    [
        (abc, False, "read_aiger in.aig"),
        (abc.gia, False, "&read in.aig"),
        (abc, True, "read_blif in.blif"),
        (abc.gia, True, "read_blif in.blif; &get -m -n"),
    ],
)
@pytest.mark.parametrize(
    ("output_type", "classic_write", "gia_write"),
    [
        ("aig", "write_aiger -s out.aig", "&write -n out.aig"),
        ("klut", "write_blif out.blif", "&put; write_blif out.blif"),
    ],
)
def test_transfer_commands_without_abc(
    namespace: ModuleType,
    read_command: str,
    output_type: str,
    classic_write: str,
    gia_write: str,
    and_aig: Aig,
    named_klut_basic: NamedKlut,
    monkeypatch: pytest.MonkeyPatch,
    *,
    lut_input: bool,
) -> None:
    """Each input type and output selector picks its own read and write commands."""
    from aigverse.io import read_aiger_into_aig, read_blif_into_klut, write_aiger, write_blif

    source = named_klut_basic if lut_input else and_aig
    write_command = classic_write if namespace is abc else gia_write
    monkeypatch.delenv("AIGVERSE_ABC_RC", raising=False)

    def transfer(argv: list[str], *, cwd: str, **_kwargs: object) -> subprocess.CompletedProcess[str]:
        assert argv[-1] == f"{read_command}; version; {write_command}"
        transferred = (
            read_blif_into_klut(Path(cwd, "in.blif")) if lut_input else read_aiger_into_aig(Path(cwd, "in.aig"))
        )
        assert algorithms.equivalence_checking(source, transferred) is True
        if output_type == "klut":
            write_blif(named_klut_basic, Path(cwd, "out.blif"))
        else:
            write_aiger(algorithms.convert_klut_to_aig(named_klut_basic), Path(cwd, "out.aig"))
        return subprocess.CompletedProcess(argv, 0, "")

    monkeypatch.setattr(subprocess, "run", transfer)
    result = namespace.run_script(source, "version", output_type=output_type, binary=sys.executable)
    assert isinstance(result, Klut if output_type == "klut" else Aig)
    assert algorithms.equivalence_checking(source, result) is True


@pytest.mark.parametrize("namespace", [abc, abc.gia], ids=["classic", "gia"])
@pytest.mark.parametrize("output_type", ["lut", "", None, 1, []])
def test_output_selector_is_checked_before_discovery(
    namespace: ModuleType, output_type: object, and_aig: Aig, tmp_path: Path
) -> None:
    """An invalid selector fails before ABC is looked up, even for an empty batch."""
    with pytest.raises(ValueError, match="output_type"):
        namespace.run_script(and_aig, "balance", output_type=output_type, binary=tmp_path / "missing")
    with pytest.raises(ValueError, match="output_type"):
        namespace.run_many([], "balance", output_type=output_type, binary=tmp_path / "missing")


@pytest.mark.parametrize("namespace", [abc, abc.gia], ids=["classic", "gia"])
def test_mapping_rejects_sequential_before_discovery(namespace: ModuleType, and_aig: Aig, tmp_path: Path) -> None:
    """LUT output for a sequential network fails before ABC is looked up."""
    sequential = SequentialAig()
    with pytest.raises(ValueError, match="combinational"):
        namespace.if_(sequential, binary=tmp_path / "missing")
    with pytest.raises(ValueError, match="combinational"):
        namespace.run_many([and_aig, sequential], "if", output_type="klut", binary=tmp_path / "missing")


@pytest.mark.parametrize("namespace", [abc, abc.gia], ids=["classic", "gia"])
def test_lut_output_reports_invalid_blif(namespace: ModuleType, and_aig: Aig, monkeypatch: pytest.MonkeyPatch) -> None:
    """Unreadable BLIF output is an ABC execution error."""

    def corrupt(argv: list[str], *, cwd: str, **_kwargs: object) -> subprocess.CompletedProcess[str]:
        Path(cwd, "out.blif").write_text("not a BLIF model", encoding="utf-8")
        return subprocess.CompletedProcess(argv, 0, "")

    monkeypatch.setattr(subprocess, "run", corrupt)
    with pytest.raises(abc.AbcExecutionError, match="could not read"):
        namespace.run_script(and_aig, "if", output_type="klut", binary=sys.executable)


@pytest.mark.parametrize("message", ["FPGA mapping has failed.", 'Current AIG has mapping. Run "&st".'])
def test_failed_mapping_cannot_return_a_stale_network(
    message: str, named_klut_basic: NamedKlut, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A reported mapping failure wins over an output file left behind."""
    from aigverse.io import write_blif

    def stale(argv: list[str], *, cwd: str, **_kwargs: object) -> subprocess.CompletedProcess[str]:
        write_blif(named_klut_basic, Path(cwd, "out.blif"))
        return subprocess.CompletedProcess(argv, 0, message)

    monkeypatch.setattr(subprocess, "run", stale)
    with pytest.raises(abc.AbcExecutionError, match="ABC reported an error"):
        abc.run_script(named_klut_basic, "if", output_type="klut", binary=sys.executable)


@pytest.mark.parametrize(
    "call",
    [
        abc.balance,
        abc.resyn,
        abc.resyn2,
        abc.resyn3,
        abc.compress,
        abc.compress2,
        abc.resyn2rs,
        abc.compress2rs,
        abc.dc2,
        abc.gia.dc2,
        abc.stats,
        abc.gia.stats,
    ],
    ids=[
        "balance",
        "resyn",
        "resyn2",
        "resyn3",
        "compress",
        "compress2",
        "resyn2rs",
        "compress2rs",
        "dc2",
        "gia-dc2",
        "stats",
        "gia-stats",
    ],
)
def test_existing_aig_wrappers_keep_their_input_contract(
    call: Callable[..., object], named_klut_basic: NamedKlut, tmp_path: Path
) -> None:
    """The AIG optimization wrappers still reject k-LUT input."""
    with pytest.raises(TypeError, match="expected an Aig"):
        call(named_klut_basic, binary=tmp_path / "missing")


@pytest.mark.usefixtures("abc_available")
@pytest.mark.parametrize("namespace", [abc, abc.gia], ids=["classic", "gia"])
@pytest.mark.parametrize("network", [Aig, Klut])
@pytest.mark.parametrize("shape", ["constants", "direct", "no_outputs", "empty"])
def test_mapping_zero_gate_networks(namespace: ModuleType, network: type[Aig | Klut], shape: str) -> None:
    """Gate-free networks map, except a completely empty one, which ABC rejects."""
    source: Any = network()
    if shape == "constants":
        source.create_po(source.get_constant(False))
        source.create_po(source.get_constant(True))
    elif shape in {"direct", "no_outputs"}:
        a = source.create_pi()
        if shape == "direct":
            source.create_po(a)
            source.create_po(source.create_not(a))
    if shape == "empty":
        with pytest.raises(abc.AbcExecutionError):
            namespace.if_(source, timeout=10)
        return
    result = namespace.if_(source)
    assert result.num_pis == source.num_pis
    assert algorithms.simulate(result) == algorithms.simulate(source)


@pytest.mark.usefixtures("abc_available")
@pytest.mark.parametrize("namespace", [abc, abc.gia], ids=["classic", "gia"])
@pytest.mark.parametrize("network", [NamedAig, NamedKlut])
def test_direct_output_can_share_its_input_name(namespace: ModuleType, network: type[NamedAig | NamedKlut]) -> None:
    """An output driven directly by an input may carry that input's name."""
    source: Any = network()
    source.create_po(source.create_pi("shared"), "shared")
    result = namespace.if_(source)
    assert result.get_name(result.pi_at(0)) == "shared"
    assert result.get_output_name(0) == "shared"
    assert algorithms.simulate(result) == algorithms.simulate(source)


@pytest.mark.usefixtures("abc_available")
@pytest.mark.parametrize("namespace", [abc, abc.gia], ids=["classic", "gia"])
@pytest.mark.parametrize(("cut_size", "cut_limit"), [(2, 1), (32, 4095)])
def test_mapping_numeric_boundaries_match_native_abc(
    namespace: ModuleType, and_aig: Aig, cut_size: int, cut_limit: int
) -> None:
    """ABC accepts both ends of the validated option ranges."""
    result = namespace.if_(and_aig, cut_size=cut_size, cut_limit=cut_limit)
    assert algorithms.equivalence_checking(and_aig, result) is True


@pytest.mark.usefixtures("abc_available")
@pytest.mark.parametrize(("namespace", "prefix"), [(abc, "if"), (abc.gia, "&if")])
@pytest.mark.parametrize("options", ["-K 1", "-K 33", "-C 0", "-C 4096"])
def test_invalid_native_mapping_limits_report_an_abc_error(
    namespace: ModuleType, and_aig: Aig, prefix: str, options: str
) -> None:
    """ABC itself rejects the values just outside the validated ranges."""
    with pytest.raises(abc.AbcExecutionError, match="Incorrect"):
        namespace.run_script(and_aig, f"{prefix} {options}", output_type="klut")


@pytest.mark.usefixtures("abc_available")
@pytest.mark.parametrize("namespace", [abc, abc.gia], ids=["classic", "gia"])
@pytest.mark.parametrize("network", [NamedAig, NamedKlut])
def test_duplicate_output_labels_report_native_abc_failure(
    namespace: ModuleType, network: type[NamedAig | NamedKlut]
) -> None:
    """Repeated output labels fail inside ABC."""
    source: Any = network()
    gate = source.create_and(source.create_pi("a"), source.create_pi("b"))
    source.create_po(gate, "duplicate")
    source.create_po(gate, "duplicate")
    with pytest.raises(abc.AbcExecutionError):
        namespace.if_(source, timeout=10)


@pytest.mark.parametrize("namespace", [abc, abc.gia], ids=["classic", "gia"])
def test_lut_input_reaches_binary_discovery(namespace: ModuleType, named_klut_basic: NamedKlut, tmp_path: Path) -> None:
    """LUT input passes every guard and fails only on the missing binary."""
    with pytest.raises(abc.AbcNotFoundError):
        namespace.if_(named_klut_basic, binary=tmp_path / "missing")


@pytest.mark.usefixtures("abc_available")
@pytest.mark.parametrize("namespace", [abc, abc.gia], ids=["classic", "gia"])
@pytest.mark.parametrize("jobs", [1, 2])
def test_lut_batches_return_failures_in_place(namespace: ModuleType, and_aig: Aig, jobs: int) -> None:
    """A failed LUT batch item is returned in place when exceptions are collected."""
    results = namespace.run_many(
        [Aig(), and_aig], namespace.if_.cmd(), output_type="klut", jobs=jobs, return_exceptions=True, timeout=10
    )
    assert isinstance(results[0], abc.AbcExecutionError)
    assert isinstance(results[1], Klut)
    assert algorithms.equivalence_checking(and_aig, results[1]) is True
