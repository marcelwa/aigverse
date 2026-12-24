"""Provides logic network data structures and derived views.

This module includes network types, edge and index list utilities, and helper
objects for structural manipulation.
"""

import enum
from collections.abc import Iterator, Sequence
from typing import TYPE_CHECKING, Any, NoReturn, overload

from typing_extensions import override

import aigverse.utils

if TYPE_CHECKING:
    import networkx as nx
    import numpy as np

class NodeTensorEncoding(enum.Enum):
    """Node encoding mode for exported graph tensors.

    All node features use `float32`; only the categorical encoding scheme changes.
    - `INTEGER`: Node classes are scalar labels in the first feature column.
    - `ONE_HOT`: Node classes are one-hot vectors in `[constant, pi, gate, po]` order.
    """

    INTEGER = 0
    """
    Scalar node labels in the first feature column: 0=constant, 1=pi, 2=gate, 3=po.
    """

    ONE_HOT = 1
    """One-hot node labels in [constant, pi, gate, po] order."""

class EdgeTensorEncoding(enum.Enum):
    """Edge encoding mode for exported graph tensors.

    All edge features use `float32`; only the categorical encoding scheme changes.
    - `BINARY`: Edge polarity is binary (regular=0.0, inverted=1.0).
    - `SIGNED`: Edge polarity is signed (regular=+1.0, inverted=-1.0).
    - `ONE_HOT`: Edge polarity is one-hot in `[regular, inverted]` order.
    """

    BINARY = 0
    """Labels are encoded as 0.0 (regular) and 1.0 (inverted)."""

    SIGNED = 1
    """Labels are encoded as +1.0 (regular) and -1.0 (inverted)."""

    ONE_HOT = 2
    """One-hot edge labels in [regular, inverted] order."""

class AigSignal:
    """Represents a signal in an AIG.

    Signals point to nodes and may be complemented.
    """

    def __init__(self, index: int, complement: bool) -> None:
        """Creates a signal from a node index and complement flag.

        Args:
                index: Node index referenced by the signal.
                complement: Whether the signal is complemented.
        """

    @property
    def index(self) -> int:
        """Node index referenced by the signal."""

    @property
    def complement(self) -> bool:
        """Whether this signal is complemented."""

    @property
    def data(self) -> int:
        """Raw packed signal representation."""

    @override
    def __hash__(self) -> int:
        """Returns a hash value for dictionary/set usage."""

    @override
    def __eq__(self, other: object) -> bool:
        """Returns whether two signals are equal.

        Args:
                other: Object to compare.

        Returns:
                ``True`` if equal, otherwise ``False``.
        """

    @override
    def __ne__(self, other: object) -> bool:
        """Returns whether two signals are not equal.

        Args:
                other: Object to compare.

        Returns:
                ``True`` if not equal, otherwise ``False``.
        """

    def __lt__(self, other: AigSignal) -> bool:
        """Returns whether this signal is ordered before another signal."""

    def __invert__(self) -> AigSignal:
        """Returns the complemented signal."""

    def __pos__(self) -> AigSignal:
        """Returns a normalized positive-phase signal."""

    def __neg__(self) -> AigSignal:
        """Returns a normalized negative-phase signal."""

    def __xor__(self, complement: bool) -> AigSignal:
        """XORs the signal phase with a Boolean complement bit.

        Args:
                complement: Complement bit to XOR with the current signal phase.

        Returns:
                A phase-adjusted signal.
        """

