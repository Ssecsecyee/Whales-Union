#pragma once

#include <whales_union/calculus.hpp>
#include <whales_union/calculus_steps.hpp>
#include <whales_union/detail/calculus_ast.hpp>

#include <algorithm>
#include <stdexcept>

namespace whales_union::rules_detail {

using detail::CalculusNode;
using detail::CalculusNodeKind;
using detail::render_calculus;
using Kind = CalculusNodeKind;

inline bool contains_variable(const CalculusNode& node)
{
    if (node.kind == Kind::variable) {
        return true;
    }
    return std::any_of(node.children.begin(), node.children.end(), contains_variable);
}

inline std::string group(const std::string& expression)
{
    return "(" + expression + ")";
}

inline void merge_conditions(std::vector<std::string>& conditions, const std::vector<std::string>& additions)
{
    for (const auto& condition : additions) {
        if (std::find(conditions.begin(), conditions.end(), condition) == conditions.end()) {
            conditions.push_back(condition);
        }
    }
}

inline CalculusExpressionResult normalize(const std::string& expression, const std::string& variable)
{
    auto result = normalize_calculus_expression(expression, variable);
    if (!result.ok) {
        throw std::invalid_argument(result.error);
    }
    return result;
}

inline CalculusStepsResult failure(const std::string& error)
{
    return {false, {}, error, {}, {}};
}

} // namespace whales_union::rules_detail
