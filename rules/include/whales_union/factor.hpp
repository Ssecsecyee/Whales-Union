#pragma once

#include <whales_union/collect.hpp>

namespace whales_union {

// Factors a univariate polynomial of degree at most two over the rationals.
// Successful results contain the factored expression and equivalent steps.
// A polynomial irreducible over the rationals is a successful result.
// Steps can normalize the polynomial (NORMALIZE_POLYNOMIAL), extract numeric
// and monomial content (FACTOR_COMMON), or factor a quadratic with rational
// roots into primitive integer linear factors (FACTOR_QUADRATIC).
CollectResult factor_polynomial(const std::string& input, const std::string& variable = "x");

} // namespace whales_union
