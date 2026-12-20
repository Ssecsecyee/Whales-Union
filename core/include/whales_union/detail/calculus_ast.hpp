#pragma once

#include <string>
#include <vector>

namespace whales_union::detail {

enum class CalculusNodeKind {
    number, variable, constant, add, subtract, multiply, divide, power, negate, function
};

// Leaves have a textual value; function nodes use the canonical function name
// (ln becomes log; arcsin/arccos/arctan become asin/acos/atan). Operators have
// two children, except negate which has one.
// The tree preserves source operations and their order, without CAS evaluation.
struct CalculusNode {
    CalculusNodeKind kind;
    std::string value;
    std::vector<CalculusNode> children;
};

struct CalculusParseResult {
    bool ok;
    CalculusNode root;
    std::string error;
    std::vector<std::string> conditions;
};

CalculusParseResult parse_calculus_expression(const std::string& input, const std::string& variable);
std::string render_calculus(const CalculusNode& node);

} // namespace whales_union::detail
