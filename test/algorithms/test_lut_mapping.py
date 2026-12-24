from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest

from aigverse.algorithms import equivalence_checking, lut_mapping, simulate
from aigverse.generators import ripple_carry_multiplier
from aigverse.networks import Aig, DepthAig, DepthKlut, FanoutAig, Klut, NamedAig, NamedKlut, SequentialAig

if TYPE_CHECKING:
    from typing import Literal

    Algorithm = Literal["heuristic", "classic", "sat", "sat_windowed"]

ALGORITHMS: tuple[Algorithm, ...] = ("heuristic", "classic", "sat", "sat_windowed")


@pytest.mark.parametrize(
    ("algorithm", "compute_truth"),
    [("heuristic", False), ("heuristic", True), ("classic", False), ("sat", False), ("sat_windowed", False)],
)
def test_mapping_removes_non_prefix_support(algorithm: Algorithm, *, compute_truth: bool) -> None:
    """Test that every engine drops LUT inputs the function does not depend on."""
    ntk = Aig()
    a, b = ntk.create_pi(), ntk.create_pi()
    ntk.create_po(ntk.create_or(ntk.create_and(a, b), ntk.create_and(~a, b)))

    mapped = lut_mapping(ntk, algorithm=algorithm, compute_truth=compute_truth)

    assert all(mapped.node_function(n).num_vars() == mapped.fanin_size(n) for n in mapped.gates())
    assert simulate(mapped) == simulate(ntk)
    assert equivalence_checking(ntk, mapped) is True


@pytest.mark.parametrize("algorithm", ALGORITHMS)
@pytest.mark.parametrize("cut_size", [2, 6, 16])
def test_mapping_preserves_function_interface_and_source(
    mapping_aig: NamedAig, algorithm: Algorithm, cut_size: int
) -> None:
    """Test that mapping a NamedAig keeps its function and names and leaves the input unchanged."""
    before = simulate(mapping_aig)
    original_size = mapping_aig.size
    mapped = lut_mapping(mapping_aig, algorithm=algorithm, cut_size=cut_size, cut_limit=1)

    assert isinstance(mapped, NamedKlut)
    assert simulate(mapped) == before
    assert mapped.num_pis == 4
    assert mapped.get_network_name() == "mapping"
    assert [mapped.get_name(mapped.pi_at(i)) for i in range(4)] == ["a", "b", "c", "unused"]
    assert [mapped.get_output_name(i) for i in range(mapped.num_pos)] == [
        "f",
        "not_f",
        "again",
        "a_out",
        "not_a",
        "zero",
        "one",
    ]
    assert all(mapped.fanin_size(n) <= cut_size for n in mapped.gates())
    assert all(mapped.node_function(n).num_vars() == mapped.fanin_size(n) for n in mapped.gates())
    assert mapping_aig.size == original_size
    assert simulate(mapping_aig) == before
    mapped.create_pi()
    assert mapping_aig.num_pis == 4


@pytest.mark.parametrize("algorithm", ALGORITHMS)
@pytest.mark.parametrize("shape", ["empty", "constants", "direct", "dangling", "one_gate"])
def test_mapping_small_networks(algorithm: Algorithm, shape: str) -> None:
    """Test mapping networks without gates to map."""
    ntk = Aig()
    if shape == "constants":
        ntk.create_po(ntk.get_constant(False))
        ntk.create_po(ntk.get_constant(True))
    elif shape != "empty":
        a, b = ntk.create_pi(), ntk.create_pi()
        gate = ntk.create_and(a, b) if shape in {"dangling", "one_gate"} else a
        ntk.create_po(gate if shape == "one_gate" else a)
        ntk.create_po(~a)

    mapped = lut_mapping(ntk, algorithm=algorithm)

    assert type(mapped) is Klut
    assert simulate(mapped) == simulate(ntk)


@pytest.mark.parametrize("view", [DepthAig, FanoutAig])
def test_mapping_aig_views(simple_and_aig: Aig, view: type[Aig]) -> None:
    """Test that AIG views are accepted as mapping input."""
    assert simulate(lut_mapping(view(simple_and_aig))) == simulate(simple_and_aig)


