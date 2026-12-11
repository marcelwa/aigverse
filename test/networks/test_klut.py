from __future__ import annotations

import copy
import gc
from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

import pytest

from aigverse.networks import DepthKlut, FanoutKlut, Klut, NamedKlut
from aigverse.utils import TruthTable

if TYPE_CHECKING:
    from collections.abc import Callable


def test_constants_and_arbitrary_lut() -> None:
    ntk = Klut()
    assert ntk.nodes() == [0, 1]
    assert not ntk
    assert ntk.get_constant(False) == 0
    assert ntk.get_constant(True) == 1
    assert ntk.constant_value(1)
    assert ntk.node_function(0).is_const0()
    assert ntk.node_function(1).get_bit(0)
    a, b = ntk.create_pi(), ntk.create_pi()
    assert ntk
    table = TruthTable(2)
    table.create_from_binary_string("0010")
    gate = ntk.create_node([a, b], table)
    ntk.create_po(gate)
    assert isinstance(gate, int)
    assert ntk.get_node(gate) == ntk.make_signal(gate) == gate
    assert ntk.node_to_index(gate) == ntk.index_to_node(gate) == gate
    assert ntk.is_constant(0)
    assert not ntk.is_constant(gate)
    assert ntk.is_pi(a)
    assert not ntk.is_pi(gate)
    assert repr(ntk) == "Klut(pis=2, pos=1, gates=1, size=5)"
    assert ntk.fanins(gate) == [a, b]
    assert ntk.node_function(gate) == table
    assert ntk.create_node([a, b], table) == gate
    assert ntk.nodes() == list(ntk) == list(range(ntk.size))
    assert ntk.pis() == [a, b]
    assert ntk.pos() == [gate]
    assert ntk.gates() == [gate]
    assert ntk.po_index(gate) == 0
    assert ntk.fanin_size(gate) == 2
    assert ntk.fanout_size(gate) == 1
    assert ntk.is_function(gate)
    assert not ntk.is_complemented(gate)
    table.clear()
    returned = ntk.node_function(gate)
    returned.clear()
    assert ntk.node_function(gate).to_binary() == "0010"
    assert ntk.create_node([], TruthTable(0)) == 0


@pytest.mark.parametrize(
    ("operation", "arity", "expected"),
    [
        ("create_not", 1, "01"),
        ("create_and", 2, "1000"),
        ("create_nand", 2, "0111"),
        ("create_or", 2, "1110"),
        ("create_xor", 2, "0110"),
        ("create_lt", 2, "0100"),
        ("create_le", 2, "1101"),
        ("create_maj", 3, "11101000"),
        ("create_ite", 3, "11011000"),
        ("create_xor3", 3, "10010110"),
    ],
)
def test_construction_helpers(operation: str, arity: int, expected: str) -> None:
    ntk = Klut()
    inputs = [ntk.create_pi() for _ in range(arity)]
    gate = getattr(ntk, operation)(*inputs)
    assert ntk.fanins(gate) == inputs
    assert ntk.node_function(gate).to_binary() == expected


def test_nary_and_buffer(named_klut_basic: NamedKlut) -> None:
    ntk = named_klut_basic
    assert ntk.create_buf(ntk.pi_at(0)) == ntk.pi_at(0)
    assert ntk.create_nary_and(ntk.pis()) == ntk.po_at(0)
    assert ntk.create_nary_and([]) == 1
    assert ntk.create_nary_or([]) == ntk.create_nary_xor([]) == 0


@pytest.mark.parametrize("invalid", [7, 2**32])
@pytest.mark.parametrize(
    "method",
    [
        "get_node",
        "make_signal",
        "node_to_index",
        "index_to_node",
        "is_complemented",
        "pi_at",
        "po_at",
        "po_index",
        "create_po",
        "create_not",
        "fanins",
        "node_function",
        "fanin_size",
        "fanout_size",
        "is_constant",
        "constant_value",
        "is_pi",
        "is_function",
        "get_name",
        "has_name",
        "get_output_name",
        "has_output_name",
    ],
)
def test_full_width_handles_are_checked(method: str, invalid: int, named_klut_basic: NamedKlut) -> None:
    with pytest.raises(IndexError):
        getattr(named_klut_basic, method)(invalid)


def test_invalid_construction(named_klut_basic: NamedKlut) -> None:
    ntk = named_klut_basic
    with pytest.raises(ValueError, match="variable count"):
        ntk.create_node(ntk.pis(), TruthTable(1))
    with pytest.raises(ValueError, match="32"):
        ntk.create_node([0] * 33, TruthTable(0))
    with pytest.raises(IndexError):
        ntk.create_node([2**32], TruthTable(1))
    for invalid in (-1, 2**64):
        with pytest.raises(TypeError):
            ntk.create_node([invalid], TruthTable(1))
    with pytest.raises(IndexError):
        ntk.create_and(ntk.pi_at(0), 2**32)
    with pytest.raises(IndexError):
        ntk.create_nary_xor([0, 2**32])
    with pytest.raises(TypeError):
        ntk.create_not(~ntk.pi_at(0))
    with pytest.raises(ValueError, match="constant"):
        ntk.constant_value(ntk.pi_at(0))
    with pytest.raises(ValueError, match="primary output"):
        ntk.po_index(ntk.pi_at(0))
    assert -1 not in ntk
    assert 2**100 not in ntk
    assert "0" not in ntk
    assert ntk.pi_at(0) in ntk