class Aig:
    """Represents an AIG and its structural operations.

    Note:
        to_index_list() keeps combinational structure only.
        Augmented view metadata is not preserved.
    """

    @overload
    def __init__(self) -> None:
        """Creates an empty AIG network."""

    @overload
    def __init__(self, ntk: Aig) -> None:
        """Creates an independent copy of an existing AIG network.

            Augmented views such as NamedAig or DepthAig are accepted as well, in which case
            their extra metadata (names, levels, ...) is discarded and a plain Aig is
            returned. The copy is structural: it does not share storage with ``ntk``.

        Args:
                ntk: The network to copy.
        """

    def clone(self) -> Aig:
        """Creates an independent copy."""

    def __copy__(self) -> Aig:
        """Returns an independent copy."""

    def __deepcopy__(self, memo: dict[int, Any]) -> Aig:
        """Returns an independent copy."""

    @property
    def size(self) -> int:
        """Number of nodes in the network, including constants."""

    @property
    def num_gates(self) -> int:
        """Number of logic gates in the network."""

    @property
    def num_pis(self) -> int:
        """Number of primary inputs."""

    @property
    def num_pos(self) -> int:
        """Number of primary outputs."""

    def get_node(self, s: AigSignal) -> int:
        """Returns the node referenced by a signal."""

    def make_signal(self, n: int) -> AigSignal:
        """Creates a signal from a node."""

    def is_complemented(self, s: AigSignal) -> bool:
        """Returns whether a signal is complemented."""

    def node_to_index(self, n: int) -> int:
        """Returns the integer index of a node."""

    def index_to_node(self, index: int) -> int:
        """Returns the node for an index."""

    def pi_at(self, index: int) -> int:
        """Returns the primary input node at ``index``."""

    def po_index(self, s: AigSignal) -> int:
        """Returns the first primary-output position driven by a signal."""

    def po_at(self, index: int) -> AigSignal:
        """Returns the primary output signal at ``index``."""

    def get_constant(self, value: bool) -> AigSignal:
        """Returns the constant signal for a Boolean value."""

    def create_pi(self) -> AigSignal:
        """Creates and returns a new primary input signal."""

    def create_po(self, f: AigSignal) -> int:
        """Creates a primary output from signal ``f``."""

    @property
    def is_combinational(self) -> bool:
        """Whether the network is combinational."""

    def create_buf(self, a: AigSignal) -> AigSignal:
        """Creates a buffer."""

    def create_not(self, a: AigSignal) -> AigSignal:
        """Creates an inversion."""

    def create_and(self, a: AigSignal, b: AigSignal) -> AigSignal:
        """Creates an AND."""

    def create_nand(self, a: AigSignal, b: AigSignal) -> AigSignal:
        """Creates a NAND."""

    def create_or(self, a: AigSignal, b: AigSignal) -> AigSignal:
        """Creates an OR."""

    def create_xor(self, a: AigSignal, b: AigSignal) -> AigSignal:
        """Creates an XOR."""

    def create_maj(self, a: AigSignal, b: AigSignal, c: AigSignal) -> AigSignal:
        """Creates a majority."""

    def create_ite(self, cond: AigSignal, f_then: AigSignal, f_else: AigSignal) -> AigSignal:
        """Creates an if-then-else."""

    def create_xor3(self, a: AigSignal, b: AigSignal, c: AigSignal) -> AigSignal:
        """Creates a 3-input XOR."""

    def create_nary_and(self, fs: Sequence[AigSignal]) -> AigSignal:
        """Creates an n-ary AND."""

    def create_nary_or(self, fs: Sequence[AigSignal]) -> AigSignal:
        """Creates an n-ary OR."""

    def create_nary_xor(self, fs: Sequence[AigSignal]) -> AigSignal:
        """Creates an n-ary XOR."""

    def nodes(self) -> list[int]:
        """Returns a list of all nodes in order of creation."""

    def gates(self) -> list[int]:
        """Returns a list of all non-constant and non-PI nodes in order of creation."""

    def pis(self) -> list[int]:
        """Returns a list of all primary input nodes in order of creation."""

    def pos(self) -> list[AigSignal]:
        """Returns a list of all primary output signals in order of creation."""

    def fanins(self, n: int) -> list[AigSignal]:
        """Returns fanin signals of node ``n``."""

    def fanin_size(self, n: int) -> int:
        """Returns the number of fanins of node ``n``."""

    def fanout_size(self, n: int) -> int:
        """Returns the number of fanouts of node ``n``."""

    def is_constant(self, n: int) -> bool:
        """Returns whether ``n`` is a constant node."""

    def is_pi(self, n: int) -> bool:
        """Returns whether ``n`` is a primary input."""

    def __len__(self) -> int:
        """Returns the number of nodes."""

    def __iter__(self) -> Iterator[int]:
        """Returns an iterator over all nodes."""

    def __contains__(self, value: object) -> bool:
        """Returns whether a node index is contained in the network."""

    def __bool__(self) -> bool:
        """Returns ``True`` for non-trivial networks."""

    def pi_index(self, n: int) -> int:
        """Returns the primary-input position of a node."""

    def create_nor(self, a: AigSignal, b: AigSignal) -> AigSignal:
        """Creates a NOR."""

    def create_xnor(self, a: AigSignal, b: AigSignal) -> AigSignal:
        """Creates an XNOR."""

    def create_lt(self, a: AigSignal, b: AigSignal) -> AigSignal:
        """Creates a less-than comparator."""

    def create_le(self, a: AigSignal, b: AigSignal) -> AigSignal:
        """Creates a less-or-equal comparator."""

    def clone_node(self, other: Aig, source: int, children: Sequence[AigSignal]) -> AigSignal:
        """Clones one node from ``other`` into this network."""

    def has_and(self, a: AigSignal, b: AigSignal) -> AigSignal | None:
        """Returns whether an AND with fanins ``a`` and ``b`` already exists."""

    def is_and(self, n: int) -> bool:
        """Returns whether ``n`` is an AND node."""

    def is_or(self, n: int) -> bool:
        """Returns whether ``n`` is an OR node."""

    def is_xor(self, n: int) -> bool:
        """Returns whether ``n`` is an XOR node."""

    def is_maj(self, n: int) -> bool:
        """Returns whether ``n`` is a majority node."""

    def is_ite(self, n: int) -> bool:
        """Returns whether ``n`` is an if-then-else node."""

    def is_xor3(self, n: int) -> bool:
        """Returns whether ``n`` is a 3-input XOR node."""

    def is_nary_and(self, n: int) -> bool:
        """Returns whether ``n`` is an n-ary AND node."""

    def is_nary_or(self, n: int) -> bool:
        """Returns whether ``n`` is an n-ary OR node."""

    def to_edge_list(self, regular_weight: int = 0, inverted_weight: int = 1) -> AigEdgeList:
        """Converts the network to an edge list.

        Emits one edge per structural fanin connection, plus one edge per primary output pointing to a synthetic
        target index beyond the last node. Useful for feeding the network's structure into graph algorithms, GNN
        frameworks, or other tooling that consumes edge-list-style graphs.

        Args:
            regular_weight: Weight assigned to non-inverted edges.
            inverted_weight: Weight assigned to inverted edges.

        Returns:
            The corresponding edge-list representation.
        """

    def to_index_list(self) -> AigIndexList:
        """Converts the network to an index-list encoding.

        Index lists number the inputs first and the gates after them without gaps, so
        indices can differ from the node indices of the network.

        Returns:
            The corresponding index-list representation.
        """

    def to_graph_tensors(
        self,
        node_encoding: NodeTensorEncoding = ...,
        edge_encoding: EdgeTensorEncoding = ...,
        *,
        levels: bool = True,
        fanouts: bool = False,
        node_tts: bool = False,
    ) -> dict[str, np.ndarray[tuple[int, int], np.dtype[Any]]]:
        """Exports graph tensors for machine-learning workflows.

        Returns sparse graph topology and features as DLPack-compatible arrays.

        Edge encoding mapping:
            - ``BINARY``: regular=0.0, inverted=1.0
            - ``SIGNED``: regular=+1.0, inverted=-1.0
            - ``ONE_HOT``: regular=[1.0, 0.0], inverted=[0.0, 1.0]

        Node encoding mapping:
            - ``INTEGER``: constant=0, pi=1, gate=2, po=3
            - ``ONE_HOT``: [constant, pi, gate, po]

        Args:
            node_encoding: Node encoding mode as :class:`~aigverse.networks.NodeTensorEncoding`.
            edge_encoding: Edge encoding mode as :class:`~aigverse.networks.EdgeTensorEncoding`.
            levels: Appends logic level as a node feature.
            fanouts: Appends fanout size as a node feature.
            node_tts: Appends simulated node/output truth-table bits.

        Returns:
            A dictionary with ``edge_index`` (shape ``(2, E)``, dtype ``int64``),
            ``edge_attr`` (shape ``(E, D_edge)``, dtype ``float32``), and ``node_attr``
            (shape ``(N, D_node)``, dtype ``float32``).
        """

    def __setstate__(self, state: object) -> None:
        """Restores a network from a pickled state tuple.

        Args:
            state: Tuple containing one index-list payload.

        Raises:
            ValueError: If the state shape or payload is invalid.
        """

    @override
    def __getstate__(self) -> tuple[list[int]]:
        """Returns pickle state as an index-list tuple.

        Preserves only combinational structure.
        """

    if TYPE_CHECKING:
        def to_networkx(
            self,
            *,
            levels: bool = False,
            fanouts: bool = False,
            node_tts: bool = False,
            graph_tts: bool = False,
            dtype: type[np.generic] = ...,
        ) -> nx.DiGraph:
            """Converts an :class:`~aigverse.Aig` to a :class:`~networkx.DiGraph`.

            This function transforms the AIG into a directed graph representation
            using the NetworkX library. It allows for the inclusion of various
            attributes for the graph, its nodes, and edges, making it suitable
            for graph-based machine learning tasks.

            Note that the constant-0 node is always included in the graph, as
            index 0, even if it is not referenced by any edges.

            Args:
                self: The AIG object to convert.
                levels: If True, computes and adds level information for each node
                    and the total number of levels to the graph, as attributes
                    ``level`` and ``levels``, respectively. Defaults to False.
                fanouts: If True, adds the fanout count for each node as an integer
                    ``fanouts`` attribute (``0`` for synthetic PO nodes).
                    Defaults to False.
                node_tts: If True, computes and adds a truth table for each node
                    as a ``function`` attribute. Defaults to False.
                graph_tts: If True, computes and adds the graph's overall truth
                    table as a ``function`` attribute to the graph. Defaults to False.
                dtype: The data type for truth tables and all one-hot encodings.
                    Defaults to :obj:`~numpy.int8`. For machine learning tasks, a
                    floating-point type such as :obj:`~numpy.float32` or
                    :obj:`~numpy.float64` may be more appropriate, as it allows
                    for gradient-based optimization.

            Returns:
                A :class:`~networkx.DiGraph` representing the AIG.

            Graph Attributes:
                - type (str): ``"AIG"``.
                - num_pis (int): Number of primary inputs.
                - num_pos (int): Number of primary outputs.
                - num_gates (int): Number of AND gates.
                - levels (int, optional): Total number of levels in the AIG.
                - function (list[:class:`~numpy.ndarray`], optional): Graph's truth tables.
                - name (str, optional): Network name (only for :class:`~aigverse.NamedAig`).

            Node Attributes:
                - index (int): The node's identifier.
                - level (int, optional): The level of the node in the AIG.
                - fanouts (int, optional): Fanout count of the node.
                    Included when ``fanouts=True``.
                - function (:class:`~numpy.ndarray`, optional): The node's truth table.
                - type (:class:`~numpy.ndarray`): A one-hot encoded vector representing
                    the node type (``[const, pi, gate, po]``). The data type is determined
                    by the ``dtype`` argument, defaulting to :obj:`~numpy.int8`.

            Edge Attributes:
                - type (:class:`~numpy.ndarray`): A one-hot encoded vector representing the edge
                    type (``[regular, inverted]``). The data type is determined by the
                    ``dtype`` argument, defaulting to :obj:`~numpy.int8`.
                - name (str, optional): Signal name or primary output name for edges to synthetic
                    PO nodes (only for :class:`~aigverse.NamedAig`).
            """

