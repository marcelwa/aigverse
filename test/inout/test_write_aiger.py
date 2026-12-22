from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from aigverse.algorithms import aig_resubstitution, equivalence_checking, sop_refactoring
from aigverse.generators import random_aig
from aigverse.io import read_aiger_into_aig, read_aiger_into_sequential_aig, write_aiger
from aigverse.networks import Aig, NamedAig, SequentialAig

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path


def test_write_aiger(three_input_and_chain_aig: Aig, tmp_path: Path) -> None:
    aig_path = tmp_path / "test.aig"
    write_aiger(three_input_and_chain_aig, str(aig_path))

    aig2 = read_aiger_into_aig(str(aig_path))

    assert aig2.size == 7
    assert aig2.nodes() == list(range(7))
    assert aig2.num_gates == 3
    assert aig2.gates() == [4, 5, 6]
    assert aig2.pis() == [1, 2, 3]


def test_canonical_network_is_written_as_is(tmp_path: Path) -> None:
    aig = Aig()
    a, b = aig.create_pi(), aig.create_pi()
    aig.create_and(a, b)  # dangling, and kept because the network needs no renumbering
    aig.create_po(aig.create_and(a, ~b))

    aig_path = tmp_path / "test.aig"
    write_aiger(aig, aig_path)

    assert aig_path.read_bytes() == b"aig 4 2 0 1 2\n8\n\x02\x02\x03\x03c"


def test_input_created_after_gate(tmp_path: Path) -> None:
    aig = Aig()
    a, b = aig.create_pi(), aig.create_pi()
    gate = aig.create_and(a, b)
    c = aig.create_pi()
    aig.create_po(aig.create_and(gate, ~c))

    aig_path = tmp_path / "test.aig"
    write_aiger(aig, aig_path)

    assert equivalence_checking(aig, read_aiger_into_aig(aig_path)) is True
    assert aig.pis() == [1, 2, 4]


def test_named_input_created_after_gate(tmp_path: Path) -> None:
    aig = NamedAig()
    a, b = aig.create_pi("a"), aig.create_pi()
    gate = aig.create_and(a, b)
    aig.set_name(gate, "gate")
    c = aig.create_pi("c")
    aig.create_po(aig.create_and(gate, ~c), "f")
    aig.create_po(gate)
    aig.create_po(~c, "g")

    aig_path = tmp_path / "test.aig"
    write_aiger(aig, aig_path)
    restored = read_aiger_into_aig(aig_path)

    assert equivalence_checking(aig, restored) is True
    pis = [restored.make_signal(n) for n in restored.pis()]
    assert [restored.get_name(s) if restored.has_name(s) else None for s in pis] == ["a", None, "c"]
    assert [restored.get_output_name(i) if restored.has_output_name(i) else None for i in range(3)] == ["f", None, "g"]


def test_register_created_after_gate(tmp_path: Path) -> None:
    aig = SequentialAig()
    a, b = aig.create_pi(), aig.create_pi()
    gate = aig.create_and(a, b)
    r0, r1 = aig.create_ro(), aig.create_ro()
    aig.create_po(aig.create_and(gate, r0))
    aig.create_ri(~aig.create_and(gate, r1))
    aig.create_ri(r0)
    for index, init in enumerate((1, 0)):
        register = aig.register_at(index)
        register.init = init
        aig.set_register(index, register)

    aig_path = tmp_path / "test.aig"
    write_aiger(aig, aig_path)
    restored = read_aiger_into_sequential_aig(aig_path)

    assert (restored.num_pis, restored.num_pos, restored.num_registers) == (2, 1, 2)
    assert [restored.register_at(i).init for i in range(2)] == [1, 0]
    # The plain copies expose register outputs and inputs as further PIs and POs.
    assert equivalence_checking(Aig(aig), Aig(restored)) is True


