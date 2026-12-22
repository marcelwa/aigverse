from __future__ import annotations

import copy
import gc
from typing import TYPE_CHECKING

import pytest

from aigverse.algorithms import aig_resubstitution
from aigverse.networks import Aig, DepthAig

if TYPE_CHECKING:
    from aigverse.networks import AigSignal


def test_depth_aig() -> None:
    aig = DepthAig()

    assert hasattr(aig, "num_levels")
    assert hasattr(aig, "level")
    assert hasattr(aig, "is_on_critical_path")
    assert hasattr(aig, "update_levels")
    assert hasattr(aig, "create_po")

    # Create primary inputs
    x1 = aig.create_pi()
    x2 = aig.create_pi()
    x3 = aig.create_pi()

    assert aig.num_levels == 0

    # Create AND gates
    n4 = aig.create_and(~x1, x2)
    n5 = aig.create_and(x1, n4)
    n6 = aig.create_and(x3, n5)
    n7 = aig.create_and(n4, x2)
    n8 = aig.create_and(~n5, ~n7)
    n9 = aig.create_and(~n8, n4)

    # Create primary outputs
    aig.create_po(n6)
    aig.create_po(n9)

    # Check the depth of the AIG
    assert aig.num_levels == 4

    assert aig.level(aig.get_node(x1)) == 0
    assert aig.level(aig.get_node(x2)) == 0
    assert aig.level(aig.get_node(x3)) == 0
    assert aig.level(aig.get_node(n4)) == 1
    assert aig.level(aig.get_node(n5)) == 2
    assert aig.level(aig.get_node(n6)) == 3
    assert aig.level(aig.get_node(n7)) == 2
    assert aig.level(aig.get_node(n8)) == 3
    assert aig.level(aig.get_node(n9)) == 4

    # Copy constructor
    aig2 = DepthAig(aig)

    assert aig2.num_levels == 4


def test_depth_aig_repr(depth_aig_single_and: tuple[DepthAig, AigSignal]) -> None:
    aig, _ = depth_aig_single_and

    assert repr(aig) == "DepthAig(pis=2, pos=1, gates=1, depth=1)"


def test_depth_aig_clone_and_copy_preserve_wrapper_type(depth_aig_single_and: tuple[DepthAig, AigSignal]) -> None:
    aig, gate = depth_aig_single_and
    dangling = aig.get_node(aig.create_and(gate, aig.make_signal(aig.pi_at(1))))

    cloned = aig.clone()
    shallow = copy.copy(aig)
    deep = copy.deepcopy(aig)

    for candidate in (cloned, shallow, deep):
        assert isinstance(candidate, DepthAig)
        assert candidate.num_levels == 1
        assert candidate.level(candidate.get_node(gate)) == 1
        assert candidate.level(dangling) == 2
        candidate.create_po(candidate.create_and(gate, ~candidate.make_signal(candidate.pi_at(0))))
        assert candidate.num_levels == 2
    assert aig.num_levels == 1
    assert aig.num_pos == 1

    # Copies must outlive their source; views keep theirs alive.
    source = aig.clone()
    cloned = source.clone()
    del source
    view = DepthAig(aig.clone())
    gc.collect()
    for candidate in (cloned, view):
        assert candidate.level(dangling) == 2
        candidate.create_po(candidate.create_and(gate, ~candidate.make_signal(candidate.pi_at(1))))
        assert candidate.num_levels == 2


def test_depth_aig_clone_levels_fresh_inputs() -> None:
    aig = DepthAig()
    for _ in range(2000):
        aig.create_pi()

    cloned = aig.clone()

    assert not any(cloned.level(n) for n in cloned.nodes())


def test_depth_aig_covers_nodes_outside_output_cones() -> None:
    aig = Aig()
    a, b, c = (aig.create_pi() for _ in range(3))
    cone = aig.create_and(aig.create_and(a, b), c)

    depth = DepthAig(aig)

    assert depth.level(depth.get_node(cone)) == 2
    depth.create_po(cone)
    assert depth.num_levels == 2


def test_depth_aig_levels_rewired_dangling_gates() -> None:
    aig = Aig()
    a, b, c = (aig.create_pi() for _ in range(3))
    top = aig.create_and(aig.create_and(~aig.create_and(~a, ~b), ~b), c)

    # The replacement fanin of the dangling gate is created after it.
    aig_resubstitution(aig, inplace=True)

    assert any(aig.get_node(f) > aig.get_node(top) for f in aig.fanins(aig.get_node(top)))
    assert DepthAig(aig).level(aig.get_node(top)) == 2


def test_depth_aig_new_nodes_have_no_stale_metadata(depth_aig_single_and: tuple[DepthAig, AigSignal]) -> None:
    aig, gate = depth_aig_single_and
    fresh = [aig.create_pi() for _ in range(2000)]

    assert not any(aig.level(aig.get_node(pi)) for pi in fresh)
    top = aig.create_and(gate, fresh[-1])
    aig.create_po(top)
    assert aig.num_levels == 2
    assert not aig.is_on_critical_path(aig.get_node(top))
    aig.update_levels()
    assert aig.is_on_critical_path(aig.get_node(top))


def test_depth_aig_out_of_range_node_raises(depth_aig_single_and: tuple[DepthAig, AigSignal]) -> None:
    aig, _ = depth_aig_single_and
    out_of_range_node = aig.size

    with pytest.raises(IndexError):
        aig.level(out_of_range_node)
    with pytest.raises(IndexError):
        aig.is_on_critical_path(out_of_range_node)
