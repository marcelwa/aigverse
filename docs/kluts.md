---
file_format: mystnb
kernelspec:
  name: python3
mystnb:
  number_source_lines: true
---

# k-LUT Networks

{py:class}`~aigverse.networks.Klut` represents a combinational network whose gates are lookup tables (LUTs).
Each gate stores a Boolean truth table over its ordered fanins. Signals and node handles are Python integers;
the two constant nodes are `0` and `1`. Use `create_not(signal)` for inversion: Python's `~signal` complements the
integer handle and is not a network operation.

For AIG mapping, truth-table simulation, SAT equivalence checking, cleanup, and conversion back to AIGs,
see [LUT Mapping and Conversion](algorithms.md#lut-mapping-and-conversion).

## Constructing and inspecting LUTs

```{code-cell} ipython3
from aigverse.networks import Klut
from aigverse.utils import TruthTable

ntk = Klut()
a = ntk.create_pi()
b = ntk.create_pi()

function = TruthTable(2)
function.create_from_binary_string("0010")
gate = ntk.create_node([a, b], function)
ntk.create_po(gate)

assert ntk.fanins(gate) == [a, b]
assert ntk.node_function(gate) == function
print(ntk)
```

The first fanin is truth-table variable 0, the least significant bit of an assignment index. The example's
`0010` table is true only when `a` is true and `b` is false. A table must have exactly one variable per fanin, and
zero fanins produce a constant. A gate supports at most 32 fanins, but truth tables, and the BLIF covers read or
written for them, grow exponentially with fanin count.

The n-ary AND, OR, and XOR helpers build trees of binary LUTs. Identical ordered fanins and truth tables reuse the
existing gate. Handles must belong to the network receiving the call: integers do not carry a network identity.

## Names, depth, fanouts, and copies

{py:class}`~aigverse.networks.NamedKlut` adds signal and output names. {py:class}`~aigverse.networks.DepthKlut`
adds LUT levels, and {py:class}`~aigverse.networks.FanoutKlut` adds gate fanout lists.

```{code-cell} ipython3
import copy

from aigverse.networks import DepthKlut, FanoutKlut, NamedKlut

named = NamedKlut()
x = named.create_pi("x")
y = named.create_pi("y")
named.create_po(named.create_and(x, y), "result")

depth = DepthKlut(named)
fanout = FanoutKlut(named)
assert depth.num_levels == 1
assert fanout.fanouts(x) == [named.po_at(0)]

independent = copy.deepcopy(named)
independent.create_po(independent.create_not(x), "inverted")
assert named.num_pos == 1
```

View constructors share storage with their argument; `clone()`, `copy.copy()`, and `copy.deepcopy()` return
independent networks. After adding outputs through another alias, call `update_levels()` to refresh the depth.
`update_fanout()` rebuilds fanout lists, which exclude primary outputs. `NamedKlut(named)` copies the names but
shares the nodes.

## BLIF import and export

{py:func}`~aigverse.io.read_blif_into_klut` reads one flat combinational BLIF model ending with `.end` into a `NamedKlut`;
{py:func}`~aigverse.io.write_blif` writes a `Klut` or one of its views.

```{code-cell} ipython3
from pathlib import Path
from tempfile import TemporaryDirectory

from aigverse.io import read_blif_into_klut, write_blif

with TemporaryDirectory() as directory:
    path = Path(directory) / "network.blif"
    write_blif(named, path)
    restored = read_blif_into_klut(path)

assert restored.get_name(restored.pi_at(0)) == "x"
assert restored.get_output_name(0) == "result"
```

BLIF preserves primary-input and primary-output names and order, including repeated output drivers. Internal
nodes are unnamed on import. The writer uses model name `top`, renames internal nodes, omits gates that do not reach
an output, and may add buffer LUTs for primary outputs, so round trips preserve interface behavior, not gate counts
or node identities.

The reader accepts `.model`, `.inputs`, `.outputs`, `.names`, and `.end`, comments, line continuations, and on-set
or off-set covers. Malformed covers, missing drivers, cycles, latches, hierarchy, library cells, and names that are
not valid UTF-8 raise `RuntimeError`. The writer raises `ValueError` for interface names that are empty, contain
whitespace, control characters, `#`, or backslash, or name different drivers, including the reserved constant names
`new_n0` and `new_n1`.
