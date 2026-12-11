from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest

from aigverse.algorithms import equivalence_checking, lut_mapping, simulate
from aigverse.networks import Aig, DepthAig, FanoutAig, Klut, NamedAig, NamedKlut, SequentialAig

if TYPE_CHECKING:
    from typing import Literal

    Algorithm = Literal["heuristic", "classic", "sat", "sat_windowed"]

ALGORITHMS: tuple[Algorithm, ...] = ("heuristic", "classic", "sat", "sat_windowed")


@pytest.mark.parametrize(
    ("algorithm", "compute_truth"),
    [("heuristic", False), ("heuristic", True), ("classic", None), ("sat", None), ("sat_windowed", None)],
)
def test_mapping_removes_non_prefix_support(algorithm: Algorithm, *, compute_truth: bool | None) -> None:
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
        {"compute_truth": True, "minimize_truth_table": False},
        {"recompute_cuts": False},
        {"area_oriented_mapping": True},
        {"required_delay": 4},
        {"relax_required": 20},
        {"area_share_rounds": 0, "area_flow_rounds": 0, "ela_rounds": 0},
        {"edge_optimization": False, "cut_expansion": False, "remove_dominated_cuts": False},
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
        area_oriented_mapping=True,
        area_flow_rounds=0,
        ela_rounds=0,
        conflict_limit=0 if algorithm != "classic" else None,
        window_size=1 if algorithm == "sat_windowed" else None,
    )

    assert simulate(mapped) == simulate(mapping_aig)


@pytest.mark.parametrize(
    ("option", "value"),
    [
        ("compute_truth", False),
        ("minimize_truth_table", False),
        ("required_delay", 0),
        ("relax_required", 0),
        ("recompute_cuts", True),
        ("area_share_rounds", 0),
        ("edge_optimization", False),
        ("cut_expansion", False),
        ("remove_dominated_cuts", True),
    ],
)
def test_rejects_heuristic_options_for_other_algorithms(simple_and_aig: Aig, option: str, value: Any) -> None:
    """Test that heuristic-only controls are rejected by other engines, even at their default values."""
    with pytest.raises(ValueError, match="heuristic"):
        lut_mapping(simple_and_aig, algorithm="classic", **{option: value})


@pytest.mark.parametrize(
    "options",
    [
        {"algorithm": "unknown"},
        {"cut_size": 1},
        {"cut_limit": 32},
        {"algorithm": "classic", "cut_limit": 25},
        {"algorithm": "classic", "area_oriented_mapping": False},
        {"conflict_limit": 0},
        {"algorithm": "sat", "window_size": 32},
        {"algorithm": "sat", "conflict_limit": 2**31},
        {"algorithm": "sat_windowed", "window_size": 0},
        {"minimize_truth_table": True},
        {"compute_truth": True, "cut_expansion": True},
        {"area_oriented_mapping": True, "required_delay": 0},
        {"required_delay": 3, "relax_required": 10},
        {"algorithm": "classic", "area_flow_rounds": 2**32 - 1},
    ],
)
def test_mapping_rejects_invalid_controls(simple_and_aig: Aig, options: dict[str, Any]) -> None:
    """Test that out-of-range or incompatible controls raise ValueError."""
    with pytest.raises(ValueError, match=r".+"):
        lut_mapping(simple_and_aig, **options)


def test_mapping_rejects_sequential_input() -> None:
    """Test that sequential networks are rejected."""
    with pytest.raises(ValueError, match="combinational"):
        lut_mapping(SequentialAig())


# The relaxed depth bound scales the gate count by (100 + relax_required) percent within uint32.
NUM_GATES = 101
MAX_RELAX = 100 * (2**32 - 1) // NUM_GATES - 100


@pytest.mark.parametrize(("relax_required", "accepted"), [(MAX_RELAX, True), (MAX_RELAX + 1, False)])
def test_mapping_relaxed_delay_boundary(relax_required: int, *, accepted: bool) -> None:
    """Test the largest relax_required whose scaled depth bound still fits in uint32."""
    ntk = Aig()
    signal = ntk.create_pi()
    for _ in range(NUM_GATES):
        signal = ntk.create_and(signal, ntk.create_pi())
    ntk.create_po(signal)

    if accepted:
        assert equivalence_checking(ntk, lut_mapping(ntk, cut_size=2, relax_required=relax_required)) is True
    else:
        with pytest.raises(ValueError, match="relax_required"):
            lut_mapping(ntk, cut_size=2, relax_required=relax_required)
