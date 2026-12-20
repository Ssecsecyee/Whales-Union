#include "calculus_detail.hpp"

#include <whales_union/detail/quadratic.hpp>
#include <whales_union/expand.hpp>
#include <whales_union/factor.hpp>

#include <array>
#include <optional>
#include <utility>

namespace whales_union {
namespace {

using namespace rules_detail;
using Candidate = std::optional<CalculusExpressionResult>;

struct PrimitiveRule {
    std::string expression;
    const char* rule;
};

constexpr std::size_t max_parts_degree = 6;

void product_factors(const CalculusNode& node, std::vector<const CalculusNode*>& factors)
{
    if (node.kind == Kind::multiply) {
        product_factors(node.children[0], factors);
        product_factors(node.children[1], factors);
    } else {
        factors.push_back(&node);
    }
}

class IntegralRules {
public:
    IntegralRules(const std::string& variable, CalculusStepsResult& result)
        : variable_(variable), result_(result) {}

    std::string apply(const CalculusNode& node, bool allow_rewrite = true)
    {
        const auto input = render_calculus(node);
        if (const auto constant = constant_value(input)) {
            return record(input, "INT_CONSTANT", group(*constant) + "*" + variable_);
        }

        switch (node.kind) {
        case Kind::negate:
            return record(input, "INT_NEGATE", "-" + group(apply(node.children[0])));
        case Kind::add:
        case Kind::subtract: {
            const auto left = apply(node.children[0]);
            const auto right = apply(node.children[1]);
            return record(input, "INT_SUM", group(left) + (node.kind == Kind::add ? "+" : "-") + group(right));
        }
        case Kind::multiply: {
            const auto& left = node.children[0];
            const auto& right = node.children[1];
            if (const auto constant = constant_value(render_calculus(left))) {
                return record(input, "INT_SCALAR", group(*constant) + "*" + group(apply(right)));
            }
            if (const auto constant = constant_value(render_calculus(right))) {
                return record(input, "INT_SCALAR", group(*constant) + "*" + group(apply(left)));
            }
            break;
        }
        case Kind::divide:
            if (const auto constant = constant_value(render_calculus(node.children[1]))) {
                return record(input, "INT_SCALAR", group(apply(node.children[0])) + "/" + group(*constant));
            }
            break;
        default:
            break;
        }

        if (const auto primitive = inverse_trig(node)) {
            return *primitive;
        }
        if (const auto primitive = trig_power(node)) {
            return *primitive;
        }

        if (const auto direct = outer_rule(node)) {
            if (node.kind == Kind::function) {
                const auto& argument = node.children[0];
                const auto& inner = node.value == "log" && argument.kind == Kind::function &&
                    argument.value == "abs" ? argument.children[0] : argument;
                const auto slope = constant_derivative(render_calculus(inner));
                if (slope && *slope != "0") {
                    if (const auto checked = verified(input, group(direct->expression) + "/" + group(*slope))) {
                        return finish(input, direct->rule, *checked);
                    }
                }
            }
            if (const auto checked = scaled_candidate(input, direct->expression)) {
                return finish(input, direct->rule, *checked);
            }
        }

        if (node.kind == Kind::multiply) {
            std::vector<const CalculusNode*> factors;
            product_factors(node, factors);
            for (const auto* factor : factors) {
                if (const auto outer = outer_rule(*factor)) {
                    if (const auto checked = scaled_candidate(input, outer->expression)) {
                        return finish(input, "INT_SUBSTITUTION", *checked);
                    }
                }
            }
            if (const auto primitive = parts(node)) {
                return *primitive;
            }
        }
        if (node.kind == Kind::divide) {
            if (const auto primitive = partial_fraction(node)) {
                return *primitive;
            }
        }

        if (allow_rewrite) {
            // D2 expansion also handles products of polynomial terms. For a
            // rational or transcendental expression, use D3 normalization.
            const auto expanded = expand_expression(input);
            const auto rewritten = expanded.ok ? expanded.expression : normalize(input, variable_).expression;
            const auto parsed = detail::parse_calculus_expression(rewritten, variable_);
            if (parsed.ok && render_calculus(parsed.root) != input &&
                equivalent_calculus_expressions(input, rewritten, variable_)) {
                return record(input, "INT_SIMPLIFY", apply(parsed.root, false));
            }
        }

        throw std::invalid_argument("Unsupported integration rule for: " + input);
    }

private:
    std::optional<std::string> constant_value(const std::string& expression) const
    {
        const auto normalized = normalize_calculus_expression(expression, variable_);
        if (!normalized.ok) {
            return std::nullopt;
        }
        const auto parsed = detail::parse_calculus_expression(normalized.expression, variable_);
        if (!parsed.ok || contains_variable(parsed.root)) {
            return std::nullopt;
        }
        return normalized.expression;
    }

