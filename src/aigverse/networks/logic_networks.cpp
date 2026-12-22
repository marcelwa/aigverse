//
// Created by marcel on 03.09.25.
//

#include "aigverse/networks/edge_list.hpp"
#include "aigverse/networks/graph_tensors.hpp"
#include "aigverse/networks/index_list.hpp"
#include "aigverse/types.hpp"

#include <fmt/format.h>
#include <mockturtle/networks/sequential.hpp>
#include <mockturtle/traits.hpp>
#include <mockturtle/views/cut_view.hpp>
#include <mockturtle/views/depth_view.hpp>
#include <mockturtle/views/fanout_view.hpp>
#include <mockturtle/views/names_view.hpp>
#include <nanobind/nanobind.h>
#include <nanobind/stl/optional.h>    // NOLINT(misc-include-cleaner)
#include <nanobind/stl/pair.h>        // NOLINT(misc-include-cleaner)
#include <nanobind/stl/string.h>      // NOLINT(misc-include-cleaner)
#include <nanobind/stl/tuple.h>       // NOLINT(misc-include-cleaner)
#include <nanobind/stl/unique_ptr.h>  // NOLINT(misc-include-cleaner)
#include <nanobind/stl/vector.h>      // NOLINT(misc-include-cleaner)

#include <algorithm>
#include <cctype>
#include <cstddef>
#include <cstdint>
#include <exception>
#include <functional>
#include <memory>
#include <string>
#include <type_traits>
#include <utility>
#include <vector>

