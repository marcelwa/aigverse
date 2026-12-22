from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

import numpy as np
import pytest

from aigverse.networks import Aig, EdgeTensorEncoding, NodeTensorEncoding

if TYPE_CHECKING:
    from numpy.typing import NDArray


def test_concurrent_level_exports(race_prone_aig: Aig) -> None:
    def export() -> NDArray[np.generic]:
        return race_prone_aig.to_graph_tensors(levels=True, fanouts=True, node_tts=True)["node_attr"]

    expected = export()
    with ThreadPoolExecutor(8) as pool:
        results = [future.result() for future in [pool.submit(export) for _ in range(32)]]

    for result in results:
        assert np.array_equal(result, expected)


@pytest.fixture
def sample_aig() -> Aig:
    """Create a tiny AIG for tensor export tests.

    Returns:
        A small AIG with two PIs, one gate, and one PO.
    """
    aig = Aig()
    a = aig.create_pi()
    b = aig.create_pi()
    c = aig.create_and(a, b)
    aig.create_po(c)
    return aig


@pytest.fixture
def large_aig() -> Aig:
    """Create a larger AIG with many gates and outputs.

    Returns:
        A deterministic larger AIG for stress-style shape and dtype checks.
    """
    aig = Aig()
    pis = [aig.create_pi() for _ in range(12)]

    level = pis
    for _ in range(6):
        next_level = []
        for i in range(0, len(level), 2):
            lhs = level[i]
            rhs = level[(i + 1) % len(level)]
            next_level.extend((aig.create_and(lhs, rhs), aig.create_and(~lhs, rhs)))
        level = next_level

    for signal in level[:10]:
        aig.create_po(signal)

    return aig


def test_graph_tensor_encoding_enums_exposed() -> None:
    """Checks that node and edge tensor encoding enums are available in Python."""
    assert NodeTensorEncoding.INTEGER.value == 0
    assert NodeTensorEncoding.ONE_HOT.value == 1

    assert EdgeTensorEncoding.BINARY.value == 0
    assert EdgeTensorEncoding.SIGNED.value == 1
    assert EdgeTensorEncoding.ONE_HOT.value == 2


def test_to_graph_tensors_int_encoding_shapes(sample_aig: Aig) -> None:
    """Checks default sparse COO tensor shapes and dimensions."""
    tensors = sample_aig.to_graph_tensors(
        node_encoding=NodeTensorEncoding.INTEGER,
        edge_encoding=EdgeTensorEncoding.BINARY,
    )

    edge_index = tensors["edge_index"]
    edge_attr = tensors["edge_attr"]
    node_attr = tensors["node_attr"]

    assert edge_index.ndim == 2
    assert edge_index.shape[0] == 2
    assert edge_index.shape[1] == len(sample_aig.to_edge_list())

    assert edge_attr.ndim == 2
    assert edge_attr.shape[0] == edge_index.shape[1]
    assert edge_attr.shape[1] == 1

    assert node_attr.ndim == 2
    assert node_attr.shape[0] == sample_aig.size + sample_aig.num_pos
    assert node_attr.shape[1] == 2  # base int type + level


def test_to_graph_tensors_one_hot_dimensions(sample_aig: Aig) -> None:
    """Checks one-hot encoding dimensions for nodes and edges."""
    tensors = sample_aig.to_graph_tensors(
        node_encoding=NodeTensorEncoding.ONE_HOT,
        edge_encoding=EdgeTensorEncoding.ONE_HOT,
        levels=False,
    )

    edge_attr = tensors["edge_attr"]
    node_attr = tensors["node_attr"]

    assert edge_attr.shape[1] == 2
    assert node_attr.shape[1] == 4


def test_to_graph_tensors_signed_edge_encoding_values(sample_aig: Aig) -> None:
    """Checks signed edge encoding maps to +1/-1 values."""
    tensors = sample_aig.to_graph_tensors(
        node_encoding=NodeTensorEncoding.INTEGER,
        edge_encoding=EdgeTensorEncoding.SIGNED,
        levels=False,
    )
    edge_attr = np.from_dlpack(tensors["edge_attr"])

    assert edge_attr.shape[1] == 1
    unique_values = {float(v) for v in edge_attr[:, 0]}
    assert unique_values.issubset({-1.0, 1.0})


def test_to_graph_tensors_truth_table_feature_dim(sample_aig: Aig) -> None:
    """Checks truth-table feature expansion matches 2^num_pis."""
    tensors = sample_aig.to_graph_tensors(
        node_encoding=NodeTensorEncoding.ONE_HOT,
        edge_encoding=EdgeTensorEncoding.BINARY,
        levels=False,
        fanouts=True,
        node_tts=True,
    )

    node_attr = tensors["node_attr"]
    tt_dim = 2**sample_aig.num_pis
    assert node_attr.shape[1] == 4 + 1 + tt_dim


