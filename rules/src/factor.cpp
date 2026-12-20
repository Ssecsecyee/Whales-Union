#include <whales_union/factor.hpp>
#include <whales_union/detail/quadratic.hpp>
#include <whales_union/expand.hpp>

#include <boost/multiprecision/cpp_int.hpp>

#include <array>
#include <cctype>
#include <stdexcept>
#include <utility>

namespace whales_union {
namespace {

using Integer = boost::multiprecision::cpp_int;
using Rational = boost::multiprecision::cpp_rational;
using Coefficients = std::array<Integer, 3>;

Integer gcd(Integer a, Integer b)
{
    a = boost::multiprecision::abs(a);
    b = boost::multiprecision::abs(b);
    while (b != 0) {
        Integer remainder = a % b;
        a = b;
        b = remainder;
    }
    return a;
}

std::string variable_power(const std::string& variable, unsigned degree)
{
    if (degree == 0) {
        return "1";
    }
    return degree == 1 ? variable : variable + "^" + std::to_string(degree);
}

std::string polynomial_text(const Coefficients& coefficients, const std::string& variable)
{
    std::string result;
    for (unsigned degree = 3; degree > 0;) {
        --degree;
        const auto& coefficient = coefficients[degree];
        if (coefficient == 0) {
            continue;
        }
        if (coefficient < 0) {
            result += '-';
        } else if (!result.empty()) {
            result += '+';
        }
        const Integer magnitude = boost::multiprecision::abs(coefficient);
        if (degree == 0 || magnitude != 1) {
            result += magnitude.str();
            if (degree != 0) {
                result += '*';
            }
        }
        if (degree != 0) {
            result += variable_power(variable, degree);
        }
    }
    return result.empty() ? "0" : result;
}

std::string multiply(const std::string& left, const std::string& right)
{
    if (left == "1") {
        return right;
    }
    if (right == "1") {
        return left;
    }
    if (left == "-1") {
        return "-" + right;
    }
    return left + "*" + right;
}

std::string linear_factor(const Integer& root_numerator, const Integer& root_denominator,
                          const std::string& variable)
{
    const auto divisor = gcd(root_numerator, root_denominator);
    const Coefficients factor{-root_numerator / divisor, root_denominator / divisor, 0};
    return "(" + polynomial_text(factor, variable) + ")";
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

void emit_step(std::vector<SolutionStep>& steps, std::string& current,
               const char* rule_id, const std::string& next, const std::string& expected)
{
    if (compact(current) == compact(next)) {
        return;
    }
    const auto before = expand_expression(current);
    const auto after = expand_expression(next);
    if (!before.ok || !after.ok || before.expression != expected || after.expression != expected) {
        throw std::logic_error("Factorization step failed equivalence verification");
    }
    steps.push_back({rule_id, current, next});
    current = next;
}

} // namespace

CollectResult factor_polynomial(const std::string& input, const std::string& variable)
{
    const auto polynomial = detail::extract_quadratic(input, variable);
    if (!polynomial.ok) {
        return {false, {}, polynomial.error, {}};
    }

    try {
        std::vector<SolutionStep> steps;
        std::string current = input;
        emit_step(steps, current, "NORMALIZE_POLYNOMIAL", polynomial.expanded, polynomial.expanded);

        const std::array<Rational, 3> rational_coefficients{
            Rational(polynomial.coefficients[0]), Rational(polynomial.coefficients[1]),
            Rational(polynomial.coefficients[2])};
        if (rational_coefficients[1] == 0 && rational_coefficients[2] == 0) {
            return {true, polynomial.expanded, {}, std::move(steps)};
        }

        // Clear denominators, then extract the signed integer content. The
        // remaining polynomial has primitive integer coefficients and positive
        // leading coefficient, so its rational roots yield primitive factors.
        Integer denominator = 1;
        for (const auto& coefficient : rational_coefficients) {
            const auto part = boost::multiprecision::denominator(coefficient);
            denominator = denominator / gcd(denominator, part) * part;
        }
        Coefficients primitive;
        Integer content = 0;
        for (std::size_t i = 0; i < primitive.size(); ++i) {
            const auto& coefficient = rational_coefficients[i];
            primitive[i] = boost::multiprecision::numerator(coefficient) *
                           (denominator / boost::multiprecision::denominator(coefficient));
            content = gcd(content, primitive[i]);
        }
        const unsigned degree = primitive[2] == 0 ? 1 : 2;
        if (primitive[degree] < 0) {
            content = -content;
        }
        for (auto& coefficient : primitive) {
            coefficient /= content;
        }
        const Rational common_coefficient = Rational(content) / denominator;

        unsigned common_degree = 0;
        while (primitive[common_degree] == 0) {
            ++common_degree;
        }
        Coefficients remainder{0, 0, 0};
        for (unsigned i = common_degree; i <= degree; ++i) {
            remainder[i - common_degree] = primitive[i];
        }
        const auto prefix = multiply(common_coefficient.str(), variable_power(variable, common_degree));

        if (prefix != "1") {
            auto inner = polynomial_text(remainder, variable);
            if (degree > common_degree) {
                inner = "(" + inner + ")";
            }
            emit_step(steps, current, "FACTOR_COMMON", multiply(prefix, inner), polynomial.expanded);
        }

        if (degree == 2 && common_degree == 0) {
            const auto& c = primitive[0];
            const auto& b = primitive[1];
            const auto& a = primitive[2];
            const Integer discriminant = b * b - 4 * a * c;
            if (discriminant >= 0) {
                const Integer square_root = boost::multiprecision::sqrt(discriminant);
                if (square_root * square_root == discriminant) {
                    const Integer root_denominator = 2 * a;
                    const auto first = linear_factor(-b + square_root, root_denominator, variable);
                    const auto second = linear_factor(-b - square_root, root_denominator, variable);
                    const auto factors = first == second ? first + "^2" : multiply(first, second);
                    emit_step(steps, current, "FACTOR_QUADRATIC", multiply(prefix, factors), polynomial.expanded);
                }
            }
        }

        // Every emitted transition has been verified against the same exact
        // D1 polynomial. Keep a normalized result even when no rule changes it.
        const auto verified = expand_expression(current);
        if (!verified.ok || verified.expression != polynomial.expanded) {
            throw std::logic_error("Factorization result failed equivalence verification");
        }
        const auto result = steps.empty() ? polynomial.expanded : current;
        return {true, result, {}, std::move(steps)};
    } catch (const std::exception& error) {
        return {false, {}, error.what(), {}};
    }
}

} // namespace whales_union