@pytest.mark.parametrize("view_type", [Klut, NamedKlut, DepthKlut, FanoutKlut])
@pytest.mark.parametrize("copier", [lambda ntk: ntk.clone(), copy.copy, copy.deepcopy])
def test_copies_are_independent(
    view_type: type[Klut], copier: Callable[[Klut], Klut], named_klut_basic: NamedKlut
) -> None:
    original = view_type(named_klut_basic)
    cloned = copier(original)
    assert type(cloned) is view_type
    gate = original.po_at(0)
    cloned.create_po(cloned.create_not(gate))
    assert original.num_gates == 1
    assert original.num_pos == 1
    assert cloned.num_gates == 2
    assert cloned.num_pos == 2
    del original
    gc.collect()
    if isinstance(cloned, NamedKlut):
        assert cloned.get_network_name() == "top"
        assert cloned.get_name(cloned.pi_at(0)) == "a"
        assert cloned.get_output_name(0) == "out"
    if isinstance(cloned, DepthKlut):
        cloned.update_levels()
        assert cloned.level(gate) == 1
        assert cloned.num_levels == 2
    if isinstance(cloned, FanoutKlut):
        assert cloned.fanouts(gate) == [cloned.po_at(1)]


@pytest.mark.parametrize("view_type", [NamedKlut, DepthKlut, FanoutKlut])
def test_view_constructor_shares_storage(view_type: type[Klut], named_klut_basic: NamedKlut) -> None:
    view = view_type(named_klut_basic)
    new_input = named_klut_basic.create_pi()
    assert view.pi_at(2) == new_input
    assert Klut(view).size == view.size


def test_view_handle_validation(named_klut_basic: NamedKlut) -> None:
    ntk = named_klut_basic
    with pytest.raises(IndexError):
        ntk.set_name(2**32, "invalid")
    with pytest.raises(IndexError):
        ntk.set_output_name(2**32, "invalid")
    with pytest.raises(IndexError):
        DepthKlut(ntk).level(2**32)
    with pytest.raises(IndexError):
        FanoutKlut(ntk).fanouts(2**32)


def test_gate_classification_with_interleaved_inputs() -> None:
    ntk = Klut()
    a = ntk.create_pi()
    first = ntk.create_not(a)
    b = ntk.create_pi()
    second = ntk.create_and(first, b)
    assert ntk.gates() == [first, second]
    assert [n for n in ntk if ntk.is_pi(n)] == [a, b]
    assert [n for n in ntk if ntk.is_function(n)] == ntk.gates()


def test_depth_levels_and_critical_path() -> None:
    ntk = DepthKlut()
    a = ntk.create_pi()
    ntk.create_po(a)
    assert ntk.is_on_critical_path(a)
    b = ntk.create_pi()
    gate = ntk.create_and(a, b)
    dangling = ntk.create_not(ntk.create_not(gate))
    ntk.update_levels()
    assert (ntk.level(b), ntk.level(gate), ntk.level(dangling), ntk.num_levels) == (0, 1, 3, 0)
    assert not ntk.is_on_critical_path(dangling)
    assert ntk.level(dangling) == 3
    ntk.create_po(dangling)
    assert ntk.num_levels == 3
    assert ntk.is_on_critical_path(gate)


def test_depth_views_track_alias_outputs() -> None:
    original = Klut()
    view = DepthKlut(original)
    a = original.create_pi()
    gate = original.create_not(original.create_not(a))
    unused = original.create_pi()
    original.create_po(gate)
    with ThreadPoolExecutor(4) as pool:
        assert list(pool.map(view.is_on_critical_path, [a, gate, unused] * 16)) == [True, True, False] * 16
    assert view.num_levels == 0
    dangling = original.create_not(gate)
    rebuilt = DepthKlut(view)
    assert view.level(dangling) == rebuilt.level(dangling) == view.clone().level(dangling) == 3
    assert rebuilt.num_levels == 2
    rebuilt.create_po(dangling)
    assert (rebuilt.num_levels, view.num_levels) == (3, 0)
    view.update_levels()
    assert view.num_levels == 3


def test_fanout_lists() -> None:
    original = FanoutKlut()
    a = original.create_pi()
    view = FanoutKlut(original)
    original.create_po(a)
    repeated = original.create_and(a, a)
    gate = view.create_not(a)
    trailing = original.create_pi()
    for driver in (gate, trailing, 0):
        original.create_po(driver)
    view.update_fanout()
    assert view.fanouts(a) == original.fanouts(a) == [repeated, gate]
    assert [view.fanouts(n) for n in (repeated, gate, trailing, 0)] == [[], [], [], []]
    del view
    gc.collect()
    later = original.create_or(trailing, gate)
    assert original.fanouts(trailing) == original.fanouts(gate) == [later]
    assert original.clone().fanouts(a) == [repeated, gate]


def test_named_copies_keep_names(named_klut_basic: NamedKlut) -> None:
    ntk = named_klut_basic
    unnamed = ntk.create_pi()
    ntk.create_po(unnamed)
    view = NamedKlut(ntk)
    cloned = ntk.clone()
    ntk.set_name(ntk.pi_at(0), "renamed")
    extra = ntk.create_pi("extra")
    for named in (view, cloned):
        assert named.get_name(named.pi_at(0)) == "a"
        assert not named.has_name(unnamed)
        assert named.get_output_name(0) == "out"
        assert not named.has_output_name(1)
    assert view.pi_at(3) == extra
    assert cloned.num_pis == 3
    assert not view.has_name(extra)
    with pytest.raises(IndexError):
        view.get_name(extra)