namespace aigverse
{

namespace detail
{

namespace
{

/**
 * @brief C++20 `std::construct_at` backport for C++17.
 *
 * Constructs an object of type `T` in the pre-allocated storage pointed to by `p`.
 * This is the proper way to construct an object in uninitialized memory (e.g., in
 * nanobind's `__setstate__`).
 *
 * @tparam T Type of object to construct.
 * @tparam Args Constructor argument types.
 * @param p Pointer to pre-allocated, uninitialized storage for `T`.
 * @param args Constructor arguments forwarded to `T`.
 * @return Pointer to the constructed object.
 * @note Once the project moves to C++20, replace usages with
 * `std::construct_at` and remove this backport.
 */
template <typename T, typename... Args>
constexpr T* construct_at(T* p, Args&&... args) noexcept(std::is_nothrow_constructible_v<T, Args...>)
{
    ::new (static_cast<void*>(p)) T(std::forward<Args>(args)...);
    return p;
}
/**
 * @brief Collects all nodes in the network.
 *
 * @tparam Ntk Network type.
 * @param ntk Network instance.
 * @return Vector of all nodes in the network.
 */
template <typename Ntk>
std::vector<mockturtle::node<Ntk>> collect_nodes(const Ntk& ntk)
{
    std::vector<mockturtle::node<Ntk>> nodes;
    nodes.reserve(ntk.size());
    ntk.foreach_node([&nodes](const auto& n) { nodes.push_back(n); });
    return nodes;
}
/**
 * @brief Creates a Python iterator over the nodes of the network.
 *
 * @tparam Ntk Network type.
 * @param ntk Network instance.
 * @return Python iterator over the nodes of the network.
 */
template <typename Ntk>
nanobind::object make_node_iterator(const Ntk& ntk)
{
    namespace nb = nanobind;

    return nb::module_::import_("builtins").attr("iter")(nb::cast(collect_nodes(ntk)));
}
/**
 * @brief Checks if the network contains a specific node.
 *
 * @tparam Ntk Network type.
 * @param ntk Network instance.
 * @param value Node to check for.
 * @return `true` if the node is in the network, `false` otherwise.
 */
template <typename Ntk>
bool contains_node(const Ntk& ntk, const nanobind::object& value)
{
    namespace nb = nanobind;

    if (!nb::isinstance<nb::int_>(value))
    {
        return false;
    }

    const auto node_index = nb::cast<int64_t>(value);
    return node_index >= 0 && static_cast<uint64_t>(node_index) < static_cast<uint64_t>(ntk.size());
}

/**
 * @brief Validates that a node id refers to an existing node in the network.
 *
 * Several native network/view methods index per-node storage directly by node id without any bounds checking of
 * their own (only debug-only asserts), which is undefined behavior for out-of-range ids. This guard turns such
 * calls into a well-defined Python exception instead. It compares the full handle because `node_to_index()`
 * narrows it to `uint32_t`.
 *
 * @tparam NetworkOrView Network or network-view type exposing `size()`.
 * @tparam NodeType Integer node handle type.
 * @param ntk Network or view instance.
 * @param n Node id to validate.
 * @throws nanobind::index_error If `n` is not a valid node id for `ntk`.
 */
template <typename NetworkOrView, typename NodeType>
void check_node(const NetworkOrView& ntk, const NodeType& n)
{
    namespace nb = nanobind;

    if (static_cast<uint64_t>(n) >= static_cast<uint64_t>(ntk.size()))
    {
        throw nb::index_error("node index out of range");
    }
}

/**
 * @brief Copies the gate levels of one depth view into another over the same nodes.
 *
 * A depth view built from a network computes levels only for nodes in the transitive fanin of its outputs, so gates
 * without a path to an output would otherwise start at level 0. Inputs are skipped because the source's level map
 * does not cover inputs created after its last gate.
 */
template <typename Ntk>
void copy_gate_levels(const mockturtle::depth_view<Ntk>& from, mockturtle::depth_view<Ntk>& to)
{
    from.foreach_node(
        [&](const auto& n)
        {
            if (from.fanin_size(n) != 0)
            {
                to.set_level(n, from.level(n));
            }
        });
}

/**
 * @brief Copies a view onto an independent clone of its network.
 *
 * Native view copies share the network storage with their source, and depth/fanout copies also share their node maps,
 * which point back at the source view.
 *
 * @tparam Ntk Underlying network type.
 * @tparam View Named, depth, fanout, or sequential view over `Ntk`.
 * @param view View to copy.
 * @return Heap-allocated copy, so that registered events and node maps refer to its final address.
 */
template <typename Ntk, typename View>
std::unique_ptr<View> clone_view(const View& view)
{
    if constexpr (std::is_same_v<View, mockturtle::names_view<Ntk>>)
    {
        auto result                = std::make_unique<View>(view);
        static_cast<Ntk&>(*result) = view.Ntk::clone();
        return result;
    }
    else if constexpr (std::is_same_v<View, mockturtle::sequential<Ntk>>)
    {
        auto result                  = std::make_unique<View>(view.Ntk::clone()._storage);
        *result->_sequential_storage = *view._sequential_storage;
        return result;
    }
    else
    {
        auto result      = std::make_unique<View>();
        result->_storage = view.Ntk::clone()._storage;
        if constexpr (std::is_same_v<View, mockturtle::depth_view<Ntk>>)
        {
            result->update_levels();
            copy_gate_levels(view, *result);
        }
        else
        {
            result->update_fanout();
        }
        return result;
    }
}

template <typename Ntk>
void check_arg(const Ntk& ntk, const mockturtle::signal<Ntk>& s)
{
    check_node(ntk, ntk.get_node(s));
}

template <typename Ntk>
void check_arg(const Ntk& ntk, const std::vector<mockturtle::signal<Ntk>>& fs)
{
    for (const auto& f : fs)
    {
        check_arg(ntk, f);
    }
}

template <typename Ntk>
void check_arg(const Ntk& /*ntk*/, const std::string& /*name*/)
{}

/**
 * @brief Wraps a member function so that its signal arguments are validated before the call.
 */
template <typename Ntk, typename Result, typename... Args>
auto checked(Result (Ntk::*fn)(Args...))
{
    return [fn](Ntk& ntk, Args... args)
    {
        (check_arg(ntk, args), ...);
        return (ntk.*fn)(args...);
    };
}

/**
 * @brief Wraps an indexed accessor so that its index is validated against `count(ntk)` before the call.
 */
template <typename Ntk, typename Result, typename Count, typename... Rest>
auto checked_at(Result (Ntk::*at)(uint32_t, Rest...) const, Count count)
{
    return [at, count](const Ntk& ntk, const uint32_t index, Rest... rest)
    {
        if (index >= std::invoke(count, ntk))
        {
            throw nanobind::index_error("index out of range");
        }
        return (ntk.*at)(index, rest...);
    };
}

template <typename Ntk, typename Count>
auto checked_at(void (Ntk::*at)(uint32_t, mockturtle::register_t), Count count)
{
    return [at, count](Ntk& ntk, const uint32_t index, const mockturtle::register_t& reg)
    {
        if (index >= std::invoke(count, ntk))
        {
            throw nanobind::index_error("index out of range");
        }
        (ntk.*at)(index, reg);
    };
}

}  // namespace

void bind_tensor_encodings(const nanobind::module_& m)  // NOLINT(misc-use-internal-linkage)
{
    namespace nb = nanobind;

    nb::enum_<aigverse::node_tensor_encoding>(m, "NodeTensorEncoding",
                                              R"pb(Node encoding mode for exported graph tensors.

    All node features use `float32`; only the categorical encoding scheme changes.
    - `INTEGER`: Node classes are scalar labels in the first feature column.
    - `ONE_HOT`: Node classes are one-hot vectors in `[constant, pi, gate, po]` order.)pb")
        .value("INTEGER", aigverse::node_tensor_encoding::INTEGER,
               R"pb(Scalar node labels in the first feature column: 0=constant, 1=pi, 2=gate, 3=po.)pb")
        .value("ONE_HOT", aigverse::node_tensor_encoding::ONE_HOT,
               R"pb(One-hot node labels in [constant, pi, gate, po] order.)pb");

    nb::enum_<aigverse::edge_tensor_encoding>(m, "EdgeTensorEncoding",
                                              R"pb(Edge encoding mode for exported graph tensors.

    All edge features use `float32`; only the categorical encoding scheme changes.
    - `BINARY`: Edge polarity is binary (regular=0.0, inverted=1.0).
    - `SIGNED`: Edge polarity is signed (regular=+1.0, inverted=-1.0).
    - `ONE_HOT`: Edge polarity is one-hot in `[regular, inverted]` order.)pb")
        .value("BINARY", aigverse::edge_tensor_encoding::BINARY,
               R"pb(Labels are encoded as 0.0 (regular) and 1.0 (inverted).)pb")
        .value("SIGNED", aigverse::edge_tensor_encoding::SIGNED,
               R"pb(Labels are encoded as +1.0 (regular) and -1.0 (inverted).)pb")
        .value("ONE_HOT", aigverse::edge_tensor_encoding::ONE_HOT,
               R"pb(One-hot edge labels in [regular, inverted] order.)pb");
}

template <typename Ntk>
void bind_network(nanobind::module_& m, const std::string& network_name)  // NOLINT(misc-use-internal-linkage)
{
    namespace nb = nanobind;

    // Note: AIG nodes are uint64_t in mockturtle, which nanobind handles via its built-in
    // integer type caster. We cannot (and need not) create nb::class_<Node>. Nodes
    // are simply represented as Python ints.
    using Node = mockturtle::node<Ntk>;  // NOLINT(readability-identifier-naming)

    auto all_caps_network_name = network_name;
    std::transform(all_caps_network_name.begin(), all_caps_network_name.end(), all_caps_network_name.begin(),
                   ::toupper);

    const auto signal_class_doc = fmt::format(
        "Represents a signal in an {}.\n\nSignals point to nodes and may be complemented.", all_caps_network_name);
    const auto network_class_doc = fmt::format("Represents an {} and its structural operations.\n\n"
                                               "Note:\n"
                                               "    to_index_list() keeps combinational structure only.\n"
                                               "    Augmented view metadata is not preserved.",
                                               all_caps_network_name);
    const auto network_init_doc  = fmt::format("Creates an empty {} network.", all_caps_network_name);

    using Signal = mockturtle::signal<Ntk>;  // NOLINT(readability-identifier-naming)
    nb::class_<Signal>(m, fmt::format("{}Signal", network_name).c_str(), signal_class_doc.c_str())
        .def(nb::init<const uint64_t, const bool>(), nb::arg("index"), nb::arg("complement"),
             R"pb(Creates a signal from a node index and complement flag.

    Args:
        index: Node index referenced by the signal.
        complement: Whether the signal is complemented.)pb")
        .def_prop_ro(
            "index", [](const Signal& s) { return s.index; }, R"pb(Node index referenced by the signal.)pb")
        .def_prop_ro(
            "complement", [](const Signal& s) -> bool { return s.complement; },
            R"pb(Whether this signal is complemented.)pb")
        .def_prop_ro(
            "data", [](const Signal& s) { return s.data; }, R"pb(Raw packed signal representation.)pb")
        .def(
            "__hash__", [](const Signal& s) { return std::hash<Signal>{}(s); },
            R"pb(Returns a hash value for dictionary/set usage.)pb")
        .def(
            "__repr__", [](const Signal& s) { return fmt::format("Signal({}{})", s.complement ? "!" : "", s.index); },
            R"pb(Returns a developer-friendly string representation.)pb")
        .def(
            "__eq__",
            [](const Signal& self, const nb::object& other) -> bool
            {
                if (!nb::isinstance<Signal>(other))
                {
                    return false;
                }
                return self == nb::cast<const Signal>(other);
            },
            nb::arg("other"),
            R"pb(Returns whether two signals are equal.

    Args:
        other: Object to compare.

    Returns:
        ``True`` if equal, otherwise ``False``.)pb")
        .def(
            "__ne__",
            [](const Signal& self, const nb::object& other) -> bool
            {
                if (!nb::isinstance<Signal>(other))
                {
                    return true;
                }
                return self != nb::cast<const Signal>(other);
            },
            nb::arg("other"),
            R"pb(Returns whether two signals are not equal.

    Args:
        other: Object to compare.

    Returns:
        ``True`` if not equal, otherwise ``False``.)pb")
        .def(
            "__lt__", [](const Signal& s1, const Signal& s2) { return s1 < s2; }, nb::arg("other"),
            R"pb(Returns whether this signal is ordered before another signal.)pb")
        .def(
            "__invert__", [](const Signal& s) { return !s; }, R"pb(Returns the complemented signal.)pb")
        .def(
            "__pos__", [](const Signal& s) { return +s; }, R"pb(Returns a normalized positive-phase signal.)pb")
        .def(
            "__neg__", [](const Signal& s) { return -s; }, R"pb(Returns a normalized negative-phase signal.)pb")
        .def(
            "__xor__", [](const Signal& s, const bool complement) { return s ^ complement; }, nb::arg("complement"),
            R"pb(XORs the signal phase with a Boolean complement bit.

    Args:
        complement: Complement bit to XOR with the current signal phase.

    Returns:
        A phase-adjusted signal.)pb");

    nb::class_<Ntk>(m, network_name.c_str(), network_class_doc.c_str())
        .def(nb::init<>(), network_init_doc.c_str())
        .def(
            "__init__", [](Ntk* self, const Ntk& ntk) { new (self) Ntk(ntk.clone()); }, nb::arg("ntk"),
            fmt::format(R"pb(Creates an independent copy of an existing {0} network.

    Augmented views such as Named{1} or Depth{1} are accepted as well, in which case
    their extra metadata (names, levels, ...) is discarded and a plain {1} is
    returned. The copy is structural: it does not share storage with ``ntk``.

    Args:
        ntk: The network to copy.)pb",
                        all_caps_network_name, network_name)
                .c_str())
        .def("clone", &Ntk::clone, R"pb(Creates a structural copy of the network.)pb")
        .def_prop_ro("size", &Ntk::size, R"pb(Number of nodes in the network.)pb")
        .def_prop_ro("num_gates", &Ntk::num_gates, R"pb(Number of logic gates in the network.)pb")
        .def_prop_ro("num_pis", &Ntk::num_pis, R"pb(Number of primary inputs.)pb")
        .def_prop_ro("num_pos", &Ntk::num_pos, R"pb(Number of primary outputs.)pb")
        .def("get_node", &Ntk::get_node, nb::arg("s"), R"pb(Returns the node referenced by a signal.)pb")
        .def(
            "make_signal",
            [](const Ntk& ntk, const Node& n)
            {
                check_node(ntk, n);
                return ntk.make_signal(n);
            },
            nb::arg("n"), R"pb(Creates a signal from a node.)pb")
        .def("is_complemented", &Ntk::is_complemented, nb::arg("s"), R"pb(Returns whether a signal is complemented.)pb")
        .def(
            "node_to_index",
            [](const Ntk& ntk, const Node& n)
            {
                check_node(ntk, n);
                return ntk.node_to_index(n);
            },
            nb::arg("n"), R"pb(Returns the integer index of a node.)pb")
        .def("index_to_node", &Ntk::index_to_node, nb::arg("index"), R"pb(Returns the node for an index.)pb")
        .def(
            "pi_index",
            [](const Ntk& ntk, const Node& n)
            {
                check_node(ntk, n);
                return ntk.pi_index(n);
            },
            nb::arg("n"), R"pb(Returns the primary-input position of a node.)pb")
        .def("pi_at", checked_at(&Ntk::pi_at, &Ntk::num_pis), nb::arg("index"),
             R"pb(Returns the primary input node at ``index``.)pb")
        .def("po_index", &Ntk::po_index, nb::arg("s"), R"pb(Returns the primary-output position of a signal.)pb")
        .def("po_at", checked_at(&Ntk::po_at, &Ntk::num_pos), nb::arg("index"),
             R"pb(Returns the primary output signal at ``index``.)pb")
        .def("get_constant", &Ntk::get_constant, nb::arg("value"),
             R"pb(Returns the constant signal for a Boolean value.)pb")
        .def("create_pi", &Ntk::create_pi, R"pb(Creates and returns a new primary input signal.)pb")
        .def("create_po", checked(&Ntk::create_po), nb::arg("f"), R"pb(Creates a primary output from signal ``f``.)pb")
        .def_prop_ro("is_combinational", &Ntk::is_combinational, R"pb(Whether the network is combinational.)pb")
        .def("create_buf", checked(&Ntk::create_buf), nb::arg("a"), R"pb(Creates a buffer.)pb")
        .def("create_not", checked(&Ntk::create_not), nb::arg("a"), R"pb(Creates an inversion.)pb")
        .def("create_and", checked(&Ntk::create_and), nb::arg("a"), nb::arg("b"), R"pb(Creates an AND.)pb")
        .def("create_nand", checked(&Ntk::create_nand), nb::arg("a"), nb::arg("b"), R"pb(Creates a NAND.)pb")
        .def("create_or", checked(&Ntk::create_or), nb::arg("a"), nb::arg("b"), R"pb(Creates an OR.)pb")
        .def("create_nor", checked(&Ntk::create_nor), nb::arg("a"), nb::arg("b"), R"pb(Creates a NOR.)pb")
        .def("create_xor", checked(&Ntk::create_xor), nb::arg("a"), nb::arg("b"), R"pb(Creates an XOR.)pb")
        .def("create_xnor", checked(&Ntk::create_xnor), nb::arg("a"), nb::arg("b"), R"pb(Creates an XNOR.)pb")
        .def("create_lt", checked(&Ntk::create_lt), nb::arg("a"), nb::arg("b"),
             R"pb(Creates a less-than comparator.)pb")
        .def("create_le", checked(&Ntk::create_le), nb::arg("a"), nb::arg("b"),
             R"pb(Creates a less-or-equal comparator.)pb")
        .def("create_maj", checked(&Ntk::create_maj), nb::arg("a"), nb::arg("b"), nb::arg("c"),
             R"pb(Creates a majority.)pb")
        .def("create_ite", checked(&Ntk::create_ite), nb::arg("cond"), nb::arg("f_then"), nb::arg("f_else"),
             R"pb(Creates an if-then-else.)pb")
        .def("create_xor3", checked(&Ntk::create_xor3), nb::arg("a"), nb::arg("b"), nb::arg("c"),
             R"pb(Creates a 3-input XOR.)pb")
        .def("create_nary_and", checked(&Ntk::create_nary_and), nb::arg("fs"), R"pb(Creates an n-ary AND.)pb")
        .def("create_nary_or", checked(&Ntk::create_nary_or), nb::arg("fs"), R"pb(Creates an n-ary OR.)pb")
        .def("create_nary_xor", checked(&Ntk::create_nary_xor), nb::arg("fs"), R"pb(Creates an n-ary XOR.)pb")
        .def(
            "clone_node",
            [](Ntk& ntk, const Ntk& other, const Node& source, const std::vector<Signal>& children)
            {
                check_node(other, source);
                if (!other.is_and(source) || children.size() != other.fanin_size(source))
                {
                    throw nb::value_error("source must be a gate with one child per fanin");
                }
                check_arg(ntk, children);
                return ntk.clone_node(other, source, children);
            },
            nb::arg("other"), nb::arg("source"), nb::arg("children"),
            R"pb(Clones one node from ``other`` into this network.)pb")
        .def(
            "nodes", [](const Ntk& ntk) { return collect_nodes(ntk); },
            R"pb(Returns a list of all nodes in order of creation.)pb")
        .def(
            "gates",
            [](const Ntk& ntk)
            {
                std::vector<Node> gates;
                gates.reserve(ntk.num_gates());
                ntk.foreach_gate([&gates](const auto& g) { gates.push_back(g); });
                return gates;
            },
            R"pb(Returns a list of all non-constant and non-PI nodes in order of creation.)pb")
        .def(
            "pis",
            [](const Ntk& ntk)
            {
                std::vector<Node> pis;
                pis.reserve(ntk.num_pis());
                ntk.foreach_pi([&pis](const auto& pi) { pis.push_back(pi); });
                return pis;
            },
            R"pb(Returns a list of all primary input nodes in order of creation.)pb")
        .def(
            "pos",
            [](const Ntk& ntk)
            {
                std::vector<Signal> pos;
                pos.reserve(ntk.num_pos());
                ntk.foreach_po([&pos](const auto& po) { pos.push_back(po); });
                return pos;
            },
            R"pb(Returns a list of all primary output signals in order of creation.)pb")
        .def(
            "fanins",
            [](const Ntk& ntk, const Node& n)
            {
                check_node(ntk, n);
                std::vector<Signal> fanins;
                fanins.reserve(ntk.fanin_size(n));
                ntk.foreach_fanin(n, [&fanins](const auto& f) { fanins.push_back(f); });
                return fanins;
            },
            nb::arg("n"), R"pb(Returns fanin signals of node ``n``.)pb")
        .def(
            "fanin_size",
            [](const Ntk& ntk, const Node& n)
            {
                check_node(ntk, n);
                return ntk.fanin_size(n);
            },
            nb::arg("n"), R"pb(Returns the number of fanins of node ``n``.)pb")
        .def(
            "fanout_size",
            [](const Ntk& ntk, const Node& n)
            {
                check_node(ntk, n);
                return ntk.fanout_size(n);
            },
            nb::arg("n"), R"pb(Returns the number of fanouts of node ``n``.)pb")
        .def(
            "is_constant",
            [](const Ntk& ntk, const Node& n)
            {
                check_node(ntk, n);
                return ntk.is_constant(n);
            },
            nb::arg("n"), R"pb(Returns whether ``n`` is a constant node.)pb")
        .def(
            "is_pi",
            [](const Ntk& ntk, const Node& n)
            {
                check_node(ntk, n);
                return ntk.is_pi(n);
            },
            nb::arg("n"), R"pb(Returns whether ``n`` is a primary input.)pb")
        .def("has_and", checked(&Ntk::has_and), nb::arg("a"), nb::arg("b"),
             R"pb(Returns whether an AND with fanins ``a`` and ``b`` already exists.)pb")
        .def(
            "is_and",
            [](const Ntk& ntk, const Node& n)
            {
                check_node(ntk, n);
                return ntk.is_and(n);
            },
            nb::arg("n"), R"pb(Returns whether ``n`` is an AND node.)pb")
        .def(
            "is_or",
            [](const Ntk& ntk, const Node& n)
            {
                check_node(ntk, n);
                return ntk.is_or(n);
            },
            nb::arg("n"), R"pb(Returns whether ``n`` is an OR node.)pb")
        .def(
            "is_xor",
            [](const Ntk& ntk, const Node& n)
            {
                check_node(ntk, n);
                return ntk.is_xor(n);
            },
            nb::arg("n"), R"pb(Returns whether ``n`` is an XOR node.)pb")
        .def(
            "is_maj",
            [](const Ntk& ntk, const Node& n)
            {
                check_node(ntk, n);
                return ntk.is_maj(n);
            },
            nb::arg("n"), R"pb(Returns whether ``n`` is a majority node.)pb")
        .def(
            "is_ite",
            [](const Ntk& ntk, const Node& n)
            {
                check_node(ntk, n);
                return ntk.is_ite(n);
            },
            nb::arg("n"), R"pb(Returns whether ``n`` is an if-then-else node.)pb")
        .def(
            "is_xor3",
            [](const Ntk& ntk, const Node& n)
            {
                check_node(ntk, n);
                return ntk.is_xor3(n);
            },
            nb::arg("n"), R"pb(Returns whether ``n`` is a 3-input XOR node.)pb")
        .def(
            "is_nary_and",
            [](const Ntk& ntk, const Node& n)
            {
                check_node(ntk, n);
                return ntk.is_nary_and(n);
            },
            nb::arg("n"), R"pb(Returns whether ``n`` is an n-ary AND node.)pb")
        .def(
            "is_nary_or",
            [](const Ntk& ntk, const Node& n)
            {
                check_node(ntk, n);
                return ntk.is_nary_or(n);
            },
            nb::arg("n"), R"pb(Returns whether ``n`` is an n-ary OR node.)pb")
        .def(
            "to_edge_list", [](const Ntk& ntk, const int64_t regular_weight = 0, const int64_t inverted_weight = 1)
            { return aigverse::to_edge_list(ntk, regular_weight, inverted_weight); }, nb::arg("regular_weight") = 0,
            nb::arg("inverted_weight") = 1,
            R"pb(Converts the network to an edge list.

Emits one edge per structural fanin connection, plus one edge per primary output pointing to a synthetic
target index beyond the last node. Useful for feeding the network's structure into graph algorithms, GNN
frameworks, or other tooling that consumes edge-list-style graphs.

Args:
    regular_weight: Weight assigned to non-inverted edges.
    inverted_weight: Weight assigned to inverted edges.

Returns:
    The corresponding edge-list representation.)pb",
            nb::rv_policy::move)
        .def(
            "to_index_list",
            [](const Ntk& ntk)
            {
                aigverse::aig_index_list il{};
                mockturtle::encode(il, ntk);
                return il;
            },
            R"pb(Converts the network to an index-list encoding.

Index lists number the inputs first and the gates after them without gaps, so
indices can differ from the node indices of the network.

Returns:
    The corresponding index-list representation.)pb",
            nb::rv_policy::move)
        .def(
            "to_graph_tensors",
            [](const Ntk& ntk, const aigverse::node_tensor_encoding node_encoding,
               const aigverse::edge_tensor_encoding edge_encoding, const bool levels, const bool fanouts,
               const bool node_tts)
            {
                return aigverse::detail::to_graph_tensors(ntk, node_encoding, edge_encoding, levels, fanouts, node_tts);
            },
            nb::arg("node_encoding") = aigverse::node_tensor_encoding::INTEGER,
            nb::arg("edge_encoding") = aigverse::edge_tensor_encoding::BINARY, nb::kw_only(), nb::arg("levels") = true,
            nb::arg("fanouts") = false, nb::arg("node_tts") = false,
            R"pb(Exports graph tensors for machine-learning workflows.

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
)pb")
        .def("__len__", &Ntk::size, R"pb(Returns the number of nodes.)pb")
        .def(
            "__repr__",
            [network_name](const Ntk& ntk)
            {
                return fmt::format("{}(pis={}, pos={}, gates={}, size={})", network_name, ntk.num_pis(), ntk.num_pos(),
                                   ntk.num_gates(), ntk.size());
            },
            R"pb(Returns a developer-friendly string representation.)pb")
        .def(
            "__iter__", [](const Ntk& ntk) { return make_node_iterator(ntk); },
            R"pb(Returns an iterator over all nodes.)pb", nb::sig("def __iter__(self) -> Iterator[int]"))
        .def(
            "__contains__", [](const Ntk& ntk, const nb::object& value) { return contains_node(ntk, value); },
            nb::arg("value"), R"pb(Returns whether a node index is contained in the network.)pb")
        .def(
            "__bool__", [](const Ntk& ntk) { return ntk.size() > 1; },
            R"pb(Returns ``True`` for non-trivial networks.)pb")
        .def(
            "__copy__", [](const Ntk& ntk) { return ntk.clone(); }, R"pb(Returns a shallow structural copy.)pb")
        .def(
            "__deepcopy__", [](const Ntk& ntk, const nb::dict&) { return ntk.clone(); }, nb::arg("memo"),
            R"pb(Returns a deep structural copy.)pb")
        .def(
            "__setstate__",
            [](Ntk& ntk, const nb::object& state)
            {
                if (!nb::isinstance<nb::tuple>(state))
                {
                    throw nb::value_error("Invalid state: expected a tuple of size 1 containing an index list");
                }

                const auto tuple_state = nb::cast<nb::tuple>(state);

                if (tuple_state.size() != 1)
                {
                    throw nb::value_error("Invalid state: expected a tuple of size 1 containing an index list");
                }

                try
                {
                    const aigverse::aig_index_list il{nb::cast<std::vector<uint32_t>>(*tuple_state.begin())};

                    Ntk restored{};
                    mockturtle::decode(restored, il);

                    // ntk is uninitialized memory provided by nanobind; must construct in-place
                    construct_at(&ntk, std::move(restored));
                }
                catch (const nb::cast_error& e)
                {
                    const auto message = fmt::format("Invalid state: expected an index list. {}", e.what());
                    throw nb::value_error(message.c_str());
                }
                catch (const std::exception& e)
                {
                    const auto message = fmt::format("Failed to restore network state: {}", e.what());
                    throw nb::value_error(message.c_str());
                }
            },
            nb::arg("state"),
            R"pb(Restores a network from a pickled state tuple.

Args:
    state: Tuple containing one index-list payload.

Raises:
    ValueError: If the state shape or payload is invalid.)pb")
        .def(
            "__getstate__",
            [](const Ntk& ntk)
            {
                aigverse::aig_index_list il{};
                mockturtle::encode(il, ntk);
                return nb::make_tuple(nb::cast(il.raw()));
            },
            R"pb(Returns pickle state as an index-list tuple.

Preserves only combinational structure and does not capture augmented view metadata.)pb");

    using NamedNtk = mockturtle::names_view<Ntk>;
    nb::class_<NamedNtk, Ntk>(m, fmt::format("Named{}", network_name).c_str(),
                              R"pb(Extends a network with input/output and node names.)pb")
        .def(nb::init<>(), R"pb(Creates an empty named view.)pb")
        .def(nb::init<const NamedNtk&>(), nb::arg("ntk"),
             R"pb(Copies names while sharing network storage. Use clone() for independence.)pb")
        .def(nb::init<const Ntk&>(), nb::arg("ntk"), R"pb(Creates a named view over an existing network.)pb")
        .def("clone", &clone_view<Ntk, NamedNtk>, R"pb(Creates an independent copy.)pb")
        .def("__copy__", &clone_view<Ntk, NamedNtk>, R"pb(Returns an independent copy.)pb")
        .def(
            "__deepcopy__", [](const NamedNtk& ntk, const nb::dict&) { return clone_view<Ntk>(ntk); }, nb::arg("memo"),
            R"pb(Returns an independent copy.)pb")
        .def("create_pi", &NamedNtk::create_pi, nb::arg("name") = "",
             R"pb(Creates a primary input with an optional name.)pb")
        .def("create_po", checked(&NamedNtk::create_po), nb::arg("f"), nb::arg("name") = "",
             R"pb(Creates a primary output with an optional name.)pb")
        .def("set_network_name", &NamedNtk::set_network_name, nb::arg("name"), R"pb(Sets the network name.)pb")
        .def("get_network_name", &NamedNtk::get_network_name, R"pb(Returns the network name.)pb")
        .def("has_name", &NamedNtk::has_name, nb::arg("s"), R"pb(Returns whether signal ``s`` has a name.)pb")
        .def("set_name", &NamedNtk::set_name, nb::arg("s"), nb::arg("name"), R"pb(Assigns a name to signal ``s``.)pb")
        .def("get_name", &NamedNtk::get_name, nb::arg("s"), R"pb(Returns the name of signal ``s``.)pb")
        .def("has_output_name", &NamedNtk::has_output_name, nb::arg("index"),
             R"pb(Returns whether output ``index`` has a name.)pb")
        .def("set_output_name", &NamedNtk::set_output_name, nb::arg("index"), nb::arg("name"),
             R"pb(Sets the name of output ``index``.)pb")
        .def("get_output_name", &NamedNtk::get_output_name, nb::arg("index"),
             R"pb(Returns the name of output ``index``.)pb")
        .def(
            "__repr__",
            [network_name](const NamedNtk& ntk)
            {
                return fmt::format("Named{}(name={}, pis={}, pos={}, gates={})", network_name, ntk.get_network_name(),
                                   ntk.num_pis(), ntk.num_pos(), ntk.num_gates());
            },
            R"pb(Returns a developer-friendly string representation.)pb");

    using DepthNtk = mockturtle::depth_view<Ntk>;
    nb::class_<DepthNtk, Ntk>(m, fmt::format("Depth{}", network_name).c_str(),
                              R"pb(Extends a network with depth information.)pb")
        .def(nb::init<>(), R"pb(Creates an empty depth view.)pb")
        // The native constructors keep node maps that point at ``ntk``.
        .def(
            "__init__",
            [](DepthNtk* self, const DepthNtk& ntk)
            {
                new (self) DepthNtk(static_cast<const Ntk&>(ntk));
                copy_gate_levels(ntk, *self);
            },
            nb::arg("ntk"), nb::keep_alive<1, 2>(),
            R"pb(Creates a depth view sharing the storage and copying the levels of another. Use clone() for independence.)pb")
        .def(nb::init<const Ntk&>(), nb::arg("ntk"), nb::keep_alive<1, 2>(),
             R"pb(Creates a depth view sharing the network's storage. Use clone() for independence.)pb")
        .def("clone", &clone_view<Ntk, DepthNtk>, R"pb(Creates an independent copy.)pb")
        .def("__copy__", &clone_view<Ntk, DepthNtk>, R"pb(Returns an independent copy.)pb")
        .def(
            "__deepcopy__", [](const DepthNtk& ntk, const nb::dict&) { return clone_view<Ntk>(ntk); }, nb::arg("memo"),
            R"pb(Returns an independent copy.)pb")
        .def_prop_ro("num_levels", &DepthNtk::depth, R"pb(Current network depth in levels.)pb")
        .def(
            "level",
            [](const DepthNtk& ntk, const Node& n)
            {
                check_node(ntk, n);
                return ntk.level(n);
            },
            nb::arg("n"), R"pb(Returns the level of node ``n``.)pb")
        .def(
            "is_on_critical_path",
            [](const DepthNtk& ntk, const Node& n)
            {
                check_node(ntk, n);
                return ntk.is_on_critical_path(n);
            },
            nb::arg("n"), R"pb(Returns whether node ``n`` is on at least one critical path.)pb")
        .def("update_levels", &DepthNtk::update_levels, R"pb(Recomputes level information.)pb")
        .def("create_po", checked(&DepthNtk::create_po), nb::arg("f"),
             R"pb(Creates an output and updates depth information.)pb")
        .def(
            "__repr__",
            [network_name](const DepthNtk& ntk)
            {
                return fmt::format("Depth{}(pis={}, pos={}, gates={}, depth={})", network_name, ntk.num_pis(),
                                   ntk.num_pos(), ntk.num_gates(), ntk.depth());
            },
            R"pb(Returns a developer-friendly string representation.)pb");

    using FanoutNtk = mockturtle::fanout_view<Ntk>;
    nb::class_<FanoutNtk, Ntk>(m, fmt::format("Fanout{}", network_name).c_str(),
                               R"pb(Extends a network with fanout information.)pb")
        .def(nb::init<>(), R"pb(Creates an empty fanout view.)pb")
        // The native constructor keeps node maps that point at ``ntk``.
        .def(nb::init<const Ntk&>(), nb::arg("ntk"), nb::keep_alive<1, 2>(),
             R"pb(Creates a fanout view sharing the network's storage. Use clone() for independence.)pb")
        .def("clone", &clone_view<Ntk, FanoutNtk>, R"pb(Creates an independent copy.)pb")
        .def("__copy__", &clone_view<Ntk, FanoutNtk>, R"pb(Returns an independent copy.)pb")
        .def(
            "__deepcopy__", [](const FanoutNtk& ntk, const nb::dict&) { return clone_view<Ntk>(ntk); }, nb::arg("memo"),
            R"pb(Returns an independent copy.)pb")
        .def(
            "fanouts",
            [](const FanoutNtk& ntk, const Node& n)
            {
                check_node(ntk, n);
                std::vector<Node> fanouts;
                fanouts.reserve(ntk.fanout_size(n));
                ntk.foreach_fanout(n, [&fanouts](const auto& f) { fanouts.push_back(f); });
                return fanouts;
            },
            nb::arg("n"), R"pb(Returns fanout nodes of node ``n``.)pb");

    using NtkCut = mockturtle::cut_view<Ntk>;

    const auto clear_visited = [](const Ntk& ntk)
    { ntk.foreach_node([&ntk](const auto& n) { ntk.set_visited(n, 0); }); };

    nb::class_<NtkCut>(m, fmt::format("{}Cut", network_name).c_str(),
                       R"pb(Implements an isolated view on a single cut in a network.

This view creates a network from a single cut with a single output `root`
and a set of `leaves`. This is a standalone structural descriptor; it does
not inherit from the network type and only exposes read-only inspection
methods.

Note:
    This view clears all nodes' visited flags before construction to ensure
    the cut is constructed correctly. The view guarantees that all nodes in
    the view will have a 0 visited flag after construction.)pb")
        .def(
            "__init__",
            [clear_visited](NtkCut* self, const Ntk& ntk, const std::vector<Node>& leaves, const Signal& root)
            {
                clear_visited(ntk);
                new (self) NtkCut(ntk, leaves, root);
            },
            nb::arg("ntk"), nb::arg("leaves"), nb::arg("root"),
            R"pb(Creates a cut view from a network, leaf nodes, and root signal.

Args:
    ntk: The base network.
    leaves: Vector of leaf nodes (boundary of the cut).
    root: The root signal (output) of the cut.)pb")
        .def(
            "__init__",
            [clear_visited](NtkCut* self, const Ntk& ntk, const std::vector<Signal>& leaves, const Signal& root)
            {
                clear_visited(ntk);
                new (self) NtkCut(ntk, leaves, root);
            },
            nb::arg("ntk"), nb::arg("leaves"), nb::arg("root"),
            R"pb(Creates a cut view from a network, leaf signals, and root signal.

Args:
    ntk: The base network.
    leaves: Vector of leaf signals (boundary of the cut).
    root: The root signal (output) of the cut.)pb")
        .def(
            "clone", [](const NtkCut& ntk) { return NtkCut{ntk}; }, R"pb(Creates a structural copy of the cut view.)pb")
        .def(
            "__copy__", [](const NtkCut& ntk) { return NtkCut{ntk}; }, R"pb(Returns a shallow copy of the cut view.)pb")
        .def(
            "__deepcopy__", [](const NtkCut& ntk, const nb::dict&) { return NtkCut{ntk}; }, nb::arg("memo"),
            R"pb(Returns a deep copy of the cut view.)pb")
        .def(
            "nodes", [](const NtkCut& ntk) { return collect_nodes(ntk); },
            R"pb(Returns a list of all nodes in the cut view.)pb")
        .def(
            "gates",
            [](const NtkCut& ntk)
            {
                std::vector<Node> gates{};
                gates.reserve(static_cast<std::size_t>(ntk.num_gates()));
                ntk.foreach_gate([&gates](const auto& g) { gates.push_back(g); });
                return gates;
            },
            R"pb(Returns a list of all gate nodes in the cut view.)pb")
        .def(
            "pis",
            [](const NtkCut& ntk)
            {
                std::vector<Node> pis{};
                pis.reserve(static_cast<std::size_t>(ntk.num_pis()));
                ntk.foreach_pi([&pis](const auto& pi) { pis.push_back(pi); });
                return pis;
            },
            R"pb(Returns a list of all primary input (leaf) nodes in the cut view.)pb")
        .def(
            "pos",
            [](const NtkCut& ntk)
            {
                std::vector<Signal> pos{};
                pos.reserve(static_cast<std::size_t>(ntk.num_pos()));
                ntk.foreach_po([&pos](const auto& po) { pos.push_back(po); });
                return pos;
            },
            R"pb(Returns a list containing the root signal of the cut view.)pb")
        .def(
            "is_pi", [](const NtkCut& ntk, const Node& n) { return ntk.is_pi(n); }, nb::arg("n"),
            R"pb(Returns whether ``n`` is a primary input (leaf) in the cut view.)pb")
        .def_prop_ro(
            "size", [](const NtkCut& ntk) { return ntk.size(); }, R"pb(Number of nodes in the cut view.)pb")
        .def_prop_ro(
            "num_pis", [](const NtkCut& ntk) { return ntk.num_pis(); },
            R"pb(Number of primary inputs (leaves) in the cut view.)pb")
        .def_prop_ro(
            "num_pos", [](const NtkCut& ntk) { return ntk.num_pos(); },
            R"pb(Number of primary outputs (always 1 for cut view).)pb")
        .def_prop_ro(
            "num_gates", [](const NtkCut& ntk) { return ntk.num_gates(); },
            R"pb(Number of logic gates in the cut view.)pb")
        .def(
            "node_to_index", [](const NtkCut& ntk, const Node& n) { return ntk.node_to_index(n); }, nb::arg("n"),
            R"pb(Returns the integer index of a node.)pb")
        .def(
            "index_to_node", [](const NtkCut& ntk, const uint32_t index) { return ntk.index_to_node(index); },
            nb::arg("index"), R"pb(Returns the node for an index.)pb")
        .def(
            "to_index_list",
            [](const NtkCut& ntk)
            {
                aigverse::aig_index_list il{};
                mockturtle::encode(il, ntk);
                return il;
            },
            R"pb(Converts the cut view to an index-list encoding.

Only the cut's restricted node set is encoded. The resulting index list
can be decoded into a standalone Aig via ``AigIndexList.to_aig()``.

Returns:
    The corresponding index-list representation.

Raises:
    ValueError: If the leaves do not cover all paths from the inputs to the root.)pb",
            nb::rv_policy::move)
        .def(
            "__repr__",
            [network_name](const NtkCut& ntk)
            {
                return fmt::format("{}Cut(leaves={}, gates={}, size={})", network_name, ntk.num_pis(), ntk.num_gates(),
                                   ntk.size());
            },
            R"pb(Returns a developer-friendly string representation.)pb");

    using Register = mockturtle::register_t;  // NOLINT(readability-identifier-naming)
    nb::class_<Register>(m, fmt::format("{}Register", network_name).c_str(),
                         R"pb(Represents metadata for one sequential register.)pb")
        .def(nb::init<>(), R"pb(Creates a default register descriptor.)pb")
        .def(nb::init<const Register&>(), nb::arg("register"), R"pb(Copies a register descriptor.)pb")
        .def_rw("control", &Register::control, R"pb(Optional control signal.)pb")
        .def_rw("init", &Register::init, R"pb(Initial value of the register.)pb")
        .def_rw("type", &Register::type, R"pb(Register type/category.)pb");

    using SequentialNtk = mockturtle::sequential<Ntk>;
    // num_registers() asserts that ROs and RIs are paired, which does not hold while registers are built.
    const auto num_ros = [](const SequentialNtk& ntk) { return ntk.num_cis() - ntk.num_pis(); };
    const auto num_ris = [](const SequentialNtk& ntk) { return ntk.num_cos() - ntk.num_pos(); };
    nb::class_<SequentialNtk, Ntk>(m, fmt::format("Sequential{}", network_name).c_str(),
                                   R"pb(Represents a sequential network with register interfaces.)pb")
        .def(nb::init<>(), R"pb(Creates an empty sequential network.)pb")
        .def("clone", &clone_view<Ntk, SequentialNtk>, R"pb(Creates an independent copy.)pb")
        .def("__copy__", &clone_view<Ntk, SequentialNtk>, R"pb(Returns an independent copy.)pb")
        .def(
            "__deepcopy__", [](const SequentialNtk& ntk, const nb::dict&) { return clone_view<Ntk>(ntk); },
            nb::arg("memo"), R"pb(Returns an independent copy.)pb")
        .def("create_pi", &SequentialNtk::create_pi, R"pb(Creates a primary input.)pb")
        .def("create_po", checked(&SequentialNtk::create_po), nb::arg("f"), R"pb(Creates a primary output.)pb")
        .def("create_ro", &SequentialNtk::create_ro, R"pb(Creates a register output node.)pb")
        .def("create_ri", checked(&SequentialNtk::create_ri), nb::arg("f"), R"pb(Creates a register input signal.)pb")
        .def_prop_ro("is_combinational", &SequentialNtk::is_combinational,
                     R"pb(Whether the network is combinational.)pb")
        .def(
            "is_ci",
            [](const SequentialNtk& ntk, const Node& n)
            {
                check_node(ntk, n);
                return ntk.is_ci(n);
            },
            nb::arg("n"), R"pb(Returns whether ``n`` is a combinational input.)pb")
        .def(
            "is_pi",
            [](const SequentialNtk& ntk, const Node& n)
            {
                check_node(ntk, n);
                return ntk.is_pi(n);
            },
            nb::arg("n"), R"pb(Returns whether ``n`` is a primary input.)pb")
        .def(
            "is_ro",
            [](const SequentialNtk& ntk, const Node& n)
            {
                check_node(ntk, n);
                return ntk.is_ro(n);
            },
            nb::arg("n"), R"pb(Returns whether ``n`` is a register output.)pb")
        .def_prop_ro("num_pis", &SequentialNtk::num_pis, R"pb(Number of primary inputs.)pb")
        .def_prop_ro("num_pos", &SequentialNtk::num_pos, R"pb(Number of primary outputs.)pb")
        .def_prop_ro("num_cis", &SequentialNtk::num_cis, R"pb(Number of combinational inputs.)pb")
        .def_prop_ro("num_cos", &SequentialNtk::num_cos, R"pb(Number of combinational outputs.)pb")
        .def_prop_ro("num_registers", &SequentialNtk::num_registers, R"pb(Number of registers.)pb")
        .def("pi_at", checked_at(&SequentialNtk::pi_at, &SequentialNtk::num_pis), nb::arg("index"),
             R"pb(Returns primary input at ``index``.)pb")
        .def("po_at", checked_at(&SequentialNtk::po_at, &SequentialNtk::num_pos), nb::arg("index"),
             R"pb(Returns primary output at ``index``.)pb")
        .def("ci_at", checked_at(&SequentialNtk::ci_at, &SequentialNtk::num_cis), nb::arg("index"),
             R"pb(Returns combinational input at ``index``.)pb")
        .def("co_at", checked_at(&SequentialNtk::co_at, &SequentialNtk::num_cos), nb::arg("index"),
             R"pb(Returns combinational output at ``index``.)pb")
        .def("ro_at", checked_at(&SequentialNtk::ro_at, num_ros), nb::arg("index"),
             R"pb(Returns register output at ``index``.)pb")
        .def("ri_at", checked_at(&SequentialNtk::ri_at, num_ris), nb::arg("index"),
             R"pb(Returns register input at ``index``.)pb")
        .def("set_register", checked_at(&SequentialNtk::set_register, num_ros), nb::arg("index"), nb::arg("reg"),
             R"pb(Sets metadata for register ``index``.)pb")
        .def("register_at", checked_at(&SequentialNtk::register_at, num_ros), nb::arg("index"),
             R"pb(Returns metadata for register ``index``.)pb")
        .def(
            "pi_index",
            [](const SequentialNtk& ntk, const Node& n)
            {
                check_node(ntk, n);
                return ntk.pi_index(n);
            },
            nb::arg("n"), R"pb(Returns PI index of node ``n``.)pb")
        .def(
            "ci_index",
            [](const SequentialNtk& ntk, const Node& n)
            {
                check_node(ntk, n);
                return ntk.ci_index(n);
            },
            nb::arg("n"), R"pb(Returns CI index of node ``n``.)pb")
        .def("co_index", &SequentialNtk::co_index, nb::arg("s"), R"pb(Returns CO index of signal ``s``.)pb")
        .def(
            "ro_index",
            [](const SequentialNtk& ntk, const Node& n)
            {
                check_node(ntk, n);
                return ntk.ro_index(n);
            },
            nb::arg("n"), R"pb(Returns RO index of node ``n``.)pb")
        .def("ri_index", &SequentialNtk::ri_index, nb::arg("s"), R"pb(Returns RI index of signal ``s``.)pb")
        .def("ro_to_ri", &SequentialNtk::ro_to_ri, nb::arg("s"), R"pb(Maps a register output signal to its input.)pb")
        .def("ri_to_ro", &SequentialNtk::ri_to_ro, nb::arg("s"), R"pb(Maps a register input signal to its output.)pb")
        .def(
            "to_index_list",
            [network_name](const SequentialNtk&) -> aigverse::aig_index_list
            {
                const auto message = fmt::format("Sequential{} does not support to_index_list() because AigIndexList "
                                                 "is combinational-only and would drop register state.",
                                                 network_name);
                throw nb::type_error(message.c_str());
            },
            R"pb(Sequential networks cannot be encoded as combinational index lists.)pb",
            nb::sig("def to_index_list(self) -> NoReturn"))
        .def(
            "to_graph_tensors",
            [network_name](const SequentialNtk&, const aigverse::node_tensor_encoding,
                           const aigverse::edge_tensor_encoding, const bool, const bool, const bool) -> nb::dict
            {
                const auto message = fmt::format("Sequential{} does not support to_graph_tensors() because graph "
                                                 "tensor export is combinational-only and would drop register "
                                                 "state.",
                                                 network_name);
                throw nb::type_error(message.c_str());
            },
            nb::arg("node_encoding") = aigverse::node_tensor_encoding::INTEGER,
            nb::arg("edge_encoding") = aigverse::edge_tensor_encoding::BINARY, nb::kw_only(), nb::arg("levels") = true,
            nb::arg("fanouts") = false, nb::arg("node_tts") = false,
            R"pb(Sequential networks cannot be exported as combinational graph tensors.)pb",
            nb::sig("def to_graph_tensors(self, node_encoding: NodeTensorEncoding = ..., edge_encoding: "
                    "EdgeTensorEncoding = ..., *, levels: bool = True, fanouts: bool = False, node_tts: bool = "
                    "False) -> NoReturn"))
        .def(
            "__getstate__",
            [network_name](const SequentialNtk&) -> nb::tuple
            {
                const auto message = fmt::format("Sequential{} does not support pickling via aig_index_list because "
                                                 "it is combinational-only and would drop register/stateful data; "
                                                 "to_index_list() is also disabled for this reason.",
                                                 network_name);
                throw nb::value_error(message.c_str());
            },
            R"pb(Sequential networks are not pickleable via combinational index-list state.)pb",
            nb::sig("def __getstate__(self) -> NoReturn"))
        .def(
            "__setstate__",
            [network_name](SequentialNtk&, const nb::object&) -> void
            {
                const auto message = fmt::format("Sequential{} does not support unpickling via aig_index_list because "
                                                 "it is combinational-only and would drop register/stateful data; "
                                                 "to_index_list() is also disabled for this reason.",
                                                 network_name);
                throw nb::value_error(message.c_str());
            },
            R"pb(Sequential networks cannot be restored from combinational index-list state.)pb", nb::arg("state"),
            nb::sig("def __setstate__(self, state: object) -> NoReturn"))
        .def(
            "to_edge_list",
            [](const SequentialNtk& ntk, const int64_t regular_weight = 0, const int64_t inverted_weight = 1)
            { return aigverse::to_edge_list(ntk, regular_weight, inverted_weight); }, nb::arg("regular_weight") = 0,
            nb::arg("inverted_weight") = 1,
            R"pb(Converts the sequential network to an edge list.

In addition to the fanin and primary-output edges emitted for combinational networks, one feedback edge per
register is added, connecting a register input to its register output.

Args:
    regular_weight: Weight assigned to non-inverted edges.
    inverted_weight: Weight assigned to inverted edges.

Returns:
    The corresponding edge-list representation.

Raises:
    ValueError: If a register input has no register output.)pb",
            nb::rv_policy::move)
        .def(
            "pis",
            [](const SequentialNtk& ntk)
            {
                std::vector<Node> pis;
                pis.reserve(ntk.num_pis());
                ntk.foreach_pi([&pis](const auto& pi) { pis.push_back(pi); });
                return pis;
            },
            R"pb(Returns all primary input nodes.)pb")
        .def(
            "pos",
            [](const SequentialNtk& ntk)
            {
                std::vector<Signal> pos;
                pos.reserve(ntk.num_pos());
                ntk.foreach_po([&pos](const auto& po) { pos.push_back(po); });
                return pos;
            },
            R"pb(Returns all primary output signals.)pb")
        .def(
            "cis",
            [](const SequentialNtk& ntk)
            {
                std::vector<Node> cis;
                cis.reserve(ntk.num_cis());
                ntk.foreach_ci([&cis](const auto& ci) { cis.push_back(ci); });
                return cis;
            },
            R"pb(Returns all combinational input nodes.)pb")
        .def(
            "cos",
            [](const SequentialNtk& ntk)
            {
                std::vector<Signal> cos;
                cos.reserve(ntk.num_cos());
                ntk.foreach_co([&cos](const auto& co) { cos.push_back(co); });
                return cos;
            },
            R"pb(Returns all combinational output signals.)pb")
        .def(
            "ros",
            [](const SequentialNtk& ntk)
            {
                std::vector<Node> ros;
                ros.reserve(ntk.num_registers());
                ntk.foreach_ro([&ros](const auto& ro) { ros.push_back(ro); });
                return ros;
            },
            R"pb(Returns all register output nodes.)pb")
        .def(
            "ris",
            [](const SequentialNtk& ntk)
            {
                std::vector<Signal> ris;
                ris.reserve(ntk.num_registers());
                ntk.foreach_ri([&ris](const auto& ri) { ris.push_back(ri); });
                return ris;
            },
            R"pb(Returns all register input signals.)pb")
        .def(
            "registers",
            [](const SequentialNtk& ntk)
            {
                std::vector<std::pair<Signal, Node>> regs;
                regs.reserve(ntk.num_registers());
                ntk.foreach_register([&regs](const auto& reg) { regs.push_back(reg); });
                return regs;
            },
            R"pb(Returns all register pairs as ``(ri_signal, ro_node)`` tuples.)pb")
        .def(
            "__repr__",
            [network_name](const SequentialNtk& ntk)
            {
                return fmt::format("Sequential{}(pis={}, pos={}, gates={}, registers={})", network_name, ntk.num_pis(),
                                   ntk.num_pos(), ntk.num_gates(), ntk.num_registers());
            },
            R"pb(Returns a developer-friendly string representation.)pb");
}

// Explicit instantiation for AIG
template void bind_network<aigverse::aig>(nanobind::module_&, const std::string&);

}  // namespace detail

void bind_logic_networks(nanobind::module_& m)  // NOLINT(misc-use-internal-linkage)
{
    detail::bind_tensor_encodings(m);
    detail::bind_network<aigverse::aig>(m, "Aig");
}

}  // namespace aigverse
