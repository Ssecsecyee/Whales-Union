#pragma once

#include <string>
#include <vector>

namespace whales_union {

struct SolutionStep {
    std::string rule_id;
    std::string before;
    std::string after;
};

struct CollectResult {
    bool ok;
    std::string expression;
    std::string error;
    std::vector<SolutionStep> steps;
};

// Collects like terms in a top-level sum or difference of monomials using
// the D1 expression grammar. A top-level term that expands to several terms
// is unsupported; general distributive expansion with steps is separate.
// Successful results use the canonical D1 expression and equivalent steps.
// Failures return a diagnostic and no expression or partial steps.
CollectResult collect_like_terms(const std::string& input);

} // namespace whales_union
