#pragma once

#include "aigverse/clone.hpp"

#include <fmt/format.h>
#include <mockturtle/traits.hpp>
#include <mockturtle/views/depth_view.hpp>
#include <mockturtle/views/fanout_view.hpp>
#include <mockturtle/views/names_view.hpp>
#include <nanobind/nanobind.h>
#include <nanobind/stl/string.h>      // NOLINT(misc-include-cleaner)
#include <nanobind/stl/unique_ptr.h>  // NOLINT(misc-include-cleaner)
#include <nanobind/stl/vector.h>      // NOLINT(misc-include-cleaner)

#include <cstdint>
#include <functional>
#include <memory>
#include <string>
#include <type_traits>
#include <vector>

namespace aigverse::detail
{

/**
 * @brief Validates that a node id refers to an existing node in the network.
 *
 * Native methods index per-node storage without bounds checks. This compares the full handle because `node_to_index()`
 * narrows it to `uint32_t`.
 */
template <typename Ntk>
void check_node(const Ntk& ntk, const uint64_t n)
{
    if (n >= ntk.size())
    {
        throw nanobind::index_error("node index out of range");
    }
}

/**
 * @brief Validates an argument that is a node, a signal, or a vector of either; accepts any other argument.
 */
template <typename Ntk, typename Arg>
void check_arg(const Ntk& ntk, const Arg& arg)
{
    if constexpr (std::is_same_v<Arg, mockturtle::node<Ntk>>)
    {
        check_node(ntk, arg);
    }
    else if constexpr (std::is_same_v<Arg, mockturtle::signal<Ntk>>)
    {
        check_node(ntk, ntk.get_node(arg));
    }
    else if constexpr (std::is_same_v<Arg, std::vector<mockturtle::signal<Ntk>>> ||
                       std::is_same_v<Arg, std::vector<mockturtle::node<Ntk>>>)
    {
        for (const auto& element : arg)
        {
            check_arg(ntk, element);
        }
    }
}

/**
 * @brief Wraps a member function so that its node and signal arguments are validated before the call.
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

template <typename Ntk, typename Result, typename... Args>
auto checked(Result (Ntk::*fn)(Args...) const)
{
    return [fn](const Ntk& ntk, Args... args)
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
    return [at, count](const Ntk& ntk, const uint64_t index, Rest... rest)
    {
        if (index >= std::invoke(count, ntk))
        {
            throw nanobind::index_error("index out of range");
        }
        return (ntk.*at)(static_cast<uint32_t>(index), rest...);
    };
}

template <typename Ntk, typename Result, typename Count, typename... Rest>
auto checked_at(Result (Ntk::*at)(uint32_t, Rest...), Count count)
{
    return [at, count](Ntk& ntk, const uint64_t index, const Rest&... rest)
    {
        if (index >= std::invoke(count, ntk))
        {
            throw nanobind::index_error("index out of range");
        }
        return (ntk.*at)(static_cast<uint32_t>(index), rest...);
    };
}

/**
 * @brief Wraps a signal lookup so that it raises `message` for a signal at none of the `count(ntk)` positions.
 */
template <typename Ntk, typename Count>
auto checked_index(uint32_t (Ntk::*index_of)(const mockturtle::signal<Ntk>&) const, Count count, const char* message)
{
    return [index_of, count, message](const Ntk& ntk, const mockturtle::signal<Ntk>& s)
    {
        check_arg(ntk, s);
        const auto index = (ntk.*index_of)(s);
        if (index >= std::invoke(count, ntk))
        {
            throw nanobind::value_error(message);
        }
        return index;
    };
}

/**
 * @brief Wraps an input-node lookup so that it raises `message` for a node that does not satisfy `is_input`.
 *
 * The predicate runs first because native lookups return unrelated data for other nodes, or assert in debug builds.
 */
template <typename Ntk>
auto checked_input_index(uint32_t (Ntk::*index_of)(const mockturtle::node<Ntk>&) const,
                         bool (Ntk::*is_input)(const mockturtle::node<Ntk>&) const, const char* message)
{
    return [index_of, is_input, message](const Ntk& ntk, const mockturtle::node<Ntk>& n)
    {
        if (!checked(is_input)(ntk, n))
        {
            throw nanobind::value_error(message);
        }
        return (ntk.*index_of)(n);
    };
}

/**
 * @brief Collects the elements visited by a `foreach_*` member into a vector.
 */
template <typename T, typename Foreach>
std::vector<T> collect(const Foreach& foreach)
{
    std::vector<T> result;
    foreach ([&result](const auto& element) { result.push_back(element); });
    return result;
}

/**
 * @brief Depth view whose levels also cover nodes the native view leaves out.
 *
 * Native levels are computed only in the fanin cones of the outputs, and the native node maps do not grow with inputs,
 * nor the critical-path map with gates.
 */
template <typename Ntk>
class depth_network final : public mockturtle::depth_view<Ntk>
{
    using base = mockturtle::depth_view<Ntk>;

