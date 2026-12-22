#include "aigverse/networks/network_bindings.hpp"
#include "aigverse/types.hpp"

#include <kitty/constructors.hpp>
#include <nanobind/nanobind.h>
#include <nanobind/stl/vector.h>  // NOLINT(misc-include-cleaner)

#include <cstdint>
#include <utility>
#include <vector>

namespace aigverse
{
namespace
{
namespace nb = nanobind;

// Integer handles carry no network identity, so validation establishes only the local index range.
uint64_t create_node(klut& ntk, const std::vector<uint64_t>& children, const truth_table& function)
{
    if (children.size() > klut::max_fanin_size)
    {
        throw nb::value_error("a LUT supports at most 32 fanins");
    }
    if (function.num_vars() != children.size())
    {
        throw nb::value_error("truth table variable count must equal the number of fanins");
    }
    detail::check_arg(ntk, children);
    return ntk.create_node(children, function);
}

auto comparison_gate(const char* binary)
{
    // The native comparators at the pinned revision reverse the ordered truth-table variables.
    truth_table function(2);
    kitty::create_from_binary_string(function, binary);
    return [function = std::move(function)](klut& ntk, const uint64_t a, const uint64_t b)
    { return create_node(ntk, {a, b}, function); };
}
}  // namespace

void bind_klut_networks(nanobind::module_& m)  // NOLINT(misc-use-internal-linkage)
{
    nb::class_<klut> network(m, "Klut", R"pb(A combinational network of arbitrary truth-table gates.

Signals and nodes are integer handles. Constants 0 and 1 are distinct nodes;
inversion uses create_not(), not complemented edges. A LUT has at most 32 fanins.)pb");
    network.def(nb::init<>(), R"pb(Creates an empty k-LUT network.)pb")
        .def(
            "__init__", [](klut* self, const klut& ntk) { new (self) klut(ntk.clone()); }, nb::arg("ntk"),
            R"pb(Creates an independent structural copy, discarding augmented view metadata.)pb")
        .def("create_node", &create_node, nb::arg("children"), nb::arg("function"),
             R"pb(Creates a LUT with the given ordered fanins and truth table.

Args:
    children: Existing signals, at most 32. The first fanin is truth-table variable 0.
    function: A truth table with one variable per fanin; zero fanins create a constant.

Returns:
    The signal of the structurally hashed LUT.

Raises:
    ValueError: If the fanin count exceeds 32 or differs from the truth-table dimension.
    IndexError: If a fanin in the unsigned 64-bit range does not exist.
    TypeError: If a fanin cannot be converted to an unsigned 64-bit integer.)pb")
        // Return by value so Python cannot mutate the shared truth-table cache.
        .def("node_function", detail::checked(&klut::node_function), nb::arg("n"),
             R"pb(Returns an independent copy of the node's local truth table.)pb")
        .def("create_lt", comparison_gate("0100"), nb::arg("a"), nb::arg("b"), R"pb(Creates a LUT computing a < b.)pb")
        .def("create_le", comparison_gate("1101"), nb::arg("a"), nb::arg("b"), R"pb(Creates a LUT computing a <= b.)pb")
        .def("is_function", detail::checked(&klut::is_function), nb::arg("n"),
             R"pb(Returns whether the node is a LUT gate.)pb")
        .def(
            "constant_value",
            [](const klut& ntk, const uint64_t n)
            {
                detail::check_node(ntk, n);
                if (!ntk.is_constant(n))
                {
                    throw nb::value_error("node is not a constant");
                }
                return ntk.constant_value(n);
            },
            nb::arg("n"), R"pb(Returns the Boolean value of a constant node.)pb");
    detail::bind_structure(network, "Klut");
    detail::bind_views<klut>(m, "Klut");
}
}  // namespace aigverse