@pytest.mark.parametrize(
    "options",
    [
        {"compute_truth": True},
        {"recompute_cuts": False},
        {"area_oriented_mapping": True},
        {"required_delay": 4},
        {"area_share_rounds": 0, "area_flow_rounds": 0, "ela_rounds": 0},
        {"cut_limit": 31},
    ],
)
def test_heuristic_controls(mapping_aig: NamedAig, options: dict[str, Any]) -> None:
    """Test that valid heuristic controls preserve the function."""
    assert simulate(lut_mapping(mapping_aig, **options)) == simulate(mapping_aig)


@pytest.mark.parametrize("algorithm", ["classic", "sat", "sat_windowed"])
def test_classic_and_sat_controls(mapping_aig: NamedAig, algorithm: Algorithm) -> None:
    """Test the classic and SAT engines at their control boundaries."""
    mapped = lut_mapping(
        mapping_aig,
        algorithm=algorithm,
        cut_limit=24,
        area_flow_rounds=0,
        ela_rounds=0,
        conflict_limit=0,
        window_size=1,
    )

    assert simulate(mapped) == simulate(mapping_aig)


@pytest.mark.parametrize(
    "options",
    [
        {"algorithm": "unknown"},
        {"cut_size": 1},
        {"cut_size": 17},
        {"cut_limit": 0},
        {"cut_limit": 32},
        {"algorithm": "classic", "cut_limit": 25},
        {"algorithm": "classic", "area_oriented_mapping": True},
        {"algorithm": "classic", "required_delay": 1},
        {"algorithm": "sat", "recompute_cuts": False},
        {"algorithm": "sat", "compute_truth": True},
        {"algorithm": "sat", "conflict_limit": 2**31},
        {"area_oriented_mapping": True, "required_delay": 1},
    ],
)
def test_mapping_rejects_invalid_controls(simple_and_aig: Aig, options: dict[str, Any]) -> None:
    """Test that out-of-range or incompatible controls raise ValueError."""
    with pytest.raises(ValueError, match=r".+"):
        lut_mapping(simple_and_aig, **options)


@pytest.mark.parametrize("option", ["area_flow_rounds", "ela_rounds"])
def test_mapping_rejects_overflowing_rounds(simple_and_aig: Aig, option: str) -> None:
    """Test that round counts that would overflow in the engines are rejected instead of skipping passes."""
    options: dict[str, Any] = {option: 2**32 - 1}
    with pytest.raises(TypeError):
        lut_mapping(simple_and_aig, algorithm="classic", **options)


def test_mapping_rejects_sequential_input() -> None:
    """Test that networks with registers are rejected."""
    ntk = SequentialAig()
    ntk.create_ri(ntk.create_ro())
    with pytest.raises(ValueError, match="combinational"):
        lut_mapping(ntk)


def test_controls_reach_the_engines() -> None:
    """Test that every engine and depth control changes the result in its documented direction."""
    multiplier = ripple_carry_multiplier(7)

    def gates_and_depth(**options: Any) -> tuple[int, int]:
        mapped = lut_mapping(multiplier, **options)
        return mapped.num_gates, DepthKlut(mapped).num_levels

    fast_gates, fast_depth = gates_and_depth()
    relaxed_gates, relaxed_depth = gates_and_depth(required_delay=8)
    area_gates, _ = gates_and_depth(area_oriented_mapping=True)
    classic_gates, windowed_gates, sat_gates = (
        gates_and_depth(algorithm=algorithm)[0] for algorithm in ("classic", "sat_windowed", "sat")
    )

    assert fast_depth < relaxed_depth <= 8
    assert relaxed_gates < fast_gates
    assert area_gates < fast_gates
    assert sat_gates < windowed_gates < classic_gates


@pytest.mark.parametrize(
    ("algorithm", "option", "values"),
    [
        ("classic", "area_flow_rounds", (0, 1, 2)),
        ("classic", "ela_rounds", (0, 1, 3)),
        ("sat_windowed", "window_size", (1, 8, 32)),
        ("sat", "conflict_limit", (1, 10000)),
    ],
)
def test_more_effort_reduces_area(algorithm: Algorithm, option: str, values: tuple[int, ...]) -> None:
    """Test that each effort control reaches its engine."""
    multiplier = ripple_carry_multiplier(6)
    options: list[dict[str, Any]] = [{option: value} for value in values]
    gates = [lut_mapping(multiplier, algorithm=algorithm, **o).num_gates for o in options]

    assert gates == sorted(set(gates), reverse=True)
