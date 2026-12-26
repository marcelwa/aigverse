#include "aigverse/clone.hpp"
#include "aigverse/types.hpp"

#include <mockturtle/algorithms/cleanup.hpp>
#include <mockturtle/algorithms/collapse_mapped.hpp>
#include <mockturtle/algorithms/lut_mapper.hpp>
#include <mockturtle/algorithms/lut_mapping.hpp>
#include <mockturtle/algorithms/satlut_mapping.hpp>
#include <mockturtle/utils/name_utils.hpp>
#include <mockturtle/views/mapping_view.hpp>
#include <nanobind/nanobind.h>
#include <nanobind/stl/optional.h>  // NOLINT(misc-include-cleaner)
#include <nanobind/stl/string.h>    // NOLINT(misc-include-cleaner)

#include <cstdint>
#include <limits>
#include <optional>
#include <stdexcept>
#include <string>
#include <type_traits>

namespace aigverse
{
namespace
{
namespace nb = nanobind;

// The engines add round counts in 32 bits without checking for overflow, so they are limited to 16 bits here.
klut map_luts(const aig& ntk, const std::string& algorithm, const uint32_t cut_size, const uint32_t cut_limit,
              const uint16_t area_flow_rounds, const std::optional<uint16_t> ela_rounds, const bool verbose,
              const bool area_oriented_mapping, const uint32_t required_delay, const uint32_t area_share_rounds,
              const bool recompute_cuts, const bool compute_truth, const uint32_t conflict_limit,
              const uint32_t window_size)
{
    const bool heuristic = algorithm == "heuristic";
    const bool windowed  = algorithm == "sat_windowed";
    const bool sat       = windowed || algorithm == "sat";
    if (!heuristic && !sat && algorithm != "classic")
    {
        throw nb::value_error("algorithm must be 'heuristic', 'classic', 'sat', or 'sat_windowed'");
    }
    // The native engines store cuts in fixed-size arrays without checking these limits.
    if (cut_size < 2 || cut_size > 16)
    {
        throw nb::value_error("cut_size must be between 2 and 16");
    }
    if (cut_limit < 1 || cut_limit > (heuristic ? 31 : 24))
    {
        throw nb::value_error("cut_limit must be between 1 and 31 for heuristic, or 1 and 24 otherwise");
    }
    if (!heuristic && (area_oriented_mapping || required_delay != 0 || !recompute_cuts || compute_truth))
    {
        throw nb::value_error("area_oriented_mapping, required_delay, recompute_cuts, and compute_truth are supported "
                              "only by algorithm='heuristic'");
    }
    // The SAT solver takes a signed limit.
    if (conflict_limit > std::numeric_limits<int32_t>::max())
    {
        throw nb::value_error("conflict_limit must be less than 2**31");
    }
    if (area_oriented_mapping && required_delay != 0)
    {
        throw nb::value_error("required_delay requires area_oriented_mapping=False");
    }

    auto cleaned = mockturtle::cleanup_dangling(ntk);
    if (heuristic)
    {
        mockturtle::lut_map_params ps{};
        ps.cut_enumeration_ps.cut_size             = cut_size;
        ps.cut_enumeration_ps.cut_limit            = cut_limit;
        ps.cut_enumeration_ps.minimize_truth_table = compute_truth;
        ps.area_flow_rounds                        = area_flow_rounds;
        ps.ela_rounds                              = ela_rounds.value_or(ps.ela_rounds);
        ps.verbose                                 = verbose;
        ps.area_oriented_mapping                   = area_oriented_mapping;
        ps.required_delay                          = required_delay;
        ps.area_share_rounds                       = area_share_rounds;
        ps.recompute_cuts                          = recompute_cuts;
        // The engine can expand only recomputed cuts without truth tables.
        ps.cut_expansion = recompute_cuts && !compute_truth;
        return compute_truth ? mockturtle::lut_map<aig, true>(cleaned, ps) : mockturtle::lut_map(cleaned, ps);
    }

    // SAT recovery needs the AIG's structural cuts, so the LUTs are materialized last.
    mockturtle::mapping_view<aig>  mapping(cleaned);
    mockturtle::lut_mapping_params ps{};
    ps.cut_enumeration_ps.cut_size = cut_size;
    // The engine reserves one retained cut for the node itself.
    ps.cut_enumeration_ps.cut_limit = cut_limit + 1;
    // Native rounds include initialization.
    ps.rounds     = area_flow_rounds + 1;
    ps.rounds_ela = ela_rounds.value_or(ps.rounds_ela);
    ps.verbose    = verbose;
    mockturtle::lut_mapping(mapping, ps);

    mockturtle::satlut_mapping_params recovery{};
    recovery.cut_enumeration_ps = ps.cut_enumeration_ps;
    recovery.conflict_limit     = conflict_limit;
    recovery.verbose            = verbose;
    if (windowed)
    {
        mockturtle::satlut_mapping(mapping, window_size, recovery);
    }
    else if (sat)
    {
        mockturtle::satlut_mapping(mapping, recovery);
    }

    const auto mapped = mockturtle::collapse_mapped_network<klut>(mapping);
    if (!mapped)
    {
        throw std::runtime_error("LUT mapping could not be collapsed");
    }
    return *mapped;
}

template <typename Ntk, typename Result, typename... Options>
void bind_mapping(nb::module_& m, klut (*map)(const aig&, Options...))
{
    m.def(
        "lut_mapping",
        [map](const Ntk& ntk, const Options... options) -> Result
        {
            // A sequential network converts to its combinational base, which would silently drop the registers.
            if (!nb::cast<bool>(nb::find(&ntk).attr("is_combinational")))
            {
                throw nb::value_error("lut_mapping requires a combinational network");
            }
            const auto                   snapshot = clone_network(ntk);
            const nb::gil_scoped_release release{};
            Result                       result(map(snapshot, options...));
            if constexpr (std::is_same_v<Result, named_klut>)
            {
                mockturtle::restore_pio_names_by_order(snapshot, result);
                mockturtle::restore_network_name(snapshot, result);
            }
            return result;
        },
        nb::arg("ntk"), nb::kw_only(), nb::arg("algorithm") = "heuristic", nb::arg("cut_size") = 6,
        nb::arg("cut_limit") = 8, nb::arg("area_flow_rounds") = 1, nb::arg("ela_rounds") = nb::none(),
        nb::arg("verbose") = false, nb::arg("area_oriented_mapping") = false, nb::arg("required_delay") = 0,
        nb::arg("area_share_rounds") = 2, nb::arg("recompute_cuts") = true, nb::arg("compute_truth") = false,
        nb::arg("conflict_limit") = 10000, nb::arg("window_size") = 32,
        R"pb(Maps a combinational AIG to a fresh k-LUT network, preserving its interface.

Args:
    ntk: The AIG to map. NamedAig produces NamedKlut with PI/PO names and order preserved.
    algorithm: ``"heuristic"`` (default), ``"classic"``, ``"sat"``, or ``"sat_windowed"``.
        SAT modes improve a classic seed on the original AIG before collapsing it.
    cut_size: Maximum LUT fanin count, from 2 to 16.
    cut_limit: Retained nontrivial cuts per node, from 1 to 31 for heuristic or 1 to 24 otherwise.
    area_flow_rounds: Additional area-flow passes after initialization, at most 65535.
    ela_rounds: Exact local area passes, at most 65535. Defaults to 2 for heuristic, 1 otherwise.
    verbose: Whether to print native progress information.
    area_oriented_mapping: Heuristic only; optimize area instead of depth.
    required_delay: Heuristic only; target depth up to which delay is traded for area, or 0 for the
        minimum depth. Requires delay-oriented mapping. The engine does not count one-input LUTs, so the
        result can be deeper, and it prints a warning if the target is unreachable.
    area_share_rounds: Heuristic only; backward area-sharing passes. Ignored otherwise.
    recompute_cuts: Heuristic only; recompute cuts at each pass.
    compute_truth: Heuristic only; use cut truth tables to drop inputs a cut does not depend on.
        Every returned LUT has its truth table regardless of this setting.
    conflict_limit: SAT modes only; conflicts per solve, less than 2**31, or 0 for no limit. Ignored otherwise.
    window_size: ``"sat_windowed"`` only; maximum number of AIG gates per window. Ignored otherwise.
        Cells whose cone exceeds it keep their classic mapping.

Returns:
    An independent Klut, or NamedKlut for NamedAig. The input is unchanged.

Raises:
    TypeError: If a control has the wrong type or a pass count exceeds 65535.
    ValueError: If the input has registers, another control is out of range, or controls are incompatible.)pb");
}
}  // namespace

void bind_lut_mapping(nanobind::module_& m)  // NOLINT(misc-use-internal-linkage)
{
    bind_mapping<named_aig, named_klut>(m, &map_luts);
    bind_mapping<aig, klut>(m, &map_luts);
}
}  // namespace aigverse
