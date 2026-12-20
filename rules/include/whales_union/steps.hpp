#pragma once

#include <whales_union/collect.hpp>

namespace whales_union {

// Expands D1 polynomials, recording equivalent full-expression power,
// distribution and like-term steps. Errors return no partial steps.
CollectResult expand_with_steps(const std::string& input);

} // namespace whales_union
