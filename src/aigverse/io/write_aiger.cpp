//
// Created by marcel on 03.09.25.
//

#include "aigverse/types.hpp"

#include <fmt/format.h>
#include <mockturtle/algorithms/cleanup.hpp>
#include <mockturtle/io/write_aiger.hpp>
#include <nanobind/nanobind.h>
#include <nanobind/stl/filesystem.h>  // NOLINT(misc-include-cleaner)

#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <memory>
#include <stdexcept>
#include <string>
#include <string_view>
#include <type_traits>

namespace aigverse
{

namespace detail
{

/**
 * @brief Checks whether the node indices of a network are the variable numbers that binary AIGER implies.
 *
 * The format numbers the inputs first and the gates contiguously after them, each gate after its fanins.
 */
template <typename Ntk>
[[nodiscard]] static bool is_aiger_ordered(const Ntk& ntk)
{
    bool     ordered = true;
    uint64_t next    = 1;

    ntk.foreach_ci(
        [&](const auto& n)
        {
            ordered = ntk.node_to_index(n) == next++;
            return ordered;
        });
    if (!ordered)
    {
        return false;
    }

    ntk.foreach_gate(
        [&](const auto& n)
        {
            ordered = ntk.node_to_index(n) == next++;
            ntk.foreach_fanin(n, [&](const auto& f) { ordered = ordered && ntk.get_node(f) < n; });
            return ordered;
        });

    // an output may refer to a dead node behind the last gate
    ntk.foreach_co([&](const auto& f) { ordered = ordered && ntk.node_to_index(ntk.get_node(f)) < next; });

    // the header takes the gate count from `num_gates`
    return ordered && next == uint64_t{1} + ntk.num_cis() + ntk.num_gates();
}

/**
 * @brief Copies a network, without its dangling gates, such that `is_aiger_ordered` holds for the copy.
 *
 * Must be called without the GIL.
 */
template <typename Ntk>
[[nodiscard]] static Ntk to_aiger_order(const Ntk& ntk)
{
    // `cleanup_dangling` writes traversal state into the storage, which copies of a network share.
    Ntk snapshot{ntk};
    {
        // Bindings that hold the GIL may write traversal state into the storage of `ntk`.
        const nanobind::gil_scoped_acquire gil{};
        snapshot._storage = std::make_shared<typename Ntk::storage::element_type>(*ntk._storage);
    }

    if constexpr (std::is_same_v<Ntk, aigverse::named_aig>)
    {
        // Keep the interface names only: `cleanup_dangling` would rename an input that a named gate collapses onto.
        const aigverse::aig unnamed{snapshot._storage};
        snapshot = unnamed;
        ntk.foreach_pi(
            [&](const auto& n)
            {
                if (const auto s = ntk.make_signal(n); ntk.has_name(s))
                {
                    snapshot.set_name(s, ntk.get_name(s));
                }
            });
        ntk.foreach_po(
            [&](const auto&, const uint32_t i)
            {
                if (ntk.has_output_name(i))
                {
                    snapshot.set_output_name(i, ntk.get_output_name(i));
                }
            });
    }

    return mockturtle::cleanup_dangling(snapshot);
}

/**
 * @brief Throws if a name does not fit into one line of the AIGER symbol table.
 *
 * `mockturtle::write_aiger` formats one line per name into a 1024-byte buffer without a bounds check.
 */
static void check_symbol(const std::string_view kind, const uint32_t index, const std::string& name)
{
    constexpr std::size_t buffer_size = 1024;
    // the kind character, the space, the newline, and the terminating null byte
    const auto max_length = buffer_size - 4 - std::to_string(index).size();

    if (name.size() > max_length)
    {
        throw std::invalid_argument(fmt::format("The name of {} {} has {} bytes, but AIGER export supports at most {}",
                                                kind, index, name.size(), max_length));
    }
    if (name.find_first_of(std::string_view{"\n\r\0", 3}) != std::string::npos)
    {
        throw std::invalid_argument(fmt::format(
            "The name of {} {} contains a line break or null byte, which AIGER cannot represent", kind, index));
    }
}

template <typename Ntk>
void write_aiger(nanobind::module_& m)  // NOLINT(misc-use-internal-linkage)
{
    namespace nb = nanobind;  // NOLINT(misc-unused-alias-decls)

    m.def(
        "write_aiger",
        [](const Ntk& ntk, const std::filesystem::path& filename)
        {
            if constexpr (std::is_same_v<Ntk, aigverse::sequential_aig>)
            {
                const auto num_ros = ntk.num_cis() - ntk.num_pis();
                const auto num_ris = ntk.num_cos() - ntk.num_pos();
                if (num_ros != num_ris)
                {
                    throw std::invalid_argument(fmt::format(
                        "Every register needs an output and an input, but the network has {} register outputs and {} "
                        "register inputs",
                        num_ros, num_ris));
                }
            }
            if constexpr (std::is_same_v<Ntk, aigverse::named_aig>)
            {
                ntk.foreach_pi(
                    [&](const auto& n, const uint32_t i)
                    {
                        if (const auto s = ntk.make_signal(n); ntk.has_name(s))
                        {
                            check_symbol("input", i, ntk.get_name(s));
                        }
                    });
                ntk.foreach_po(
                    [&](const auto&, const uint32_t i)
                    {
                        if (ntk.has_output_name(i))
                        {
                            check_symbol("output", i, ntk.get_output_name(i));
                        }
                    });
            }

            if (is_aiger_ordered(ntk))
            {
                mockturtle::write_aiger(ntk, filename.string());
                return;
            }

            mockturtle::write_aiger(to_aiger_order(ntk), filename.string());
        },
        nb::arg("ntk"), nb::arg("filename"),
        R"pb(Writes a logic network to a binary AIGER file.

Binary AIGER numbers all inputs before all gates and leaves no gaps. A network
whose nodes are ordered differently is written as a renumbered copy without
dangling gates; ``ntk`` itself is not changed.

Args:
    ntk: The network to serialize.
    filename: Destination path for the AIGER file.

Raises:
    ValueError: If a register lacks its input or output, or if an input or
        output name contains a line break or null byte or is longer than about
        1,000 bytes.)pb",
        nb::call_guard<nb::gil_scoped_release>());
}

// Explicit instantiations
template void write_aiger<aigverse::sequential_aig>(nanobind::module_& m);
template void write_aiger<aigverse::named_aig>(nanobind::module_& m);
template void write_aiger<aigverse::aig>(nanobind::module_& m);

}  // namespace detail

void bind_write_aiger(nanobind::module_& m)  // NOLINT(misc-use-internal-linkage)
{
    // Registration order matters: nanobind resolves overloads in registration
    // order, and a NamedAig casts to `const aig&` through registered inheritance
    // already in the first pass. Registering the plain AIG first would therefore
    // swallow every NamedAig and silently drop its symbol table.
    detail::write_aiger<aigverse::sequential_aig>(m);
    detail::write_aiger<aigverse::named_aig>(m);
    detail::write_aiger<aigverse::aig>(m);
}

}  // namespace aigverse