    std::optional<std::string> constant_derivative(const std::string& expression) const
    {
        const auto derivative = differentiate_expression(expression, variable_);
        if (!derivative.ok) {
            return std::nullopt;
        }
        return constant_value(derivative.expression);
    }

    Candidate verified(const std::string& input, const std::string& candidate) const
    {
        auto normalized = normalize_calculus_expression(candidate, variable_);
        if (!normalized.ok || !verify_antiderivative(input, normalized.expression, variable_)) {
            return std::nullopt;
        }
        return normalized;
    }

    std::string scalar_part(const CalculusNode& node) const
    {
        if (!contains_variable(node)) {
            return render_calculus(node);
        }
        if (node.kind == Kind::multiply || node.kind == Kind::divide) {
            return group(scalar_part(node.children[0])) + (node.kind == Kind::multiply ? "*" : "/") +
                   group(scalar_part(node.children[1]));
        }
        if (node.kind == Kind::negate) {
            return "-" + group(scalar_part(node.children[0]));
        }
        return "1";
    }

    // A reverse-chain candidate may differ from the integrand by an exact
    // constant factor only. Conditions of failed trials are never retained.
    Candidate scaled_candidate(const std::string& input, const std::string& candidate) const
    {
        if (const auto checked = verified(input, candidate)) {
            return checked;
        }
        const auto derivative = differentiate_expression(candidate, variable_);
        if (!derivative.ok || equivalent_calculus_expressions(derivative.expression, "0", variable_)) {
            return std::nullopt;
        }

        // Factor out exact variable-independent multipliers first. Some CAS
        // forms, such as exp(u)/exp(u), need not normalize to a literal 1.
        const auto normalized_input = normalize_calculus_expression(input, variable_);
        const auto parsed_input = normalized_input.ok ?
            detail::parse_calculus_expression(normalized_input.expression, variable_) : detail::CalculusParseResult{};
        const auto parsed_derivative = detail::parse_calculus_expression(derivative.expression, variable_);
        if (parsed_input.ok && parsed_derivative.ok) {
            const auto scalar = constant_value(group(scalar_part(parsed_input.root)) + "/" +
                                               group(scalar_part(parsed_derivative.root)));
            if (scalar) {
                if (const auto checked = verified(input, group(*scalar) + "*" + group(candidate))) {
                    return checked;
                }
            }
        }
        const auto ratio = constant_value(group(input) + "/" + group(derivative.expression));
        if (!ratio) {
            return std::nullopt;
        }
        return verified(input, group(*ratio) + "*" + group(candidate));
    }

    std::string finish(const std::string& input, const char* rule, const CalculusExpressionResult& checked)
    {
        const auto parsed_input = detail::parse_calculus_expression(input, variable_);
        const auto parsed_output = detail::parse_calculus_expression(checked.expression, variable_);
        if (!parsed_input.ok || !parsed_output.ok) {
            throw std::logic_error("Verified integration expression could not be reparsed");
        }
        merge_conditions(result_.conditions, parsed_input.conditions);
        merge_conditions(result_.conditions, checked.conditions);
        merge_conditions(result_.conditions, parsed_output.conditions);
        result_.steps.push_back({rule, input, checked.expression, variable_});
        return checked.expression;
    }

    std::string record(const std::string& input, const char* rule, const std::string& candidate)
    {
        const auto checked = verified(input, candidate);
        if (!checked) {
            throw std::logic_error("Integration rule failed exact verification: " + std::string(rule));
        }
        return finish(input, rule, *checked);
    }

    PrimitiveRule power_primitive(const CalculusNode& base, const std::string& exponent) const
    {
        const auto u = group(render_calculus(base));
        const auto n = normalize(exponent, variable_).expression;
        if (n == "-1") {
            return {"log(abs" + u + ")", base.kind == Kind::variable ? "INT_RECIPROCAL" : "INT_SUBSTITUTION"};
        }
        const auto next = normalize(group(n) + "+1", variable_).expression;
        return {u + "^" + group(next) + "/" + group(next),
                base.kind == Kind::variable ? "INT_POWER" : "INT_SUBSTITUTION"};
    }