def test_to_graph_tensors_complemented_po_truth_table_bits() -> None:
    """Checks complemented POs export the inverted driver truth table."""
    aig = Aig()
    a = aig.create_pi()
    aig.create_po(~a)

    tensors = aig.to_graph_tensors(
        node_encoding=NodeTensorEncoding.INTEGER,
        edge_encoding=EdgeTensorEncoding.BINARY,
        levels=False,
        fanouts=False,
        node_tts=True,
    )

    node_attr = np.from_dlpack(tensors["node_attr"])
    driver_row = node_attr[aig.get_node(a)]
    po_row = node_attr[aig.size]

    assert driver_row[0] == pytest.approx(1.0)
    assert po_row[0] == pytest.approx(3.0)
    assert np.allclose(po_row[1:], 1.0 - driver_row[1:])


@pytest.mark.torch
def test_to_graph_tensors_torch_from_dlpack(sample_aig: Aig) -> None:
    """Ensures PyTorch can consume all exported tensors via DLPack."""
    torch = pytest.importorskip("torch")
    tensors = sample_aig.to_graph_tensors(
        node_encoding=NodeTensorEncoding.ONE_HOT,
        edge_encoding=EdgeTensorEncoding.BINARY,
    )

    edge_index = torch.from_dlpack(tensors["edge_index"])
    edge_attr = torch.from_dlpack(tensors["edge_attr"])
    node_attr = torch.from_dlpack(tensors["node_attr"])

    assert edge_index.shape[0] == 2
    assert edge_attr.shape[0] == edge_index.shape[1]
    assert node_attr.shape[0] == sample_aig.size + sample_aig.num_pos
    assert edge_index.dtype == torch.int64
    assert edge_attr.dtype == torch.float32
    assert node_attr.dtype == torch.float32


def test_to_graph_tensors_numpy_from_dlpack(sample_aig: Aig) -> None:
    """Ensures NumPy can consume exported tensors via DLPack protocol."""
    tensors = sample_aig.to_graph_tensors(
        node_encoding=NodeTensorEncoding.INTEGER,
        edge_encoding=EdgeTensorEncoding.BINARY,
    )

    edge_index = np.from_dlpack(tensors["edge_index"])
    edge_attr = np.from_dlpack(tensors["edge_attr"])
    node_attr = np.from_dlpack(tensors["node_attr"])

    assert edge_index.shape[0] == 2
    assert edge_attr.shape[0] == edge_index.shape[1]
    assert node_attr.shape[0] == sample_aig.size + sample_aig.num_pos
    assert edge_index.dtype == np.int64
    assert edge_attr.dtype == np.float32
    assert node_attr.dtype == np.float32


@pytest.mark.torch
def test_to_graph_tensors_dlpack_pointer_aliasing(sample_aig: Aig) -> None:
    """Checks Torch and NumPy views share the same backing storage pointer."""
    torch = pytest.importorskip("torch")
    tensors = sample_aig.to_graph_tensors(
        node_encoding=NodeTensorEncoding.INTEGER,
        edge_encoding=EdgeTensorEncoding.BINARY,
    )

    edge_attr_torch = torch.from_dlpack(tensors["edge_attr"])
    edge_attr_np = np.from_dlpack(tensors["edge_attr"])

    assert edge_attr_torch.data_ptr() == edge_attr_np.__array_interface__["data"][0]


@pytest.mark.torch
def test_to_graph_tensors_dlpack_mutation_propagation(sample_aig: Aig) -> None:
    """Checks mutations in Torch are visible in NumPy for the same DLPack export."""
    torch = pytest.importorskip("torch")
    tensors = sample_aig.to_graph_tensors(
        node_encoding=NodeTensorEncoding.INTEGER,
        edge_encoding=EdgeTensorEncoding.BINARY,
    )

    edge_attr_torch = torch.from_dlpack(tensors["edge_attr"])
    edge_attr_np = np.from_dlpack(tensors["edge_attr"])

    original = float(edge_attr_torch[0, 0].item())
    edge_attr_torch[0, 0] = original + 7.0

    assert float(edge_attr_np[0, 0]) == pytest.approx(original + 7.0)


