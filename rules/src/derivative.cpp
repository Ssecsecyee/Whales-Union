#include "calculus_detail.hpp"

#include <utility>

namespace whales_union {
namespace {

using namespace rules_detail;

class DerivativeRules {
public:
    DerivativeRules(const std::string& variable, CalculusStepsResult& result)
        : variable_(variable), result_(result) {}

    std::string apply(const CalculusNode& node)
    {
        if (!contains_variable(node)) {
            return record(node, "DIFF_CONSTANT", "0");
        }

        switch (node.kind) {
        case Kind::variable:
            return record(node, "DIFF_VARIABLE", "1");
        case Kind::negate:
            return record(node, "DIFF_NEGATE", "-" + group(apply(node.children[0])));
        case Kind::add:
        case Kind::subtract: {
            const auto left = apply(node.children[0]);
            const auto right = apply(node.children[1]);
            return record(node, "DIFF_SUM", group(left) + (node.kind == Kind::add ? "+" : "-") + group(right));
        }
        case Kind::multiply:
            return product(node);
        case Kind::divide:
            return quotient(node);
        case Kind::power:
            return power(node);
        case Kind::function:
            return chain(node);
        case Kind::number:
        case Kind::constant:
            break;
        }
        throw std::logic_error("Unsupported differentiation rule");
    }

private:
    std::string record(const CalculusNode& node, const char* rule, const std::string& candidate)
    {
        const auto input = render_calculus(node);
        const auto normalized = normalize(candidate, variable_);
        const auto expected = differentiate_expression(input, variable_);
        if (!expected.ok) {
            throw std::invalid_argument(expected.error);
        }
        if (!equivalent_calculus_expressions(normalized.expression, expected.expression, variable_)) {
            throw std::logic_error("Derivative rule failed exact verification: " + std::string(rule));
        }
        merge_conditions(result_.conditions, expected.conditions);
        merge_conditions(result_.conditions, normalized.conditions);
        result_.steps.push_back({rule, input, normalized.expression, variable_});
        return normalized.expression;
    }

    std::string product(const CalculusNode& node)
    {
        const auto& left = node.children[0];
        const auto& right = node.children[1];
        if (!contains_variable(left)) {
            return record(node, "DIFF_SCALAR", group(render_calculus(left)) + "*" + group(apply(right)));
        }
        if (!contains_variable(right)) {
            return record(node, "DIFF_SCALAR", group(apply(left)) + "*" + group(render_calculus(right)));
        }
        const auto dleft = apply(left);
        const auto dright = apply(right);
        return record(node, "DIFF_PRODUCT", group(dleft) + "*" + group(render_calculus(right)) +
            "+" + group(render_calculus(left)) + "*" + group(dright));
    }

    std::string quotient(const CalculusNode& node)
    {
        const auto& numerator = node.children[0];
        const auto& denominator = node.children[1];
        const auto dnum = apply(numerator);
        const auto den = group(render_calculus(denominator));
        if (!contains_variable(denominator)) {
            return record(node, "DIFF_QUOTIENT", group(dnum) + "/" + den);
        }
        const auto dden = apply(denominator);
        return record(node, "DIFF_QUOTIENT", group(group(dnum) + "*" + den + "-" +
            group(render_calculus(numerator)) + "*" + group(dden)) + "/" + den + "^2");
    }

    std::string power(const CalculusNode& node)
    {
        const auto& base = node.children[0];
        const auto exponent = normalize(render_calculus(node.children[1]), variable_).expression;
        if (exponent == "0") {
            return record(node, "DIFF_POWER", "0");
        }
        const auto derivative = apply(base);
        if (exponent == "1") {
            return record(node, "DIFF_POWER", derivative);
        }
        const auto reduced = normalize(group(exponent) + "-1", variable_).expression;
        return record(node, "DIFF_POWER", group(exponent) + "*" + group(render_calculus(base)) +
            "^" + group(reduced) + "*" + group(derivative));
    }

    std::string chain(const CalculusNode& node)
    {
        const auto& argument = node.children[0];
        const bool log_absolute = node.value == "log" && argument.kind == Kind::function && argument.value == "abs";
        const auto& inner = log_absolute ? argument.children[0] : argument;
        const auto derivative = group(apply(inner));
        const auto u = group(render_calculus(inner));
        std::string outer;
        if (node.value == "sin") {
            outer = "cos" + u;
        } else if (node.value == "cos") {
            outer = "-sin" + u;
        } else if (node.value == "tan") {
            outer = "(1+tan" + u + "^2)";
        } else if (node.value == "exp") {
            outer = "exp" + u;
        } else if (node.value == "log") {
            outer = "1/" + u;
        } else if (node.value == "sqrt") {
            outer = "1/(2*sqrt" + u + ")";
        } else if (node.value == "asin") {
            outer = "1/sqrt(1-" + u + "^2)";
        } else if (node.value == "acos") {
            outer = "-1/sqrt(1-" + u + "^2)";
        } else if (node.value == "atan") {
            outer = "1/(1+" + u + "^2)";
        } else {
            throw std::invalid_argument("Unsupported differentiation function: " + node.value);
        }
        return record(node, "DIFF_CHAIN", group(outer) + "*" + derivative);
    }

    const std::string& variable_;
    CalculusStepsResult& result_;
};

} // namespace

CalculusStepsResult differentiate_with_steps(const std::string& input, const std::string& variable)
{
    try {
        const auto parsed = detail::parse_calculus_expression(input, variable);
        if (!parsed.ok) {
            return failure(parsed.error);
        }
        CalculusStepsResult result{true, {}, {}, parsed.conditions, {}};
        result.expression = DerivativeRules(variable, result).apply(parsed.root);
        return result;
    } catch (const std::exception& error) {
        return failure(error.what());
    }
}

} // namespace whales_union
