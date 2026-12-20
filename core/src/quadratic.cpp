#include <whales_union/detail/quadratic.hpp>
#include <whales_union/detail/normalize.hpp>
#include <whales_union/expand.hpp>

#include <symengine/add.h>
#include <symengine/constants.h>
#include <symengine/integer.h>
#include <symengine/parser.h>
#include <symengine/pow.h>
#include <symengine/rational.h>
#include <symengine/symbol.h>

#include <stdexcept>

namespace whales_union::detail {
namespace {

bool is_letter(char ch)
{
    return (ch >= 'A' && ch <= 'Z') || (ch >= 'a' && ch <= 'z');
}

} // namespace

QuadraticPolynomial extract_quadratic(const std::string& input, const std::string& variable)
{
    const auto expansion = expand_expression(input);
    if (!expansion.ok) {
        return {false, expansion.error, {}, {}};
    }

    try {
        const auto variable_tokens = normalize_expression_tokens(variable);
        if (variable_tokens.size() != 1 || variable_tokens.front() != variable ||
            !is_letter(variable.front())) {
            throw std::invalid_argument("Invalid variable identifier");
        }
        for (const auto& token : normalize_expression_tokens(input)) {
            if (is_letter(token.front()) && token != variable) {
                throw std::invalid_argument("Polynomial must contain only the specified variable");
            }
        }

        const auto symbol = SymEngine::symbol(variable);
        const auto expression = SymEngine::parse(expansion.expression, true, {{variable, symbol}});
        const auto square = SymEngine::pow(symbol, SymEngine::integer(2));
        const auto terms = SymEngine::is_a<SymEngine::Add>(*expression)
                               ? expression->get_args()
                               : SymEngine::vec_basic{expression};
        std::array<std::string, 3> coefficients{"0", "0", "0"};
        for (const auto& term : terms) {
            SymEngine::RCP<const SymEngine::Number> coefficient;
            SymEngine::RCP<const SymEngine::Basic> monomial;
            SymEngine::Add::as_coef_term(term, SymEngine::outArg(coefficient),
                                        SymEngine::outArg(monomial));
            std::size_t degree;
            if (SymEngine::eq(*monomial, *SymEngine::one)) {
                degree = 0;
            } else if (SymEngine::eq(*monomial, *symbol)) {
                degree = 1;
            } else if (SymEngine::eq(*monomial, *square)) {
                degree = 2;
            } else {
                throw std::invalid_argument("Polynomial degree greater than two is unsupported");
            }
            if (!SymEngine::is_a<SymEngine::Integer>(*coefficient) &&
                !SymEngine::is_a<SymEngine::Rational>(*coefficient)) {
                throw std::invalid_argument("Polynomial must have exact rational coefficients");
            }
            coefficients[degree] = coefficient->__str__();
        }
        return {true, {}, expansion.expression, coefficients};
    } catch (const std::exception& error) {
        return {false, error.what(), {}, {}};
    }
}

} // namespace whales_union::detail