def test_to_graph_tensors_large_aig_shapes_and_dtypes(large_aig: Aig) -> None:
    """Checks export invariants on a larger AIG."""
    tensors = large_aig.to_graph_tensors(
        node_encoding=NodeTensorEncoding.ONE_HOT,
        edge_encoding=EdgeTensorEncoding.SIGNED,
        levels=True,
        fanouts=True,
        node_tts=False,
    )

    edge_index = np.from_dlpack(tensors["edge_index"])
    edge_attr = np.from_dlpack(tensors["edge_attr"])
    node_attr = np.from_dlpack(tensors["node_attr"])

    assert edge_index.shape == (2, len(large_aig.to_edge_list()))
    assert edge_attr.shape == (edge_index.shape[1], 1)
    assert node_attr.shape[0] == large_aig.size + large_aig.num_pos
    assert node_attr.shape[1] == 6  # one-hot(4) + level + fanout

    assert edge_index.dtype == np.int64
    assert edge_attr.dtype == np.float32
    assert node_attr.dtype == np.float32


def test_to_graph_tensors_empty_aig_edge_case() -> None:
    """Checks tensor export for an empty AIG (no PIs, no POs, no gates)."""
    empty_aig = Aig()
    tensors = empty_aig.to_graph_tensors(
        node_encoding=NodeTensorEncoding.INTEGER,
        edge_encoding=EdgeTensorEncoding.ONE_HOT,
        levels=False,
        fanouts=False,
        node_tts=False,
    )

    edge_index = np.from_dlpack(tensors["edge_index"])
    edge_attr = np.from_dlpack(tensors["edge_attr"])
    node_attr = np.from_dlpack(tensors["node_attr"])

    assert edge_index.shape == (2, 0)
    assert edge_attr.shape == (0, 2)
    assert node_attr.shape == (empty_aig.size + empty_aig.num_pos, 1)

    assert edge_index.dtype == np.int64
    assert edge_attr.dtype == np.float32
    assert node_attr.dtype == np.float32


def test_to_graph_tensors_truth_table_pi_limit_raises() -> None:
    """Checks node_tts fails fast for too many primary inputs."""
    aig = Aig()
    pis = [aig.create_pi() for _ in range(17)]
    aig.create_po(pis[0])

    with pytest.raises(ValueError, match="only supported up to 16 primary inputs"):
        aig.to_graph_tensors(node_tts=True)


def test_to_graph_tensors_po_levels_follow_driver_depth() -> None:
    """Checks each PO level is derived from its driving node depth."""
    aig = Aig()
    a = aig.create_pi()
    b = aig.create_pi()
    gate = aig.create_and(a, b)
    aig.create_po(a)
    aig.create_po(gate)

    tensors = aig.to_graph_tensors(
        node_encoding=NodeTensorEncoding.INTEGER,
        edge_encoding=EdgeTensorEncoding.BINARY,
        levels=True,
        fanouts=False,
        node_tts=False,
    )

    node_attr = np.from_dlpack(tensors["node_attr"])
    po_rows = node_attr[aig.size :, :]

    assert po_rows.shape[0] == 2
    assert po_rows[0, 1] == pytest.approx(1.0)
    assert po_rows[1, 1] == pytest.approx(2.0)


def test_to_graph_tensors_levels_dangling_gates() -> None:
    """Checks gates outside the output cones have the levels that DepthAig reports."""
    aig = Aig()
    a, b, c = (aig.create_pi() for _ in range(3))
    aig.create_and(aig.create_and(a, b), c)

    tensors = aig.to_graph_tensors(node_encoding=NodeTensorEncoding.INTEGER, levels=True)

    assert np.from_dlpack(tensors["node_attr"])[:, 1].tolist() == [0, 0, 0, 0, 1, 2]


def test_to_graph_tensors_fanout_feature_values() -> None:
    """Checks fanout features reflect the network fanout counts."""
    aig = Aig()
    a = aig.create_pi()
    b = aig.create_pi()
    shared = aig.create_and(a, b)
    left = aig.create_and(shared, a)
    right = aig.create_and(shared, b)
    aig.create_po(left)
    aig.create_po(right)

    tensors = aig.to_graph_tensors(
        node_encoding=NodeTensorEncoding.INTEGER,
        edge_encoding=EdgeTensorEncoding.BINARY,
        levels=False,
        fanouts=True,
        node_tts=False,
    )

    node_attr = np.from_dlpack(tensors["node_attr"])
    po_rows = node_attr[aig.size :, :]

    a_node = aig.get_node(a)
    b_node = aig.get_node(b)
    shared_node = aig.get_node(shared)
    left_node = aig.get_node(left)
    right_node = aig.get_node(right)

    assert node_attr[a_node, 1] == pytest.approx(2.0)
    assert node_attr[b_node, 1] == pytest.approx(2.0)
    assert node_attr[shared_node, 1] == pytest.approx(2.0)
    assert node_attr[left_node, 1] == pytest.approx(1.0)
    assert node_attr[right_node, 1] == pytest.approx(1.0)
    assert np.allclose(po_rows[:, 1], 0.0)