  public:
    depth_network() = default;

    explicit depth_network(const Ntk& ntk) : base(ntk)
    {
        level_dangling_nodes();
    }

    [[nodiscard]] uint32_t level(const typename base::node& n) const
    {
        return this->fanin_size(n) == 0 ? 0 : base::level(n);
    }

    [[nodiscard]] bool is_on_critical_path(const typename base::node& n) const
    {
        return n < num_updated && base::is_on_critical_path(n);
    }

    void update_levels()
    {
        base::update_levels();
        level_dangling_nodes();
    }

    uint32_t create_po(const mockturtle::signal<Ntk>& f)
    {
        this->resize_levels();
        return base::create_po(f);
    }

  private:
    void level_dangling_nodes()
    {
        this->foreach_node([this](const auto& n) { level_cone(n); });
        num_updated = this->size();
    }

    void level_cone(const typename base::node& n)
    {
        if (this->fanin_size(n) == 0 || base::level(n) != 0)
        {
            return;
        }
        this->foreach_fanin(n, [this](const auto& f) { level_cone(this->get_node(f)); });
        this->set_level(n, this->compute_level(n));
    }

    uint64_t num_updated{};
};

/**
 * @brief Copies a depth or fanout view onto an independent clone of its network.
 *
 * Native copies share their node maps, which point back at the source view.
 *
 * @return Heap-allocated copy, so that registered events and node maps refer to its final address.
 */
template <typename View>
std::unique_ptr<View> clone_view(const View& view)
{
    auto result      = std::make_unique<View>();
    result->_storage = view.clone()._storage;
    if constexpr (mockturtle::has_update_levels_v<View>)
    {
        result->update_levels();
    }
    else
    {
        result->update_fanout();
    }
    return result;
}

/**
 * @brief Binds `clone()`, `__copy__()`, and `__deepcopy__()` to one function returning an independent copy.
 */
template <typename Class, typename Result, typename Ntk>
void bind_copies(Class& cls, Result (*clone)(const Ntk&))
{
    namespace nb = nanobind;

    cls.def("clone", clone, R"pb(Creates an independent copy.)pb")
        .def("__copy__", clone, R"pb(Returns an independent copy.)pb")
        .def(
            "__deepcopy__", [clone](const Ntk& ntk, const nb::dict&) { return clone(ntk); }, nb::arg("memo"),
            R"pb(Returns an independent copy.)pb");
}

/**
 * @brief Overrides any inherited pickle support, which would restore a view without constructing its own members.
 */
template <typename View, typename Base>
void refuse_pickling(nanobind::class_<View, Base>& cls)
{
    namespace nb = nanobind;

    // Python itself refuses to pickle a type without pickle support.
    if (!nb::hasattr(cls, "__setstate__"))
    {
        return;
    }

    static constexpr const char* message =
        "network views cannot be pickled; pickle a copy in the base network type instead";
    cls.def(
           "__getstate__", [](const View&) -> nb::tuple { throw nb::value_error(message); },
           R"pb(Network views cannot be pickled.)pb", nb::sig("def __getstate__(self) -> NoReturn"))
        .def(
            "__setstate__", [](View&, const nb::object&) -> void { throw nb::value_error(message); }, nb::arg("state"),
            R"pb(Network views cannot be restored from pickle state.)pb",
            nb::sig("def __setstate__(self, state: object) -> NoReturn"));
}

/**
 * @brief Binds the structural interface that all network types share.
 */
template <typename Ntk>
void bind_structure(nanobind::class_<Ntk>& cls, const std::string& network_name)
{
    namespace nb = nanobind;

    using Node   = mockturtle::node<Ntk>;    // NOLINT(readability-identifier-naming)
    using Signal = mockturtle::signal<Ntk>;  // NOLINT(readability-identifier-naming)

    bind_copies(cls, &clone_network<Ntk>);
    cls.def_prop_ro("size", &Ntk::size, R"pb(Number of nodes in the network, including constants.)pb")
        .def_prop_ro("num_gates", &Ntk::num_gates, R"pb(Number of logic gates in the network.)pb")
        .def_prop_ro("num_pis", &Ntk::num_pis, R"pb(Number of primary inputs.)pb")
        .def_prop_ro("num_pos", &Ntk::num_pos, R"pb(Number of primary outputs.)pb")
        .def("get_node", checked(&Ntk::get_node), nb::arg("s"), R"pb(Returns the node referenced by a signal.)pb")
        .def("make_signal", checked(&Ntk::make_signal), nb::arg("n"), R"pb(Creates a signal from a node.)pb")
        .def("is_complemented", checked(&Ntk::is_complemented), nb::arg("s"),
             R"pb(Returns whether a signal is complemented.)pb")
        .def("node_to_index", checked(&Ntk::node_to_index), nb::arg("n"), R"pb(Returns the integer index of a node.)pb")
        .def("index_to_node", checked_at(&Ntk::index_to_node, &Ntk::size), nb::arg("index"),
             R"pb(Returns the node for an index.)pb")
        .def("pi_at", checked_at(&Ntk::pi_at, &Ntk::num_pis), nb::arg("index"),
             R"pb(Returns the primary input node at ``index``.)pb")
        .def("po_index", checked_index(&Ntk::po_index, &Ntk::num_pos, "signal does not drive a primary output"),
             nb::arg("s"), R"pb(Returns the first primary-output position driven by a signal.)pb")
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
        .def("create_xor", checked(&Ntk::create_xor), nb::arg("a"), nb::arg("b"), R"pb(Creates an XOR.)pb")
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
            "nodes", [](const Ntk& ntk) { return collect<Node>([&](auto&& fn) { ntk.foreach_node(fn); }); },
            R"pb(Returns a list of all nodes in order of creation.)pb")
        .def(
            "gates", [](const Ntk& ntk) { return collect<Node>([&](auto&& fn) { ntk.foreach_gate(fn); }); },
            R"pb(Returns a list of all non-constant and non-PI nodes in order of creation.)pb")
        .def(
            "pis", [](const Ntk& ntk) { return collect<Node>([&](auto&& fn) { ntk.foreach_pi(fn); }); },
            R"pb(Returns a list of all primary input nodes in order of creation.)pb")
        .def(
            "pos", [](const Ntk& ntk) { return collect<Signal>([&](auto&& fn) { ntk.foreach_po(fn); }); },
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
        .def("fanin_size", checked(&Ntk::fanin_size), nb::arg("n"),
             R"pb(Returns the number of fanins of node ``n``.)pb")
        .def("fanout_size", checked(&Ntk::fanout_size), nb::arg("n"),
             R"pb(Returns the number of fanouts of node ``n``.)pb")
        .def("is_constant", checked(&Ntk::is_constant), nb::arg("n"),
             R"pb(Returns whether ``n`` is a constant node.)pb")
        .def("is_pi", checked(&Ntk::is_pi), nb::arg("n"), R"pb(Returns whether ``n`` is a primary input.)pb")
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
            "__iter__",
            [](const Ntk& ntk) { return nb::iter(nb::cast(collect<Node>([&](auto&& fn) { ntk.foreach_node(fn); }))); },
            R"pb(Returns an iterator over all nodes.)pb", nb::sig("def __iter__(self) -> Iterator[int]"))
        .def(
            "__contains__",
            [](const Ntk& ntk, const nb::object& value)
            {
                uint64_t n{};
                return nb::isinstance<nb::int_>(value) && nb::try_cast(value, n) && n < ntk.size();
            },
            nb::arg("value"), R"pb(Returns whether a node index is contained in the network.)pb")
        .def(
            // Constants come first: one node for an AIG, two for a k-LUT network.
            "__bool__", [](const Ntk& ntk) { return ntk.size() > ntk.get_node(ntk.get_constant(true)) + 1; },
            R"pb(Returns ``True`` for non-trivial networks.)pb");
}

