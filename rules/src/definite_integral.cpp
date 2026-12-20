#include "calculus_detail.hpp"

#include <utility>

namespace whales_union {
namespace {

DefiniteIntegralResult definite_failure(const std::string& error)
{
    return {false, {}, error, {}, {}, {}, {}};
}

} // namespace

DefiniteIntegralResult integrate_definite(const std::string& input, const std::string& lower,
                                          const std::string& upper, const std::string& variable)
{
    using namespace rules_detail;
    try {
        // Check the original expression before simplification can cancel a
        // singularity. The bound order is retained even when lower > upper.
        const auto interval = validate_calculus_interval(input, lower, upper, variable);
        if (!interval.ok) {
            return definite_failure(interval.error);
        }
        auto integrated = integrate_with_steps(input, variable);
        if (!integrated.ok) {
            return definite_failure(integrated.error);
        }
        if (!verify_antiderivative(input, integrated.expression, variable)) {
            return definite_failure("Definite integral primitive failed verification");
        }

        const auto primitive_interval = validate_calculus_interval(
            integrated.expression, interval.lower, interval.upper, variable);
        if (!primitive_interval.ok) {
            return definite_failure("Primitive interval: " + primitive_interval.error);
        }

        const auto low = evaluate_calculus_expression_at(integrated.expression, interval.lower, variable);
        const auto high = evaluate_calculus_expression_at(integrated.expression, interval.upper, variable);
        if (!low.ok || !high.ok) {
            return definite_failure(low.ok ? high.error : low.error);
        }
        if (!low.conditions.empty() || !high.conditions.empty()) {
            return definite_failure("Endpoint evaluation has unresolved domain conditions");
        }

        const auto difference = group(high.expression) + "-" + group(low.expression);
        const auto exact = normalize_calculus_expression(difference, variable);
        if (!exact.ok) {
            return definite_failure(exact.error);
        }
        const auto parsed = detail::parse_calculus_expression(exact.expression, variable);
        if (!parsed.ok || contains_variable(parsed.root) || !exact.conditions.empty() ||
            !parsed.conditions.empty() || !equivalent_calculus_expressions(difference, exact.expression, variable)) {
            return definite_failure("Endpoint difference is not a verified exact constant");
        }

        integrated.steps.push_back({"INT_EVALUATE_BOUNDS", difference, exact.expression, variable});
        return {true, exact.expression, {}, integrated.expression, low.expression, high.expression,
                std::move(integrated.steps)};
    } catch (const std::exception& error) {
        return definite_failure(error.what());
    }
}

} // namespace whales_union