    std::optional<PrimitiveRule> outer_rule(const CalculusNode& node) const
    {
        if (node.kind == Kind::variable) {
            return power_primitive(node, "1");
        }
        if (node.kind == Kind::power) {
            return power_primitive(node.children[0], render_calculus(node.children[1]));
        }
        if (node.kind == Kind::divide) {
            const auto& denominator = node.children[1];
            if (denominator.kind == Kind::power) {
                return power_primitive(denominator.children[0], "-" + group(render_calculus(denominator.children[1])));
            }
            if (denominator.kind == Kind::function && denominator.value == "sqrt") {
                return power_primitive(denominator.children[0], "-1/2");
            }
            return power_primitive(denominator, "-1");
        }
        if (node.kind != Kind::function) {
            return std::nullopt;
        }
        const auto& argument = node.children[0];
        const auto u = group(render_calculus(argument));
        const char* rule = argument.kind == Kind::variable ? "INT_FUNCTION" : "INT_SUBSTITUTION";
        if (node.value == "sin") {
            return PrimitiveRule{"-cos" + u, rule};
        }
        if (node.value == "cos") {
            return PrimitiveRule{"sin" + u, rule};
        }
        if (node.value == "exp") {
            return PrimitiveRule{"exp" + u, rule};
        }
        if (node.value == "tan") {
            return PrimitiveRule{"-log(abs(cos" + u + "))", rule};
        }
        if (node.value == "log") {
            const auto& inner = argument.kind == Kind::function && argument.value == "abs" ?
                argument.children[0] : argument;
            return PrimitiveRule{group(render_calculus(inner)) + "*(log" + u + "-1)", "INT_PARTS"};
        }
        if (node.value == "sqrt") {
            return power_primitive(argument, "1/2");
        }
        return std::nullopt;
    }

    std::optional<std::string> inverse_trig(const CalculusNode& node)
    {
        const CalculusNode* denominator = nullptr;
        const CalculusNode* radicand = nullptr;
        std::optional<std::string> numerator;
        if (node.kind == Kind::divide) {
            denominator = &node.children[1];
            numerator = constant_value(render_calculus(node.children[0]));
            if (denominator->kind == Kind::function && denominator->value == "sqrt") {
                radicand = &denominator->children[0];
            } else if (denominator->kind == Kind::power &&
                       normalize(render_calculus(denominator->children[1]), variable_).expression == "1/2") {
                radicand = &denominator->children[0];
            }
        } else if (node.kind == Kind::power) {
            const auto exponent = normalize(render_calculus(node.children[1]), variable_).expression;
            if (exponent == "-1/2") {
                radicand = &node.children[0];
            } else if (exponent == "-1") {
                denominator = &node.children[0];
            }
            numerator = "1";
        }

        const auto input = render_calculus(node);
        if (radicand) {
            // The direct form recognizes 1/sqrt(1-u^2), also when a
            // multiple of u' occurs in the numerator.
            if (radicand->kind == Kind::subtract &&
                equivalent_calculus_expressions(render_calculus(radicand->children[0]), "1", variable_)) {
                const auto& square = radicand->children[1];
                if (square.kind == Kind::power) {
                    const auto half = normalize(group(render_calculus(square.children[1])) + "/2", variable_).expression;
                    if (half != "0" && half.front() != '-' && half.find('/') == std::string::npos) {
                        auto inner = render_calculus(square.children[0]);
                        if (half != "1") {
                            inner = group(inner) + "^" + group(half);
                        }
                        const auto candidate = "asin" + group(inner);
                        if (const auto checked = scaled_candidate(input, candidate)) {
                            return finish(input, "INT_ARCSIN", *checked);
                        }
                    }
                }
            }

            // Complete the square for a concave rational quadratic radicand.
            const auto polynomial = detail::extract_quadratic(render_calculus(*radicand), variable_);
            if (!polynomial.ok || !numerator || polynomial.coefficients[2].front() != '-') {
                return std::nullopt;
            }
            const auto a = group(polynomial.coefficients[2]);
            const auto b = group(polynomial.coefficients[1]);
            const auto c = group(polynomial.coefficients[0]);
            const auto height = normalize(c + "-" + b + "^2/(4*" + a + ")", variable_).expression;
            if (height == "0" || height.front() == '-') {
                return std::nullopt;
            }
            const auto scale = "sqrt(-" + a + ")";
            const auto shifted = group(variable_ + "+" + b + "/(2*" + a + ")");
            const auto argument = scale + "*" + shifted + "/sqrt" + group(height);
            const auto candidate = group(*numerator) + "/" + scale + "*asin" + group(argument);
            if (const auto checked = verified(input, candidate)) {
                return finish(input, "INT_ARCSIN", *checked);
            }
            return std::nullopt;
        }

        if (!denominator || !numerator) {
            return std::nullopt;
        }
        const auto polynomial = detail::extract_quadratic(render_calculus(*denominator), variable_);
        if (!polynomial.ok || polynomial.coefficients[2] == "0") {
            return std::nullopt;
        }
        const auto a = group(polynomial.coefficients[2]);
        const auto b = group(polynomial.coefficients[1]);
        const auto c = group(polynomial.coefficients[0]);
        // For a negative discriminant, a*q=(a*x+b/2)^2 + (a*c-b^2/4).
        const auto discriminant = normalize(a + "*" + c + "-" + b + "^2/4", variable_).expression;
        if (discriminant == "0" || discriminant.front() == '-') {
            return std::nullopt;
        }
        const auto root = "sqrt" + group(discriminant);
        const auto argument = group(a + "*" + variable_ + "+" + b + "/2") + "/" + root;
        const auto candidate = group(*numerator) + "/" + root + "*atan" + group(argument);
        if (const auto checked = verified(input, candidate)) {
            return finish(input, "INT_ARCTAN", *checked);
        }
        return std::nullopt;
    }

