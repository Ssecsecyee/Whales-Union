#include <whales_union/equation.hpp>
#include <whales_union/detail/quadratic.hpp>
#include <whales_union/expand.hpp>

#include <symengine/add.h>
#include <symengine/integer.h>
#include <symengine/mul.h>
#include <symengine/parser.h>
#include <symengine/pow.h>
#include <symengine/rational.h>

#include <cctype>
#include <stdexcept>
#include <utility>

namespace whales_union {
namespace {

using Number = SymEngine::RCP<const SymEngine::Number>;
using Expression = SymEngine::RCP<const SymEngine::Basic>;

Number exact_coefficient(const std::string& text)
{
    const auto value = SymEngine::parse(text, true);
    if (!SymEngine::is_a<SymEngine::Integer>(*value) &&
        !SymEngine::is_a<SymEngine::Rational>(*value)) {
        throw std::logic_error("Equation coefficient is not an exact rational number");
    }
    return SymEngine::rcp_static_cast<const SymEngine::Number>(value);
}

Expression integer_square_root(const SymEngine::Integer& value)
{
    const auto root = SymEngine::sqrt(value.rcp_from_this());
    if (SymEngine::is_a_Number(*root)) {
        return root;
    }

    // Extract small square factors without an unbounded integer factorization.
    // The remaining radical is still exact for arbitrarily large coefficients.
    auto remaining = value.as_integer_class();
    SymEngine::integer_class outside = 1;
    for (unsigned long divisor = 2; divisor <= 1000 && divisor * divisor <= remaining; ++divisor) {
        const auto square = divisor * divisor;
        while (remaining % square == 0) {
            remaining /= square;
            outside *= divisor;
        }
    }
    return SymEngine::mul(SymEngine::integer(outside), SymEngine::sqrt(SymEngine::integer(remaining)));
}

Expression positive_square_root(const Number& value)
{
    if (SymEngine::is_a<SymEngine::Rational>(*value)) {
        const auto& rational = static_cast<const SymEngine::Rational&>(*value);
        const auto numerator = rational.get_num();
        const auto denominator = rational.get_den();
        const auto numerator_root = integer_square_root(*numerator);
        const auto denominator_root = integer_square_root(*denominator);
        if (!SymEngine::is_a_Number(*numerator_root) && !SymEngine::is_a_Number(*denominator_root)) {
            // Keep one radical in a rationalized, exact result.
            const auto radicand = SymEngine::integer(numerator->as_integer_class() * denominator->as_integer_class());
            return SymEngine::div(integer_square_root(*radicand), denominator);
        }
        return SymEngine::div(numerator_root, denominator_root);
    }
    return integer_square_root(static_cast<const SymEngine::Integer&>(*value));
}

std::string print_root(const Expression& root)
{
    auto result = root->__str__();
    for (auto pos = result.find("**"); pos != std::string::npos; pos = result.find("**", pos + 1)) {
        result.replace(pos, 2, "^");
    }
    return result;
}

void verify_substitution(const Expression& root, const Number& a, const Number& b, const Number& c)
{
    const auto value = SymEngine::expand(SymEngine::add(
        SymEngine::mul(SymEngine::add(SymEngine::mul(a, root), b), root), c));
    if (!SymEngine::eq(*value, *SymEngine::zero)) {
        throw std::logic_error("Equation root failed exact substitution verification");
    }
}

std::string verify_root(const Expression& root, const Number& a, const Number& b, const Number& c)
{
    // Substitute the actual serialized root into the exact polynomial.
    // SymEngine handles rational and radical arithmetic without approximation.
    const auto text = print_root(root);
    const auto parsed = SymEngine::parse(text, true);
    if (!SymEngine::eq(*parsed, *root)) {
        throw std::logic_error("Equation root could not be represented exactly");
    }
    verify_substitution(parsed, a, b, c);
    return text;
}

std::string quadratic_formula(const std::array<std::string, 3>& coefficients, char sign)
{
    const auto& c = coefficients[0];
    const auto& b = coefficients[1];
    const auto& a = coefficients[2];
    const auto radical = "sqrt((" + b + ")^2-4*(" + a + ")*(" + c + "))";
    return "(-(" + b + ")" + sign + radical + ")/(2*(" + a + "))";
}

std::string compact(const std::string& expression)
{
    std::string result;
    for (const char ch : expression) {
        if (!std::isspace(static_cast<unsigned char>(ch))) {
            result += ch;
        }
    }
    return result;
}

void record(std::vector<SolutionStep>& steps, std::string& current,
            const std::string& rule_id, const std::string& next)
{
    if (compact(current) != compact(next)) {
        steps.push_back({rule_id, current, next});
        current = next;
    }
}

std::string solution_set(const std::string& variable, EquationStatus status,
                         const std::vector<std::string>& roots)
{
    if (status == EquationStatus::all_real_numbers) {
        return variable + " in R";
    }
    std::string result = variable + " in {";
    for (std::size_t i = 0; i < roots.size(); ++i) {
        if (i != 0) {
            result += ", ";
        }
        result += roots[i];
    }
    return result + "}";
}

EquationResult failure(const std::string& error)
{
    return {EquationStatus::error, {}, error, {}};
}

} // namespace

EquationResult solve_equation(const std::string& input, const std::string& variable)
{
    try {
        const auto equal = input.find('=');
        if (equal == std::string::npos || input.find('=', equal + 1) != std::string::npos) {
            return failure("Equation must contain exactly one '='");
        }
        const auto left = input.substr(0, equal);
        const auto right = input.substr(equal + 1);

        // Validate each original side before embedding it into a difference.
        // The degree restriction applies only after subtraction and expansion.
        const auto left_expanded = expand_expression(left);
        if (!left_expanded.ok) return failure(left_expanded.error);
        const auto right_expanded = expand_expression(right);
        if (!right_expanded.ok) return failure(right_expanded.error);

        const auto difference = "(" + left + ")-(" + right + ")";
        const auto polynomial = detail::extract_quadratic(difference, variable);
        if (!polynomial.ok) return failure(polynomial.error);

        const auto& coefficients = polynomial.coefficients;
        const auto c = exact_coefficient(coefficients[0]);
        const auto b = exact_coefficient(coefficients[1]);
        const auto a = exact_coefficient(coefficients[2]);

        // Check that the exact coefficients reconstruct the D1 difference.
        const auto reconstructed = expand_expression("(" + coefficients[2] + ")*" + variable +
            "^2+(" + coefficients[1] + ")*" + variable + "+(" + coefficients[0] + ")");
        const auto expanded_difference = expand_expression(
            "(" + left_expanded.expression + ")-(" + right_expanded.expression + ")");
        if (!reconstructed.ok || !expanded_difference.ok ||
            reconstructed.expression != polynomial.expanded ||
            expanded_difference.expression != polynomial.expanded) {
            throw std::logic_error("Equation normalization failed verification");
        }

        std::vector<SolutionStep> steps;
        std::string current = input;
        record(steps, current, "NORMALIZE_EQUATION", polynomial.expanded + " = 0");

        EquationStatus status = EquationStatus::solved;
        std::vector<std::string> roots;
        std::string rule;
        if (a->is_zero()) {
            if (b->is_zero()) {
                status = c->is_zero() ? EquationStatus::all_real_numbers : EquationStatus::no_real_roots;
                rule = "CLASSIFY_CONSTANT";
            } else {
                const auto coefficient_term = expand_expression("(" + coefficients[1] + ")*" + variable);
                if (!coefficient_term.ok) {
                    throw std::logic_error("Linear coefficient normalization failed verification");
                }
                const auto opposite_constant = print_root(SymEngine::neg(c));
                const auto moved = expand_expression("(" + coefficient_term.expression + ")-(" +
                                                     opposite_constant + ")");
                if (!moved.ok || moved.expression != polynomial.expanded) {
                    throw std::logic_error("Linear equation rearrangement failed verification");
                }
                record(steps, current, "MOVE_CONSTANT_TERM", coefficient_term.expression + " = " + opposite_constant);
                const auto root = SymEngine::div(SymEngine::neg(c), b);
                roots.push_back(verify_root(root, a, b, c));
                rule = "SOLVE_LINEAR";
            }
        } else {
            rule = "QUADRATIC_FORMULA";
            const auto four = SymEngine::integer(4);
            const auto discriminant = b->mul(*b)->sub(*a->mul(*c)->mul(*four));
            if (discriminant->is_negative()) {
                status = EquationStatus::no_real_roots;
            } else {
                const auto center = SymEngine::div(SymEngine::neg(b), a->mul(*SymEngine::integer(2)));
                if (discriminant->is_zero()) {
                    roots.push_back(verify_root(center, a, b, c));
                } else {
                    // The two real roots are center +/- sqrt(D/(4*a^2)). The
                    // radius is strictly positive, so order and multiplicity
                    // follow from the discriminant regardless of a's sign.
                    const auto radius_squared = discriminant->div(*a->mul(*a)->mul(*four));
                    const auto radius = positive_square_root(radius_squared);
                    const auto lower = SymEngine::sub(center, radius);
                    const auto upper = SymEngine::add(center, radius);
                    if (SymEngine::eq(*lower, *upper)) {
                        throw std::logic_error("Distinct real roots unexpectedly coincide");
                    }
                    roots.push_back(verify_root(lower, a, b, c));
                    roots.push_back(verify_root(upper, a, b, c));
                }

                // Show the substituted discriminant before simplifying the
                // roots. A zero discriminant has just one formula branch.
                std::vector<std::string> formulas;
                const char lower_sign = a->is_negative() ? '+' : '-';
                formulas.push_back(quadratic_formula(coefficients, lower_sign));
                if (discriminant->is_positive()) {
                    formulas.push_back(quadratic_formula(coefficients, lower_sign == '+' ? '-' : '+'));
                }
                std::vector<Expression> formula_roots;
                for (const auto& formula : formulas) {
                    const auto parsed = SymEngine::parse(formula, true);
                    verify_substitution(parsed, a, b, c);
                    formula_roots.push_back(parsed);
                }
                if (formula_roots.size() == 2 && SymEngine::eq(*formula_roots[0], *formula_roots[1])) {
                    throw std::logic_error("Distinct quadratic formula branches unexpectedly coincide");
                }
                record(steps, current, "QUADRATIC_FORMULA", solution_set(variable, status, formulas));
                rule = "SIMPLIFY_ROOTS";
            }
        }

        record(steps, current, rule, solution_set(variable, status, roots));
        return {status, std::move(roots), {}, std::move(steps)};
    } catch (const std::exception& error) {
        return failure(error.what());
    }
}

} // namespace whales_union