class NamedAig(Aig):
    """Extends a network with input/output and node names."""

    @overload
    def __init__(self) -> None:
        """Creates an empty named view."""

    @overload
    def __init__(self, ntk: NamedAig) -> None:
        """Copies names while sharing network storage. Use clone() for independence."""

    @overload
    def __init__(self, ntk: Aig) -> None:
        """Creates a named view sharing the network's storage. Use clone() for independence."""

    @override
    def create_pi(self, name: str = "") -> AigSignal:
        """Creates a primary input with an optional name."""

    @override
    def create_po(self, f: AigSignal, name: str = "") -> int:
        """Creates a primary output with an optional name."""

    def set_network_name(self, name: str) -> None:
        """Sets the network name."""

    def get_network_name(self) -> str:
        """Returns the network name."""

    def has_name(self, s: AigSignal) -> bool:
        """Returns whether signal ``s`` has a name."""

    def set_name(self, s: AigSignal, name: str) -> None:
        """Assigns a name to signal ``s``."""

    def get_name(self, s: AigSignal) -> str:
        """Returns the name of signal ``s``."""

    def has_output_name(self, index: int) -> bool:
        """Returns whether output ``index`` has a name."""

    def set_output_name(self, index: int, name: str) -> None:
        """Sets the name of output ``index``."""

    def get_output_name(self, index: int) -> str:
        """Returns the name of output ``index``."""

    @override
    def clone(self) -> NamedAig:
        """Creates an independent copy."""

    @override
    def __copy__(self) -> NamedAig:
        """Returns an independent copy."""

    @override
    def __deepcopy__(self, memo: dict[int, Any]) -> NamedAig:
        """Returns an independent copy."""

    @override
    def __getstate__(self) -> NoReturn:
        """Network views cannot be pickled."""

    @override
    def __setstate__(self, state: object) -> NoReturn:
        """Network views cannot be restored from pickle state."""

