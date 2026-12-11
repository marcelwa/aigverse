from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING, Any

import pytest

from aigverse.algorithms import (
    aig_cut_rewriting,
    aig_resubstitution,
    balancing,
    cleanup_dangling,
    convert_klut_to_aig,
    equivalence_checking,
    lut_mapping,
    simulate,
    simulate_nodes,
    sop_refactoring,
)
from aigverse.networks import Klut, NamedAig, NamedKlut

if TYPE_CHECKING:
    from collections.abc import Callable

    from aigverse.networks import Aig

# More repeats than the io and generators suites use: a single call is wrong in roughly
# one attempt in ten, so 16 of them would let a regression through too often.
REPEATS = 32
THREADS = 8


def shape(aig: Aig | None) -> tuple[int, int, int, int, list[int]]:
    assert aig is not None  # the transforms return None only for inplace=True
    return (aig.size, aig.num_pis, aig.num_pos, aig.num_gates, aig.to_index_list().raw())


def outputs(ntk: Aig | Klut) -> list[str]:
    return [tt.to_binary() for tt in simulate(ntk)]


def node_outputs(ntk: Aig | Klut) -> list[tuple[int, str]]:
    return sorted((n, tt.to_binary()) for n, tt in simulate_nodes(ntk).items())


# Every binding that takes a network. `spec` and `impl` are the same object here: a
# network is equivalent to itself, so any False is a race. View-building calls must
# isolate traversal state when the GIL is absent; see src/aigverse/algorithms/transform_helpers.hpp.
CASES: list[tuple[str, Callable[[Aig], Any]]] = [
    ("equivalence_checking", lambda aig: equivalence_checking(aig, aig)),
    ("aig_cut_rewriting", lambda aig: shape(aig_cut_rewriting(aig))),
    ("cleanup_dangling", lambda aig: shape(cleanup_dangling(aig))),
    ("balancing", lambda aig: shape(balancing(aig))),
    ("sop_refactoring", lambda aig: shape(sop_refactoring(aig))),
    ("aig_resubstitution", lambda aig: shape(aig_resubstitution(aig))),
    ("simulate", outputs),
    ("simulate_nodes", node_outputs),
    ("lut_mapping", lambda aig: outputs(lut_mapping(aig))),
]

# The same calls on a shared k-LUT network mapped from the AIG.
KLUT_CASES: list[tuple[str, Callable[[Klut], Any]]] = [
    ("equivalence_checking", lambda ntk: equivalence_checking(ntk, ntk)),
    ("simulate", outputs),
    ("simulate_nodes", node_outputs),
    ("cleanup_dangling", lambda ntk: outputs(cleanup_dangling(ntk))),
    ("convert_klut_to_aig", lambda ntk: shape(convert_klut_to_aig(ntk))),
]


@pytest.mark.parametrize(
    ("call", "klut"),
    [(c, False) for _, c in CASES] + [(c, True) for _, c in KLUT_CASES],
    ids=[name for name, _ in CASES] + [f"klut-{name}" for name, _ in KLUT_CASES],
)
def test_concurrent_calls_on_one_shared_network(
    call: Callable[[Aig | Klut], Any], race_prone_aig: Aig, *, klut: bool
) -> None:
    ntk = lut_mapping(race_prone_aig) if klut else race_prone_aig
    expected = call(ntk)
    networks = [ntk, NamedKlut(ntk) if isinstance(ntk, Klut) else NamedAig(ntk)] * (REPEATS // 2)

    with ThreadPoolExecutor(THREADS) as pool:
        results = [f.result() for f in [pool.submit(call, network) for network in networks]]

    assert results == [expected] * REPEATS
