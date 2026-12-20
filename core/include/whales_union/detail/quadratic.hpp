#pragma once

#include <array>
#include <string>

namespace whales_union::detail {

struct QuadraticPolynomial {
    bool ok;
    std::string error;
    std::string expanded;
    std::array<std::string, 3> coefficients; // Constant, linear, quadratic.
};

// Extracts exact reduced rational coefficients of a D1 polynomial of degree
// at most two in the specified identifier. Missing coefficients are "0".
// Rejects other identifiers in the original input, even if they cancel.
QuadraticPolynomial extract_quadratic(const std::string& input, const std::string& variable);

} // namespace whales_union::detail