/**
 * @brief Binds the named, depth, and fanout views of a network type.
 */
template <typename Ntk>
void bind_views(nanobind::module_& m, const std::string& network_name)
{
    namespace nb = nanobind;

    using Node = mockturtle::node<Ntk>;  // NOLINT(readability-identifier-naming)

    using NamedNtk = mockturtle::names_view<Ntk>;
    nb::class_<NamedNtk, Ntk> named(m, fmt::format("Named{}", network_name).c_str(),
                                    R"pb(Extends a network with input/output and node names.)pb");
    named.def(nb::init<>(), R"pb(Creates an empty named view.)pb")
        .def(nb::init<const NamedNtk&>(), nb::arg("ntk"),
             R"pb(Copies names while sharing network storage. Use clone() for independence.)pb")
        .def(nb::init<const Ntk&>(), nb::arg("ntk"),
             R"pb(Creates a named view sharing the network's storage. Use clone() for independence.)pb")
        .def("create_pi", &NamedNtk::create_pi, nb::arg("name") = "",
             R"pb(Creates a primary input with an optional name.)pb")
        .def("create_po", checked(&NamedNtk::create_po), nb::arg("f"), nb::arg("name") = "",
             R"pb(Creates a primary output with an optional name.)pb")
        .def("set_network_name", &NamedNtk::set_network_name, nb::arg("name"), R"pb(Sets the network name.)pb")
        .def("get_network_name", &NamedNtk::get_network_name, R"pb(Returns the network name.)pb")
        .def("has_name", checked(&NamedNtk::has_name), nb::arg("s"), R"pb(Returns whether signal ``s`` has a name.)pb")
        .def("set_name", checked(&NamedNtk::set_name), nb::arg("s"), nb::arg("name"),
             R"pb(Assigns a name to signal ``s``.)pb")
        .def("get_name", checked(&NamedNtk::get_name), nb::arg("s"), R"pb(Returns the name of signal ``s``.)pb")
        .def("has_output_name", checked_at(&NamedNtk::has_output_name, &NamedNtk::num_pos), nb::arg("index"),
             R"pb(Returns whether output ``index`` has a name.)pb")
        .def("set_output_name", checked_at(&NamedNtk::set_output_name, &NamedNtk::num_pos), nb::arg("index"),
             nb::arg("name"), R"pb(Sets the name of output ``index``.)pb")
        .def("get_output_name", checked_at(&NamedNtk::get_output_name, &NamedNtk::num_pos), nb::arg("index"),
             R"pb(Returns the name of output ``index``.)pb")
        .def(
            "__repr__",
            [network_name](const NamedNtk& ntk)
            {
                return fmt::format("Named{}(name={}, pis={}, pos={}, gates={})", network_name, ntk.get_network_name(),
                                   ntk.num_pis(), ntk.num_pos(), ntk.num_gates());
            },
            R"pb(Returns a developer-friendly string representation.)pb");
    bind_copies(named, &clone_network<NamedNtk>);
    refuse_pickling(named);

    using DepthNtk = depth_network<Ntk>;
    nb::class_<DepthNtk, Ntk> depth(m, fmt::format("Depth{}", network_name).c_str(),
                                    R"pb(Extends a network with depth information.)pb");
    depth
        .def(nb::init<>(), R"pb(Creates an empty depth view.)pb")
        // The native constructor keeps node maps that point at ``ntk``.
        .def(nb::init<const Ntk&>(), nb::arg("ntk"), nb::keep_alive<1, 2>(),
             R"pb(Creates a depth view sharing the network's storage. Use clone() for independence.)pb")
        .def_prop_ro("num_levels", &DepthNtk::depth, R"pb(Current network depth in levels.)pb")
        .def("level", checked(&DepthNtk::level), nb::arg("n"), R"pb(Returns the level of node ``n``.)pb")
        .def("is_on_critical_path", checked(&DepthNtk::is_on_critical_path), nb::arg("n"),
             R"pb(Returns whether node ``n`` was on a critical path at the last ``update_levels()``.)pb")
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
    bind_copies(depth, &clone_view<DepthNtk>);
    refuse_pickling(depth);

    using FanoutNtk = mockturtle::fanout_view<Ntk>;
    nb::class_<FanoutNtk, Ntk> fanout(m, fmt::format("Fanout{}", network_name).c_str(),
                                      R"pb(Extends a network with fanout information.)pb");
    fanout
        .def(nb::init<>(), R"pb(Creates an empty fanout view.)pb")
        // The native constructor keeps node maps that point at ``ntk``.
        .def(nb::init<const Ntk&>(), nb::arg("ntk"), nb::keep_alive<1, 2>(),
             R"pb(Creates a fanout view sharing the network's storage. Use clone() for independence.)pb")
        .def(
            "fanouts",
            [](const FanoutNtk& ntk, const Node& n)
            {
                check_node(ntk, n);
                std::vector<Node> fanouts;
                // The native map does not cover inputs that no gate follows, i.e., inputs preceded by all non-inputs.
                const auto non_inputs = ntk.size() - ntk.num_pis();
                if (n >= non_inputs && ntk.pi_at(static_cast<uint32_t>(n - non_inputs)) == n)
                {
                    return fanouts;
                }
                // Native updates list a gate once per fanin, unlike the initial computation.
                ntk.foreach_fanout(n,
                                   [&fanouts](const auto& f)
                                   {
                                       if (fanouts.empty() || fanouts.back() != f)
                                       {
                                           fanouts.push_back(f);
                                       }
                                   });
                return fanouts;
            },
            nb::arg("n"), R"pb(Returns the gate fanouts of node ``n``; primary outputs are excluded.)pb");
    bind_copies(fanout, &clone_view<FanoutNtk>);
    refuse_pickling(fanout);
}

}  // namespace aigverse::detail