@pytest.mark.parametrize("network_type", [Aig, NamedAig, SequentialAig])
@pytest.mark.parametrize("optimize", [aig_resubstitution, sop_refactoring])
def test_network_optimized_in_place(
    network_type: type[Aig], optimize: Callable[..., Aig | None], tmp_path: Path
) -> None:
    source = random_aig(num_pis=6, num_gates=80, seed=1)
    aig = network_type()
    signals = {0: aig.get_constant(False)}
    signals.update((n, aig.create_pi()) for n in source.pis())
    for gate in source.gates():
        fanins = [signals[source.get_node(f)] ^ source.is_complemented(f) for f in source.fanins(gate)]
        signals[gate] = aig.create_and(*fanins)
    for po in source.pos():
        aig.create_po(signals[source.get_node(po)] ^ source.is_complemented(po))

    optimize(aig, inplace=True)
    # Substituted gates leave gaps in the node indices.
    assert aig.gates() != list(range(aig.num_pis + 1, aig.num_pis + 1 + aig.num_gates))

    aig_path = tmp_path / "test.aig"
    write_aiger(aig, aig_path)

    assert equivalence_checking(source, read_aiger_into_aig(aig_path)) is True


def test_output_driven_by_removed_gate(tmp_path: Path) -> None:
    aig = Aig()
    a, b = aig.create_pi(), aig.create_pi()
    gate = aig.create_and(a, b)
    aig.create_po(aig.create_and(gate, ~a))
    aig_resubstitution(aig, inplace=True)
    assert aig.num_gates == 0
    aig.create_po(gate)

    aig_path = tmp_path / "test.aig"
    write_aiger(aig, aig_path)

    expected = Aig()
    a, b = expected.create_pi(), expected.create_pi()
    expected.create_po(expected.get_constant(False))
    expected.create_po(expected.create_and(a, b))
    assert equivalence_checking(expected, read_aiger_into_aig(aig_path)) is True


def test_gate_name_does_not_replace_input_name(tmp_path: Path) -> None:
    aig = NamedAig()
    a, b, p = aig.create_pi("a"), aig.create_pi("b"), aig.create_pi("p")
    removed = aig.create_and(a, b)
    aig.create_po(aig.create_and(removed, ~a))
    aig_resubstitution(aig, inplace=True)
    # Renumbering merges the removed gate with its duplicate, so that `gate` collapses onto `p`.
    gate = aig.create_and(~aig.create_and(removed, ~aig.create_and(a, b)), p)
    aig.set_name(gate, "x" * 3000)
    aig.create_po(gate, "f")

    aig_path = tmp_path / "test.aig"
    write_aiger(aig, aig_path)
    restored = read_aiger_into_aig(aig_path)

    assert [restored.get_name(restored.make_signal(n)) for n in restored.pis()] == ["a", "b", "p"]


def test_unpaired_register_is_rejected(tmp_path: Path) -> None:
    aig = SequentialAig()
    aig.create_po(aig.create_ro())

    aig_path = tmp_path / "test.aig"
    with pytest.raises(ValueError, match="1 register outputs and 0 register inputs"):
        write_aiger(aig, aig_path)
    assert not aig_path.exists()


def test_longest_supported_names(tmp_path: Path) -> None:
    name = "x" * 1019
    aig = NamedAig()
    aig.create_po(aig.create_pi(name), name)

    aig_path = tmp_path / "test.aig"
    write_aiger(aig, aig_path)
    restored = read_aiger_into_aig(aig_path)

    assert restored.get_name(restored.make_signal(restored.pi_at(0))) == name
    assert restored.get_output_name(0) == name


@pytest.mark.parametrize("name", ["x" * 1020, "x" * 1500, "a\nb", "a\rb", "a\0b"])
@pytest.mark.parametrize("kind", ["input", "output"])
def test_unrepresentable_name_is_rejected(name: str, kind: str, tmp_path: Path) -> None:
    aig = NamedAig()
    aig.create_po(aig.create_pi(name if kind == "input" else "a"), name if kind == "output" else "f")

    aig_path = tmp_path / "test.aig"
    with pytest.raises(ValueError, match=f"The name of {kind} 0"):
        write_aiger(aig, aig_path)
    assert not aig_path.exists()