class DepthAig(Aig):
    """Extends a network with depth information."""

    @overload
    def __init__(self) -> None:
        """Creates an empty depth view."""

    @overload
    def __init__(self, ntk: Aig) -> None:
        """Creates a depth view sharing the network's storage. Use clone() for independence."""

    @property
    def num_levels(self) -> int:
        """Current network depth in levels."""

    def level(self, n: int) -> int:
        """Returns the level of node ``n``."""

    def is_on_critical_path(self, n: int) -> bool:
        """Returns whether node ``n`` was on a critical path at the last ``update_levels()``."""

    def update_levels(self) -> None:
        """Recomputes level information."""

    @override
    def create_po(self, f: AigSignal) -> int:
        """Creates an output and updates depth information."""

    @override
    def clone(self) -> DepthAig:
        """Creates an independent copy."""

    @override
    def __copy__(self) -> DepthAig:
        """Returns an independent copy."""

    @override
    def __deepcopy__(self, memo: dict[int, Any]) -> DepthAig:
        """Returns an independent copy."""

    @override
    def __getstate__(self) -> NoReturn:
        """Network views cannot be pickled."""

    @override
    def __setstate__(self, state: object) -> NoReturn:
        """Network views cannot be restored from pickle state."""

class FanoutAig(Aig):
    """Extends a network with fanout information."""

    @overload
    def __init__(self) -> None:
        """Creates an empty fanout view."""

    @overload
    def __init__(self, ntk: Aig) -> None:
        """Creates a fanout view sharing the network's storage. Use clone() for independence."""

    def fanouts(self, n: int) -> list[int]:
        """Returns the gate fanouts of node ``n``; primary outputs are excluded."""

    @override
    def clone(self) -> FanoutAig:
        """Creates an independent copy."""

    @override
    def __copy__(self) -> FanoutAig:
        """Returns an independent copy."""

    @override
    def __deepcopy__(self, memo: dict[int, Any]) -> FanoutAig:
        """Returns an independent copy."""

    @override
    def __getstate__(self) -> NoReturn:
        """Network views cannot be pickled."""

    @override
    def __setstate__(self, state: object) -> NoReturn:
        """Network views cannot be restored from pickle state."""

class AigCut:
    """Implements an isolated view on a single cut in a network.

    This view creates a network from a single cut with a single output `root`
    and a set of `leaves`. This is a standalone structural descriptor; it does
    not inherit from the network type and only exposes read-only inspection
    methods.

    Note:
        This view clears all nodes' visited flags before construction to ensure
        the cut is constructed correctly. The view guarantees that all nodes in
        the view will have a 0 visited flag after construction.
    """

    @overload
    def __init__(self, ntk: Aig, leaves: Sequence[int], root: AigSignal) -> None:
        """Creates a cut view from a network, leaf nodes, and root signal.

        Args:
            ntk: The base network.
            leaves: Vector of leaf nodes (boundary of the cut).
            root: The root signal (output) of the cut.
        """

    @overload
    def __init__(self, ntk: Aig, leaves: Sequence[AigSignal], root: AigSignal) -> None:
        """Creates a cut view from a network, leaf signals, and root signal.

        Args:
            ntk: The base network.
            leaves: Vector of leaf signals (boundary of the cut).
            root: The root signal (output) of the cut.
        """

    def clone(self) -> AigCut:
        """Creates a structural copy of the cut view."""

    def __copy__(self) -> AigCut:
        """Returns a shallow copy of the cut view."""

    def __deepcopy__(self, memo: dict[int, Any]) -> AigCut:
        """Returns a deep copy of the cut view."""

    def nodes(self) -> list[int]:
        """Returns a list of all nodes in the cut view."""

    def gates(self) -> list[int]:
        """Returns a list of all gate nodes in the cut view."""

    def pis(self) -> list[int]:
        """Returns a list of all primary input (leaf) nodes in the cut view."""

    def pos(self) -> list[AigSignal]:
        """Returns a list containing the root signal of the cut view."""

    def is_pi(self, n: int) -> bool:
        """Returns whether ``n`` is a primary input (leaf) in the cut view."""

    @property
    def size(self) -> int:
        """Number of nodes in the cut view."""

    @property
    def num_pis(self) -> int:
        """Number of primary inputs (leaves) in the cut view."""

    @property
    def num_pos(self) -> int:
        """Number of primary outputs (always 1 for cut view)."""

    @property
    def num_gates(self) -> int:
        """Number of logic gates in the cut view."""

    def node_to_index(self, n: int) -> int:
        """Returns the integer index of a node."""

    def index_to_node(self, index: int) -> int:
        """Returns the node for an index."""

    def to_index_list(self) -> AigIndexList:
        """Converts the cut view to an index-list encoding.

        Only the cut's restricted node set is encoded. The resulting index list
        can be decoded into a standalone Aig via ``AigIndexList.to_aig()``.

        Returns:
            The corresponding index-list representation.

        Raises:
            ValueError: If the leaves do not cover all paths from the inputs to the root.
        """

