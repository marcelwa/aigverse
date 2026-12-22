#pragma once

namespace aigverse
{

/**
 * @brief Returns an independent copy of a network, including the names of a named view.
 *
 * Copying a network shares its storage, and a named view inherits `clone()`, which returns the unnamed base network.
 */
template <typename Ntk>
Ntk clone_network(const Ntk& ntk)
{
    auto result                                   = ntk;
    static_cast<typename Ntk::base_type&>(result) = ntk.clone();
    return result;
}

/**
 * @brief Returns the network to run a view-building, otherwise read-only algorithm on.
 *
 * Views write traversal state into the storage of `ntk`. The GIL protects that state where it exists, so a shallow copy
 * suffices; free-threaded builds need an independent one.
 */
template <typename Ntk>
Ntk isolate(const Ntk& ntk)
{
#ifdef NB_FREE_THREADED
    return clone_network(ntk);
#else
    return ntk;
#endif
}

}  // namespace aigverse