    std::optional<std::string> trig_power(const CalculusNode& node)
    {
        if (node.kind != Kind::power) {
            return std::nullopt;
        }
        const auto& function = node.children[0];
        if (function.kind != Kind::function || (function.value != "sin" && function.value != "cos")) {
            return std::nullopt;
        }
        const auto exponent = normalize(render_calculus(node.children[1]), variable_).expression;
        if (exponent != "2" && exponent != "3") {
            return std::nullopt;
        }
        const auto argument = render_calculus(function.children[0]);
        const auto slope = constant_derivative(argument);
        if (!slope || *slope == "0") {
            return std::nullopt;
        }
        const auto u = group(argument);
        const auto sine = "sin" + u;
        const auto cosine = "cos" + u;
        std::string primitive;
        if (exponent == "2") {
            primitive = u + "/2" + (function.value == "sin" ? "-" : "+") + sine + "*" + cosine + "/2";
        } else if (function.value == "sin") {
            primitive = "-" + cosine + "+" + cosine + "^3/3";
        } else {
            primitive = sine + "-" + sine + "^3/3";
        }
        const auto input = render_calculus(node);
        if (const auto checked = verified(input, group(primitive) + "/" + group(*slope))) {
            return finish(input, "INT_TRIG_POWER", *checked);
        }
        return std::nullopt;
    }

    std::optional<std::string> parts(const CalculusNode& node)
    {
        const CalculusNode* function = nullptr;
        std::vector<const CalculusNode*> factors;
        product_factors(node, factors);
        std::string polynomial = "1";
        for (const auto* factor : factors) {
            if (factor->kind == Kind::function && contains_variable(*factor) &&
                (factor->value == "exp" || factor->value == "sin" || factor->value == "cos")) {
                if (function) {
                    return std::nullopt;
                }
                function = factor;
            } else {
                polynomial += "*" + group(render_calculus(*factor));
            }
        }
        if (!function) {
            return std::nullopt;
        }
        const auto argument = render_calculus(function->children[0]);
        const auto slope = constant_derivative(argument);
        if (!slope || *slope == "0") {
            return std::nullopt;
        }

        // Repeated parts terminates when the polynomial derivative becomes
        // constant. Bound the degree before constructing the primitive chain.
        std::vector<std::string> polynomials{normalize(polynomial, variable_).expression};
        while (!constant_value(polynomials.back())) {
            if (polynomials.size() > max_parts_degree) {
                return std::nullopt;
            }
            const auto derivative = differentiate_expression(polynomials.back(), variable_);
            if (!derivative.ok) {
                return std::nullopt;
            }
            polynomials.push_back(derivative.expression);
        }

        struct LocalIntegral {
            std::string input;
            const char* rule;
            CalculusExpressionResult result;
        };
        std::vector<LocalIntegral> function_steps;
        std::vector<LocalIntegral> parts_steps;
        std::vector<std::string> primitives{render_calculus(*function)};
        const auto u = group(argument);
        const auto sine = "sin" + u;
        const auto cosine = "cos" + u;
        const std::array<std::string, 4> cycle = function->value == "sin" ?
            std::array<std::string, 4>{sine, "-" + cosine, "-" + sine, cosine} :
            std::array<std::string, 4>{cosine, sine, "-" + cosine, "-" + sine};
        for (std::size_t order = 1; order <= polynomials.size(); ++order) {
            const auto outer = function->value == "exp" ? "exp" + u : cycle[order % cycle.size()];
            const auto candidate = group(outer) + "/" + group(*slope) + "^" + std::to_string(order);
            const auto checked = verified(primitives.back(), candidate);
            if (!checked) {
                return std::nullopt;
            }
            function_steps.push_back({primitives.back(), order == 1 && function->children[0].kind == Kind::variable ?
                "INT_FUNCTION" : "INT_SUBSTITUTION", *checked});
            primitives.push_back(checked->expression);
        }

        // I_k = P^(k)*F_(k+1) - I_(k+1); at the highest order the
        // polynomial is constant and I_(k+1)=0. Verify each local integral.
        std::string remainder;
        for (std::size_t order = polynomials.size(); order-- > 0;) {
            const auto input = order == 0 ? render_calculus(node) :
                group(polynomials[order]) + "*" + group(primitives[order]);
            auto candidate = group(polynomials[order]) + "*" + group(primitives[order + 1]);
            const char* rule = remainder.empty() ? "INT_SCALAR" : "INT_PARTS";
            if (!remainder.empty()) {
                candidate += "-" + group(remainder);
            }
            const auto checked = verified(input, candidate);
            if (!checked) {
                return std::nullopt;
            }
            parts_steps.push_back({input, rule, *checked});
            remainder = checked->expression;
        }

        for (const auto& step : function_steps) {
            finish(step.input, step.rule, step.result);
        }
        for (const auto& step : parts_steps) {
            finish(step.input, step.rule, step.result);
        }
        return remainder;
    }