class AigRegister:
    """Represents metadata for one sequential register."""

    @overload
    def __init__(self) -> None:
        """Creates a default register descriptor."""

    @overload
    def __init__(self, register: AigRegister) -> None:
        """Copies a register descriptor."""

    @property
    def control(self) -> str:
        """Optional control signal."""

    @control.setter
    def control(self, arg: str, /) -> None: ...
    @property
    def init(self) -> int:
        """Initial value of the register."""

    @init.setter
    def init(self, arg: int, /) -> None: ...
    @property
    def type(self) -> str:
        """Register type/category."""

    @type.setter
    def type(self, arg: str, /) -> None: ...

class SequentialAig(Aig):
    """Represents a sequential network with register interfaces."""

    def __init__(self) -> None:
        """Creates an empty sequential network."""

    @override
    def clone(self) -> SequentialAig:
        """Creates an independent copy."""

    @override
    def __copy__(self) -> SequentialAig:
        """Returns an independent copy."""

    @override
    def __deepcopy__(self, memo: dict[int, Any]) -> SequentialAig:
        """Returns an independent copy."""

    @override
    def create_pi(self) -> AigSignal:
        """Creates a primary input."""

    @override
    def create_po(self, f: AigSignal) -> int:
        """Creates a primary output."""

    def create_ro(self) -> AigSignal:
        """Creates a register output node."""

    def create_ri(self, f: AigSignal) -> int:
        """Creates a register input signal."""

    @property
    @override
    def is_combinational(self) -> bool:
        """Whether the network is combinational."""

    def is_ci(self, n: int) -> bool:
        """Returns whether ``n`` is a combinational input."""

    @override
    def is_pi(self, n: int) -> bool:
        """Returns whether ``n`` is a primary input."""

    def is_ro(self, n: int) -> bool:
        """Returns whether ``n`` is a register output."""

    @property
    @override
    def num_pis(self) -> int:
        """Number of primary inputs."""

    @property
    @override
    def num_pos(self) -> int:
        """Number of primary outputs."""

    @property
    def num_cis(self) -> int:
        """Number of combinational inputs."""

    @property
    def num_cos(self) -> int:
        """Number of combinational outputs."""

    @property
    def num_registers(self) -> int:
        """Number of registers."""

    @override
    def pi_at(self, index: int) -> int:
        """Returns primary input at ``index``."""

    @override
    def po_at(self, index: int) -> AigSignal:
        """Returns primary output at ``index``."""

    def ci_at(self, index: int) -> int:
        """Returns combinational input at ``index``."""

    def co_at(self, index: int) -> AigSignal:
        """Returns combinational output at ``index``."""

    def ro_at(self, index: int) -> int:
        """Returns register output at ``index``."""

    def ri_at(self, index: int) -> AigSignal:
        """Returns register input at ``index``."""

    def set_register(self, index: int, reg: AigRegister) -> None:
        """Sets metadata for register ``index``."""

    def register_at(self, index: int) -> AigRegister:
        """Returns metadata for register ``index``."""

    @override
    def pi_index(self, n: int) -> int:
        """Returns PI index of node ``n``."""

    @override
    def po_index(self, s: AigSignal) -> int:
        """Returns the first PO index driven by signal ``s``."""

    def ci_index(self, n: int) -> int:
        """Returns CI index of node ``n``."""

    def co_index(self, s: AigSignal) -> int:
        """Returns CO index of signal ``s``."""

    def ro_index(self, n: int) -> int:
        """Returns RO index of node ``n``."""

    def ri_index(self, s: AigSignal) -> int:
        """Returns RI index of signal ``s``."""

    def ro_to_ri(self, s: AigSignal) -> AigSignal:
        """Maps a register output signal to its input."""

    def ri_to_ro(self, s: AigSignal) -> int:
        """Maps a register input signal to its output."""

    @override
    def to_index_list(self) -> NoReturn:
        """Sequential networks cannot be encoded as combinational index lists."""

    @override
    def to_graph_tensors(
        self,
        node_encoding: NodeTensorEncoding = ...,
        edge_encoding: EdgeTensorEncoding = ...,
        *,
        levels: bool = True,
        fanouts: bool = False,
        node_tts: bool = False,
    ) -> NoReturn:
        """Sequential networks cannot be exported as combinational graph tensors."""

    @override
    def __getstate__(self) -> NoReturn:
        """Sequential networks are not pickleable via combinational index-list state."""

    @override
    def __setstate__(self, state: object) -> NoReturn:
        """Sequential networks cannot be restored from combinational index-list state."""

    @override
    def to_edge_list(self, regular_weight: int = 0, inverted_weight: int = 1) -> AigEdgeList:
        """Converts the sequential network to an edge list.

        In addition to the fanin and primary-output edges emitted for combinational networks, one feedback edge per
        register is added, connecting a register input to its register output.

        Args:
            regular_weight: Weight assigned to non-inverted edges.
            inverted_weight: Weight assigned to inverted edges.

        Returns:
            The corresponding edge-list representation.

        Raises:
            ValueError: If a register input has no register output.
        """

    @override
    def pis(self) -> list[int]:
        """Returns all primary input nodes."""

    @override
    def pos(self) -> list[AigSignal]:
        """Returns all primary output signals."""

    def cis(self) -> list[int]:
        """Returns all combinational input nodes."""

    def cos(self) -> list[AigSignal]:
        """Returns all combinational output signals."""

    def ros(self) -> list[int]:
        """Returns all register output nodes."""

    def ris(self) -> list[AigSignal]:
        """Returns all register input signals."""

    def registers(self) -> list[tuple[AigSignal, int]]:
        """Returns all register pairs as ``(ri_signal, ro_node)`` tuples."""

