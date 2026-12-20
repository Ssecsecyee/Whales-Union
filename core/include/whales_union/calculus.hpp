#pragma once

#include <string>
#include <vector>

namespace whales_union {

struct CalculusExpressionResult {
    bool ok;
    std::string expression;
    std::string error;
    std::vector<std::string> conditions;
};

// D3 uses one real variable, exact rational arithmetic and the supported
// elementary functions. The returned conditions are conservative restrictions
// retained from the input, even when normalization cancels an operand.
CalculusExpressionResult normalize_calculus_expression(const std::string& input,
                                                       const std::string& variable = "x");
CalculusExpressionResult differentiate_expression(const std::string& input,
                                                  const std::string& variable = "x");
// Verifies exact equality under the input expressions' real-domain conditions.
// Returns false for invalid input or when equality cannot be established.
bool equivalent_calculus_expressions(const std::string& left, const std::string& right,
                                     const std::string& variable = "x");
bool verify_antiderivative(const std::string& integrand, const std::string& primitive,
                           const std::string& variable = "x");

struct CalculusIntervalResult {
    bool ok;
    std::string error;
    std::string lower;
    std::string upper;
};

// Proves that the original expression is continuous on the closed interval.
// Finite exact constant bounds are returned in the caller's original order.
CalculusIntervalResult validate_calculus_interval(const std::string& input,
                                                   const std::string& lower,
                                                   const std::string& upper,
                                                   const std::string& variable = "x");

// Evaluates at an exact finite constant after checking the original AST's
// real domain; successful results have no unresolved domain conditions.
CalculusExpressionResult evaluate_calculus_expression_at(const std::string& input,
                                                          const std::string& value,
                                                          const std::string& variable = "x");

} // namespace whales_union
