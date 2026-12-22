//
// Created by marcel on 04.09.25.
//

#pragma once

#include <fmt/format.h>
#include <fmt/ranges.h>  // NOLINT(misc-include-cleaner)
#include <mockturtle/traits.hpp>

#include <cstddef>
#include <cstdint>
#include <stdexcept>
#include <tuple>
#include <vector>

namespace aigverse
{

/**
 * Edge of a network.
 *
 * @tparam Ntk Network type.
 */
template <typename Ntk>
struct edge
{
    /**
     * Default constructor.
     */
    constexpr edge() noexcept = default;
    /**
     * Constructor.
     *
     * @param src Source node of the edge.
     * @param tgt Target node of the edge.
     * @param w Weight of the edge.
     */
    constexpr edge(const mockturtle::node<Ntk>& src, const mockturtle::node<Ntk>& tgt, const int64_t w = 0) noexcept :
            source{src},
            target{tgt},
            weight{w}
    {}
    /**
     * Equality operator.
     *
     * @param other Edge to compare with.
     * @return True if the edges are equal, false otherwise.
     */
    [[nodiscard]] constexpr bool operator==(const edge& other) const noexcept
    {
        return source == other.source && target == other.target && weight == other.weight;
    }
    /**
     * Inequality operator.
     *
     * @param other Edge to compare with.
     * @return True if the edges are not equal, false otherwise.
     */
    [[nodiscard]] constexpr bool operator!=(const edge& other) const noexcept
    {
        return !(*this == other);
    }
    /**
     * Explicit conversion to tuple.
     */
    [[nodiscard]] constexpr explicit
    operator std::tuple<mockturtle::node<Ntk>, mockturtle::node<Ntk>, int64_t>() const noexcept
    {
        return {source, target, weight};
    }
    /**
     * Source node of the edge.
     */
    mockturtle::node<Ntk> source{};
    /**
     * Target node of the edge.
     */
    mockturtle::node<Ntk> target{};
    /**
     * Weight of the edge.
     */
    int64_t weight{0};
};
/**
 * List of edges of a network.
 *
 * @tparam Ntk Network type.
 */
template <typename Ntk>
struct edge_list
{
    /**
     * Default constructor.
     */
    edge_list() = default;
    /**
     * Constructor.
     *
     * @param network Network.
     */
    explicit edge_list(const Ntk& network) : ntk{network} {};
    /**
     * Constructor.
     *
     * @param es Edges of the network.
     */
    explicit edge_list(const std::vector<edge<Ntk>>& es) : edges{es} {};
    /**
     * Constructor.
     *
     * @param network Network.
     * @param es Edges of the network.
     */
    edge_list(const Ntk& network, const std::vector<edge<Ntk>>& es) : ntk{network}, edges{es} {};
    /**
     * Explicit conversion to vector.
     *
     * @return Edges of the network.
     */
    [[nodiscard]] explicit operator std::vector<edge<Ntk>>() const noexcept
    {
        return edges;
    }
    /**
     * Network.
     */
    [[maybe_unused]] Ntk ntk;
    /**
     * Edges of the network.
     */
    std::vector<edge<Ntk>> edges{};
};
/**
 * @brief Converts a network to an edge list.
 *
 * @tparam Ntk Network type.
 * @param ntk Network.
 * @param regular_weight Weight assigned to non-inverted edges.
 * @param inverted_weight Weight assigned to inverted edges.
 * @return Edge list representation of the network.
 * @throws std::invalid_argument If a register input has no register output.
 */
template <typename Ntk>
[[nodiscard]] edge_list<typename Ntk::base_type> to_edge_list(const Ntk& ntk, const int64_t regular_weight = 0,
                                                              const int64_t inverted_weight = 1)
{
    auto el = edge_list<typename Ntk::base_type>(ntk);

    // estimate edge count for initial vector reservation
    std::size_t edge_count =
        (static_cast<std::size_t>(Ntk::max_fanin_size) * static_cast<std::size_t>(ntk.num_gates())) +
        static_cast<std::size_t>(ntk.num_pos());

    if constexpr (mockturtle::has_foreach_ri_v<Ntk> && mockturtle::has_ro_at_v<Ntk>)
    {
        // num_registers() asserts that ROs and RIs are paired, which does not hold while registers are built.
        const auto num_ris = ntk.num_cos() - ntk.num_pos();
        if (num_ris > ntk.num_cis() - ntk.num_pis())
        {
            throw std::invalid_argument("register input has no register output");
        }
        edge_count += static_cast<std::size_t>(num_ris);
    }

    el.edges.reserve(edge_count);

    // constants, primary inputs, and regular nodes
    ntk.foreach_node(
        [&ntk, regular_weight, inverted_weight, &el](const auto& n)
        {
            ntk.foreach_fanin(n,
                              [&ntk, regular_weight, inverted_weight, &el, &n](const auto& f)
                              {
                                  el.edges.emplace_back(ntk.node_to_index(ntk.get_node(f)), ntk.node_to_index(n),
                                                        ntk.is_complemented(f) ? inverted_weight : regular_weight);
                              });
        });

    // primary outputs
    auto po_target = ntk.size();
    ntk.foreach_po(
        [&ntk, regular_weight, inverted_weight, &el, &po_target](const auto& po)
        {
            el.edges.emplace_back(ntk.node_to_index(ntk.get_node(po)), po_target++,
                                  ntk.is_complemented(po) ? inverted_weight : regular_weight);
        });

    // register connections (RI to RO)
    if constexpr (mockturtle::has_foreach_ri_v<Ntk> && mockturtle::has_ro_at_v<Ntk>)
    {
        ntk.foreach_ri(
            [&ntk, regular_weight, inverted_weight, &el](const auto& ri, const auto index)
            {
                // RIs and ROs are paired by position; ri_to_ro() cannot tell apart RIs driven by the same signal
                el.edges.emplace_back(ntk.node_to_index(ntk.get_node(ri)), ntk.node_to_index(ntk.ro_at(index)),
                                      ntk.is_complemented(ri) ? inverted_weight : regular_weight);
            });
    }

    return el;
}

}  // namespace aigverse

namespace fmt
{

// make edge compatible with fmt::format
template <typename Ntk>
struct formatter<aigverse::edge<Ntk>>  // NOLINT(misc-include-cleaner)
{
    template <typename ParseContext>
    constexpr auto parse(ParseContext& ctx)
    {
        return ctx.begin();
    }

    template <typename FormatContext>
    auto format(const aigverse::edge<Ntk>& e, FormatContext& ctx) const
    {
        return format_to(ctx.out(), "Edge(s:{},t:{},w:{})", e.source, e.target, e.weight);
    }
};

// make edge_list compatible with fmt::format
template <typename Ntk>
struct formatter<aigverse::edge_list<Ntk>>  // NOLINT(misc-include-cleaner)
{
    template <typename ParseContext>
    constexpr auto parse(ParseContext& ctx)
    {
        return ctx.begin();
    }

    template <typename FormatContext>
    auto format(const aigverse::edge_list<Ntk>& el, FormatContext& ctx) const
    {
        return format_to(ctx.out(), "{}", el.edges);
    }
};

}  // namespace fmt