class Klut:
    """A combinational network of arbitrary truth-table gates.

    Signals and nodes are integer handles. Constants 0 and 1 are distinct nodes;
    inversion uses create_not(), not complemented edges. A LUT has at most 32 fanins.
    """

    @overload
    def __init__(self) -> None:
        """Creates an empty k-LUT network."""

    @overload
    def __init__(self, ntk: Klut) -> None:
        """Creates an independent structural copy, discarding augmented view metadata."""

    def create_node(self, children: Sequence[int], function: aigverse.utils.TruthTable) -> int:
        """Creates a LUT with the given ordered fanins and truth table.

        Args:
            children: Existing signals, at most 32. The first fanin is truth-table variable 0.
            function: A truth table with one variable per fanin; zero fanins create a constant.

        Returns:
            The signal of the structurally hashed LUT.

        Raises:
            ValueError: If the fanin count exceeds 32 or differs from the truth-table dimension.
            IndexError: If a fanin in the unsigned 64-bit range does not exist.
            TypeError: If a fanin cannot be converted to an unsigned 64-bit integer.
        """

    def node_function(self, n: int) -> aigverse.utils.TruthTable:
        """Returns an independent copy of the node's local truth table."""

    def create_lt(self, a: int, b: int) -> int:
        """Creates a LUT computing a < b."""

    def create_le(self, a: int, b: int) -> int:
        """Creates a LUT computing a <= b."""

    def clone(self) -> Klut:
        """Creates an independent copy."""

    def __copy__(self) -> Klut:
        """Returns an independent copy."""

    def __deepcopy__(self, memo: dict[int, Any]) -> Klut:
        """Returns an independent copy."""

    @property
    def size(self) -> int:
        """Number of nodes in the network, including constants."""

    @property
    def num_gates(self) -> int:
        """Number of logic gates in the network."""

    @property
    def num_pis(self) -> int:
        """Number of primary inputs."""

    @property
    def num_pos(self) -> int:
        """Number of primary outputs."""

    def get_node(self, s: int) -> int:
        """Returns the node referenced by a signal."""

    def make_signal(self, n: int) -> int:
        """Creates a signal from a node."""

    def is_complemented(self, s: int) -> bool:
        """Returns whether a signal is complemented."""

    def node_to_index(self, n: int) -> int:
        """Returns the integer index of a node."""

    def index_to_node(self, index: int) -> int:
        """Returns the node for an index."""

    def pi_at(self, index: int) -> int:
        """Returns the primary input node at ``index``."""

    def po_index(self, s: int) -> int:
        """Returns the first primary-output position driven by a signal."""

    def po_at(self, index: int) -> int:
        """Returns the primary output signal at ``index``."""

    def get_constant(self, value: bool) -> int:
        """Returns the constant signal for a Boolean value."""

    def create_pi(self) -> int:
        """Creates and returns a new primary input signal."""

    def create_po(self, f: int) -> int:
        """Creates a primary output from signal ``f``."""

    @property
    def is_combinational(self) -> bool:
        """Whether the network is combinational."""

    def create_buf(self, a: int) -> int:
        """Creates a buffer."""

    def create_not(self, a: int) -> int:
        """Creates an inversion."""

    def create_and(self, a: int, b: int) -> int:
        """Creates an AND."""

    def create_nand(self, a: int, b: int) -> int:
        """Creates a NAND."""

    def create_or(self, a: int, b: int) -> int:
        """Creates an OR."""

    def create_xor(self, a: int, b: int) -> int:
        """Creates an XOR."""

    def create_maj(self, a: int, b: int, c: int) -> int:
        """Creates a majority."""

    def create_ite(self, cond: int, f_then: int, f_else: int) -> int:
        """Creates an if-then-else."""

    def create_xor3(self, a: int, b: int, c: int) -> int:
        """Creates a 3-input XOR."""

    def create_nary_and(self, fs: Sequence[int]) -> int:
        """Creates an n-ary AND."""

    def create_nary_or(self, fs: Sequence[int]) -> int:
        """Creates an n-ary OR."""

    def create_nary_xor(self, fs: Sequence[int]) -> int:
        """Creates an n-ary XOR."""

    def nodes(self) -> list[int]:
        """Returns a list of all nodes in order of creation."""

    def gates(self) -> list[int]:
        """Returns a list of all non-constant and non-PI nodes in order of creation."""

    def pis(self) -> list[int]:
        """Returns a list of all primary input nodes in order of creation."""

    def pos(self) -> list[int]:
        """Returns a list of all primary output signals in order of creation."""

    def fanins(self, n: int) -> list[int]:
        """Returns fanin signals of node ``n``."""

    def fanin_size(self, n: int) -> int:
        """Returns the number of fanins of node ``n``."""

    def fanout_size(self, n: int) -> int:
        """Returns the number of fanouts of node ``n``."""

    def is_constant(self, n: int) -> bool:
        """Returns whether ``n`` is a constant node."""

    def is_pi(self, n: int) -> bool:
        """Returns whether ``n`` is a primary input."""

    def __len__(self) -> int:
        """Returns the number of nodes."""

    def __iter__(self) -> Iterator[int]:
        """Returns an iterator over all nodes."""

    def __contains__(self, value: object) -> bool:
        """Returns whether a node index is contained in the network."""

    def __bool__(self) -> bool:
        """Returns ``True`` for non-trivial networks."""

