#pragma once

#include <string>

namespace whales_union {

struct ExpansionResult {
    bool ok;
    std::string expression;
    std::string error;
};

// Expands algebraic expressions with exact integer/rational coefficients,
// variables, arithmetic operators, parentheses and implicit multiplication.
// Powers use ^ with nonnegative integer constant exponents. A zero polynomial
// to the power of zero is unsupported. Identifiers start with an ASCII letter
// followed by optional letters, digits or underscores (e.g. x, y, x1). Use
// explicit multiplication before parentheses after a multi-character identifier.
// Returns the SymEngine string representation on success or a diagnostic on
// failure. Only exact rational constant denominators are supported. General
// rational-expression cancellation and domain tracking are outside the
// initial scope.
ExpansionResult expand_expression(const std::string& input);

} // namespace whales_union