    std::optional<std::string> partial_fraction(const CalculusNode& node)
    {
        const auto numerator = constant_value(render_calculus(node.children[0]));
        if (!numerator) {
            return std::nullopt;
        }
        // Rational quadratic factorization is already part of D2. It also
        // covers an expanded denominator such as x^2-1.
        const auto denominator = render_calculus(node.children[1]);
        const auto factored = factor_polynomial(denominator, variable_);
        auto factors_tree = factored.ok ? detail::parse_calculus_expression(factored.expression, variable_) :
                                          detail::parse_calculus_expression(denominator, variable_);
        if (!factors_tree.ok) {
            return std::nullopt;
        }
        std::vector<const CalculusNode*> factors;
        product_factors(factors_tree.root, factors);
        std::vector<std::string> linear_factors;
        std::string scalar = "1";
        for (const auto* factor : factors) {
            const auto text = render_calculus(*factor);
            if (const auto constant = constant_value(text)) {
                scalar += "*" + group(*constant);
            } else {
                linear_factors.push_back(text);
            }
        }
        if (linear_factors.size() != 2) {
            return std::nullopt;
        }
        const auto& p = linear_factors[0];
        const auto& q = linear_factors[1];
        const auto dp = constant_derivative(p);
        const auto dq = constant_derivative(q);
        if (!dp || !dq || *dp == "0" || *dq == "0") {
            return std::nullopt;
        }
        const auto difference = group(*dp) + "*" + group(q) + "-" + group(*dq) + "*" + group(p);
        const auto expanded = expand_expression(difference);
        const auto determinant = constant_value(expanded.ok ? expanded.expression : difference);
        if (!determinant || *determinant == "0") {
            return std::nullopt;
        }

        // d(log|p|-log|q|) = (p' q-q' p)/(p q).
        const auto input = render_calculus(node);
        const auto candidate = group(*numerator) + "/" + group(scalar + "*" + group(*determinant)) +
            "*(log(abs" + group(p) + ")-log(abs" + group(q) + "))";
        if (const auto checked = verified(input, candidate)) {
            return finish(input, "INT_PARTIAL_FRACTIONS", *checked);
        }
        return std::nullopt;
    }

    const std::string& variable_;
    CalculusStepsResult& result_;
};

} // namespace

CalculusStepsResult integrate_with_steps(const std::string& input, const std::string& variable)
{
    try {
        const auto parsed = detail::parse_calculus_expression(input, variable);
        if (!parsed.ok) {
            return failure(parsed.error);
        }
        CalculusStepsResult result{true, {}, {}, parsed.conditions, {}};
        result.expression = IntegralRules(variable, result).apply(parsed.root);
        return result;
    } catch (const std::exception& error) {
        return failure(error.what());
    }
}

} // namespace whales_union