class NamedKlut(Klut):
    """Extends a network with input/output and node names."""

    @overload
    def __init__(self) -> None:
        """Creates an empty named view."""

    @overload
    def __init__(self, ntk: NamedKlut) -> None:
        """Copies names while sharing network storage. Use clone() for independence."""

    @overload
    def __init__(self, ntk: Klut) -> None:
        """Creates a named view sharing the network's storage. Use clone() for independence."""

    @override
    def create_pi(self, name: str = "") -> int:
        """Creates a primary input with an optional name."""

    @override
    def create_po(self, f: int, name: str = "") -> int:
        """Creates a primary output with an optional name."""

    def set_network_name(self, name: str) -> None:
        """Sets the network name."""

    def get_network_name(self) -> str:
        """Returns the network name."""

    def has_name(self, s: int) -> bool:
        """Returns whether signal ``s`` has a name."""

    def set_name(self, s: int, name: str) -> None:
        """Assigns a name to signal ``s``."""

    def get_name(self, s: int) -> str:
        """Returns the name of signal ``s``."""

    def has_output_name(self, index: int) -> bool:
        """Returns whether output ``index`` has a name."""

    def set_output_name(self, index: int, name: str) -> None:
        """Sets the name of output ``index``."""

    def get_output_name(self, index: int) -> str:
        """Returns the name of output ``index``."""

    @override
    def clone(self) -> NamedKlut:
        """Creates an independent copy."""

    @override
    def __copy__(self) -> NamedKlut:
        """Returns an independent copy."""

    @override
    def __deepcopy__(self, memo: dict[int, Any]) -> NamedKlut:
        """Returns an independent copy."""

class DepthKlut(Klut):
    """Extends a network with depth information."""

    @overload
    def __init__(self) -> None:
        """Creates an empty depth view."""

    @overload
    def __init__(self, ntk: Klut) -> None:
        """Creates a depth view sharing the network's storage. Use clone() for independence."""

    @property
    def num_levels(self) -> int:
        """Current network depth in levels."""

    def level(self, n: int) -> int:
        """Returns the level of node ``n``."""

    def is_on_critical_path(self, n: int) -> bool:
        """Returns whether node ``n`` was on a critical path at the last ``update_levels()``."""

    def update_levels(self) -> None:
        """Recomputes level information."""

    @override
    def create_po(self, f: int) -> int:
        """Creates an output and updates depth information."""

    @override
    def clone(self) -> DepthKlut:
        """Creates an independent copy."""

    @override
    def __copy__(self) -> DepthKlut:
        """Returns an independent copy."""

    @override
    def __deepcopy__(self, memo: dict[int, Any]) -> DepthKlut:
        """Returns an independent copy."""

class FanoutKlut(Klut):
    """Extends a network with fanout information."""

    @overload
    def __init__(self) -> None:
        """Creates an empty fanout view."""

    @overload
    def __init__(self, ntk: Klut) -> None:
        """Creates a fanout view sharing the network's storage. Use clone() for independence."""

    def fanouts(self, n: int) -> list[int]:
        """Returns the gate fanouts of node ``n``; primary outputs are excluded."""

    @override
    def clone(self) -> FanoutKlut:
        """Creates an independent copy."""

    @override
    def __copy__(self) -> FanoutKlut:
        """Returns an independent copy."""

    @override
    def __deepcopy__(self, memo: dict[int, Any]) -> FanoutKlut:
        """Returns an independent copy."""

class AigEdge:
    """Represents a directed edge in a logic network graph. A weight attribute may encode inversion."""

    @overload
    def __init__(self) -> None:
        """Creates an empty edge.

        The default edge has zero-initialized endpoints and weight.
        """

    @overload
    def __init__(self, source: int, target: int, weight: int = 0) -> None:
        """Creates an edge with explicit source, target, and weight.

        Args:
            source: Source node identifier.
            target: Target node identifier.
            weight: Optional edge weight. Defaults to ``0``.
        """

    @property
    def source(self) -> int:
        """Source node identifier."""

    @source.setter
    def source(self, arg: int, /) -> None: ...
    @property
    def target(self) -> int:
        """Target node identifier."""

    @target.setter
    def target(self, arg: int, /) -> None: ...
    @property
    def weight(self) -> int:
        """Edge weight value."""

    @weight.setter
    def weight(self, arg: int, /) -> None: ...
    @override
    def __eq__(self, other: object) -> bool:
        """Checks whether two edges are equal.

        Args:
            other: Object to compare.

        Returns:
            ``True`` if ``other`` is an edge with equal fields, otherwise ``False``.
        """

    @override
    def __ne__(self, other: object) -> bool:
        """Checks whether two edges are not equal.

        Args:
            other: Object to compare.

        Returns:
            ``True`` if ``other`` is not equal to this edge.
        """

class AigEdgeList:
    """Represents a list of edges associated with a network."""

    @overload
    def __init__(self) -> None:
        """Creates an empty edge list."""

    @overload
    def __init__(self, ntk: Aig) -> None:
        """Creates an edge list for a given network.

        Args:
            ntk: Network associated with the edge list.
        """

    @overload
    def __init__(self, edges: Sequence[AigEdge]) -> None:
        """Creates an edge list from existing edges.

        Args:
            edges: Initial edge collection.
        """

    @overload
    def __init__(self, ntk: Aig, edges: Sequence[AigEdge]) -> None:
        """Creates an edge list with network and edge collection.

        Args:
            ntk: Network associated with the edge list.
            edges: Initial edge collection.
        """

    @property
    def ntk(self) -> Aig:
        """Underlying network associated with this list."""

    @ntk.setter
    def ntk(self, arg: Aig, /) -> None: ...
    @property
    def edges(self) -> list[AigEdge]:
        """Stored edges in insertion order."""

    @edges.setter
    def edges(self, arg: Sequence[AigEdge], /) -> None: ...
    def append(self, edge: AigEdge) -> None:
        """Appends an edge to the list.

        Args:
            edge: Edge to append.
        """

    def clear(self) -> None:
        """Removes all edges from the list."""

    def __iter__(self) -> Iterator[AigEdge]:
        """Returns an iterator over stored edges."""

    def __len__(self) -> int:
        """Returns the number of edges."""

    def __getitem__(self, index: int) -> AigEdge:
        """Returns the edge at a given position.

        Args:
            index: Edge index. Negative indices are supported.

        Returns:
            The edge at the requested position.

        Raises:
            IndexError: If ``index`` is out of bounds.
        """

    def __setitem__(self, index: int, edge: AigEdge) -> None:
        """Replaces the edge at a given position.

        Args:
            index: Edge index. Negative indices are supported.
            edge: Replacement edge.

        Raises:
            IndexError: If ``index`` is out of bounds.
        """

class AigIndexList:
    """Represents an index-list encoding of an AIG network."""

    @overload
    def __init__(self, num_pis: int = 0) -> None:
        """Creates an empty index list with a given number of primary inputs.

        Args:
            num_pis: Number of primary inputs to initialize.
        """

    @overload
    def __init__(self, values: Sequence[int]) -> None:
        """Creates an index list from raw integer values.

        Args:
            values: Raw index-list encoding values.
        """

    def raw(self) -> list[int]:
        """Returns the raw integer encoding.

        Returns:
            A list of encoded index-list values.
        """

    @property
    def size(self) -> int:
        """Number of raw entries in the encoding."""

    @property
    def num_gates(self) -> int:
        """Number of encoded gates."""

    @property
    def num_pis(self) -> int:
        """Number of encoded primary inputs."""

    @property
    def num_pos(self) -> int:
        """Number of encoded primary outputs."""

    def add_inputs(self, n: int = 1) -> None:
        """Appends primary inputs to the encoding.

        Args:
            n: Number of inputs to append.
        """

    def add_and(self, lit0: int, lit1: int) -> int:
        """Appends an AND gate to the encoding.

        Args:
            lit0: First fanin literal.
            lit1: Second fanin literal.
        """

    def add_xor(self, lit0: int, lit1: int) -> int:
        """Appends an XOR gate to the encoding.

        Args:
            lit0: First fanin literal.
            lit1: Second fanin literal.
        """

    def add_output(self, lit: int) -> None:
        """Appends a primary output literal.

        Args:
            lit: Output literal.
        """

    def clear(self) -> None:
        """Clears all encoded data."""

    def to_aig(self) -> Aig:
        """Decodes the index list into an AIG network.

        Returns:
            A decoded AIG network.
        """

    def gates(self) -> list[tuple[int, int]]:
        """Returns encoded gate fanins as literal pairs.

        Returns:
            A list of ``(lit0, lit1)`` tuples for each gate.
        """

    def pos(self) -> list[int]:
        """Returns encoded primary output literals.

        Returns:
            A list of output literals.
        """

    def __iter__(self) -> Iterator[int]:
        """Returns an iterator over the raw encoding values."""

    def __getitem__(self, index: int) -> int:
        """Returns one raw encoding value by index.

        Args:
            index: Position in the raw encoding.

        Returns:
            The raw value at ``index``.

        Raises:
            IndexError: If ``index`` is out of range.
        """

    def __setitem__(self, index: int, value: int) -> None:
        """Sets one raw encoding value by index.

        Args:
                index: Position in the raw encoding.
                value: Replacement raw value.

        Raises:
                IndexError: If ``index`` is out of range.
        """

    def __len__(self) -> int:
        """Returns the number of raw encoding entries."""
