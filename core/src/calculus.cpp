#include <whales_union/calculus.hpp>
#include <whales_union/detail/calculus_ast.hpp>
#include <whales_union/detail/normalize.hpp>

#include <symengine/add.h>
#include <symengine/complex.h>
#include <symengine/constants.h>
#include <symengine/functions.h>
#include <symengine/infinity.h>
#include <symengine/integer.h>
#include <symengine/mul.h>
#include <symengine/nan.h>
#include <symengine/parser.h>
#include <symengine/pow.h>
#include <symengine/rational.h>
#include <symengine/symbol.h>

#include <boost/multiprecision/cpp_int.hpp>

#include <algorithm>
#include <array>
#include <optional>
#include <stdexcept>
#include <utility>

namespace whales_union {
namespace {

using Node = detail::CalculusNode;
using Kind = detail::CalculusNodeKind;
using Expr = SymEngine::RCP<const SymEngine::Basic>;
using Tokens = std::vector<std::string>;

const Tokens function_names{"sin", "cos", "tan", "exp", "log", "ln", "sqrt", "abs",
                            "asin", "acos", "atan", "arcsin", "arccos", "arctan"};

bool is_letter(char ch)
{
    return (ch >= 'A' && ch <= 'Z') || (ch >= 'a' && ch <= 'z');
}

bool is_function(const std::string& name)
{
    return std::find(function_names.begin(), function_names.end(), name) != function_names.end();
}

std::string canonical_function(std::string name)
{
    if (name == "ln") return "log";
    if (name == "arcsin" || name == "arccos" || name == "arctan") return "a" + name.substr(3);
    return name;
}

bool is_constant(const std::string& name)
{
    return name == "pi" || name == "E";
}

void validate_variable(const std::string& variable)
{
    const auto tokens = detail::normalize_expression_tokens(variable);
    if (tokens.size() != 1 || tokens.front() != variable || !is_letter(variable.front()) ||
        is_function(variable) || is_constant(variable)) {
        throw std::invalid_argument("Invalid or reserved calculus variable identifier");
    }
}

Node unary_node(Kind kind, std::string value, Node argument)
{
    Node result{kind, std::move(value), {}};
    result.children.push_back(std::move(argument));
    return result;
}

Node binary_node(Kind kind, std::string value, Node left, Node right)
{
    Node result{kind, std::move(value), {}};
    result.children.reserve(2);
    result.children.push_back(std::move(left));
    result.children.push_back(std::move(right));
    return result;
}

class Parser {
public:
    Parser(const Tokens& tokens, const std::string& variable) : tokens_(tokens), variable_(variable) {}

    Node parse()
    {
        auto result = sum();
        if (pos_ != tokens_.size()) {
            throw std::invalid_argument("Unexpected token in calculus expression");
        }
        return result;
    }

private:
    const Tokens& tokens_;
    const std::string& variable_;
    std::size_t pos_ = 0;

    bool take(const char* token)
    {
        if (pos_ < tokens_.size() && tokens_[pos_] == token) {
            ++pos_;
            return true;
        }
        return false;
    }

    void require(const char* token)
    {
        if (!take(token)) {
            throw std::invalid_argument(std::string("Expected '") + token + "'");
        }
    }

    Node sum()
    {
        auto left = product();
        while (pos_ < tokens_.size() && (tokens_[pos_] == "+" || tokens_[pos_] == "-")) {
            const auto op = tokens_[pos_++];
            left = binary_node(op == "+" ? Kind::add : Kind::subtract, op, std::move(left), product());
        }
        return left;
    }

    Node product()
    {
        auto left = unary();
        while (pos_ < tokens_.size() && (tokens_[pos_] == "*" || tokens_[pos_] == "/")) {
            const auto op = tokens_[pos_++];
            left = binary_node(op == "*" ? Kind::multiply : Kind::divide, op, std::move(left), unary());
        }
        return left;
    }

    Node unary()
    {
        if (take("+")) {
            return unary();
        }
        if (take("-")) {
            return unary_node(Kind::negate, "-", unary());
        }
        auto base = primary();
        if (take("^")) {
            return binary_node(Kind::power, "^", std::move(base), unary());
        }
        return base;
    }

    Node primary()
    {
        if (take("(")) {
            auto node = sum();
            require(")");
            return node;
        }
        if (pos_ == tokens_.size()) {
            throw std::invalid_argument("Missing operand in calculus expression");
        }
        auto token = tokens_[pos_++];
        if (token.front() >= '0' && token.front() <= '9') {
            return {Kind::number, std::move(token), {}};
        }
        if (token == variable_) {
            return {Kind::variable, std::move(token), {}};
        }
        if (is_constant(token)) {
            return {Kind::constant, std::move(token), {}};
        }
        if (is_function(token)) {
            require("(");
            auto argument = sum();
            require(")");
            return unary_node(Kind::function, canonical_function(std::move(token)), std::move(argument));
        }
        throw std::invalid_argument("Unsupported operand: " + token);
    }
};

Node parse_syntax(const std::string& input, const std::string& variable)
{
    validate_variable(variable);
    const auto tokens = detail::normalize_expression_tokens(input, function_names);
    return Parser(tokens, variable).parse();
}

int precedence(Kind kind)
{
    switch (kind) {
    case Kind::add: case Kind::subtract: return 1;
    case Kind::multiply: case Kind::divide: return 2;
    case Kind::negate: return 3;
    case Kind::power: return 4;
    default: return 5;
    }
}

std::string render(const Node& node, int parent_precedence = 0, bool parenthesize_equal = false)
{
    auto priority = precedence(node.kind);
    std::string output;
    switch (node.kind) {
    case Kind::number:
        output = node.value;
        if (output.find('/') != std::string::npos || (!output.empty() && output.front() == '-')) {
            priority = 1; // Constructed rational/negative number nodes are composite text.
        }
        break;
    case Kind::variable: case Kind::constant:
        output = node.value;
        break;
    case Kind::function:
        output = node.value + "(" + render(node.children.at(0)) + ")";
        break;
    case Kind::negate:
        output = "-" + render(node.children.at(0), priority, true);
        break;
    default: {
        const char* op = node.kind == Kind::add ? "+" : node.kind == Kind::subtract ? "-" :
                         node.kind == Kind::multiply ? "*" : node.kind == Kind::divide ? "/" : "^";
        const bool power = node.kind == Kind::power;
        output = render(node.children.at(0), priority, power) + op +
                 render(node.children.at(1), priority, !power);
        break;
    }
    }
    if (priority < parent_precedence || (priority == parent_precedence && parenthesize_equal)) {
        return "(" + output + ")";
    }
    return output;
}

bool exact_rational(const Expr& expression)
{
    return SymEngine::is_a<SymEngine::Integer>(*expression) ||
           SymEngine::is_a<SymEngine::Rational>(*expression);
}

bool has_variable(const Node& node)
{
    if (node.kind == Kind::variable) {
        return true;
    }
    return std::any_of(node.children.begin(), node.children.end(), has_variable);
}

void add_condition(std::vector<std::string>& conditions, const std::string& condition)
{
    if (std::find(conditions.begin(), conditions.end(), condition) == conditions.end()) {
        conditions.push_back(condition);
    }
}

// Exact bounds for the named real constants, combined using rational interval
// arithmetic. This also detects obvious constant domain errors such as 1-pi
// without basing a mathematical decision on a floating-point approximation.
using BoundRational = boost::multiprecision::cpp_rational;
struct Bounds { BoundRational lower; BoundRational upper; };

const Bounds pi_bounds{BoundRational("333/106"), BoundRational("355/113")};
const Bounds e_bounds{BoundRational("2718/1000"), BoundRational("2719/1000")};

Bounds negate_bounds(const Bounds& value)
{
    return {-value.upper, -value.lower};
}

Bounds add_bounds(const Bounds& left, const Bounds& right)
{
    return {left.lower + right.lower, left.upper + right.upper};
}

Bounds multiply_bounds(const Bounds& left, const Bounds& right)
{
    const std::array<BoundRational, 4> products{left.lower * right.lower, left.lower * right.upper,
                                                left.upper * right.lower, left.upper * right.upper};
    const auto limits = std::minmax_element(products.begin(), products.end());
    return {*limits.first, *limits.second};
}

bool excludes_zero(const Bounds& value)
{
    return value.lower > 0 || value.upper < 0;
}

Bounds reciprocal_bounds(const Bounds& value)
{
    return {1 / value.upper, 1 / value.lower};
}

Bounds absolute_bounds(const Bounds& value)
{
    if (value.lower >= 0) return value;
    if (value.upper <= 0) return negate_bounds(value);
    return {0, std::max(BoundRational(-value.lower), value.upper)};
}

using BoundInteger = boost::multiprecision::cpp_int;

BoundInteger floor_rational(const BoundRational& value)
{
    const auto num = boost::multiprecision::numerator(value);
    const auto den = boost::multiprecision::denominator(value);
    BoundInteger result = num / den;
    if (num < 0 && num % den != 0) --result;
    return result;
}

BoundRational rational_power(BoundRational base, unsigned exponent)
{
    BoundRational result = 1;
    while (exponent != 0) {
        if (exponent % 2 != 0) result *= base;
        exponent /= 2;
        if (exponent != 0) base *= base;
    }
    return result;
}

Bounds square_root_bounds(const BoundRational& value)
{
    const BoundInteger scale = 1000000;
    // Integer floor square root of a scaled rational enclosure. Both ends
    // are exact rationals, and perfect squares retain their exact endpoints.
    const BoundInteger scaled = boost::multiprecision::numerator(value) * scale * scale /
                                boost::multiprecision::denominator(value);
    const BoundInteger root = boost::multiprecision::sqrt(scaled);
    const BoundRational lower = BoundRational(root) / scale;
    const BoundRational upper = lower * lower == value ? lower : BoundRational(root + 1) / scale;
    return {std::max(lower, std::min(BoundRational(1), value)),
            std::min(upper, std::max(BoundRational(1), value))};
}

std::optional<Bounds> power_bounds(const Bounds& value, const BoundRational& exponent)
{
    if (exponent == 0) return Bounds{1, 1};
    const bool negative = exponent < 0;
    const BoundRational magnitude = negative ? -exponent : exponent;
    const bool integer = boost::multiprecision::denominator(magnitude) == 1;
    const BoundInteger ceiling = -floor_rational(-magnitude);
    // A range is optional when no subsequent domain check needs it. Avoid
    // constructing unbounded-size rational endpoints for enormous exponents.
    if (ceiling > 1024) return std::nullopt;
    const auto degree = ceiling.convert_to<unsigned>();
    Bounds result;
    if (integer) {
        if (degree % 2 == 0) {
            const auto absolute = absolute_bounds(value);
            result = {rational_power(absolute.lower, degree), rational_power(absolute.upper, degree)};
        } else {
            result = {rational_power(value.lower, degree), rational_power(value.upper, degree)};
        }
    } else if (magnitude == BoundRational("1/2")) {
        if (value.lower < 0) return std::nullopt;
        result = {square_root_bounds(value.lower).lower, square_root_bounds(value.upper).upper};
    } else {
        if (value.lower < 0) return std::nullopt;
        result = {std::min(BoundRational(1), rational_power(value.lower, degree)),
                  std::max(BoundRational(1), rational_power(value.upper, degree))};
    }
    if (negative) {
        if (!excludes_zero(result)) return std::nullopt;
        result = reciprocal_bounds(result);
    }
    return result;
}

std::optional<Bounds> exponential_bounds(const Bounds& argument)
{
    const BoundInteger magnitude = -floor_rational(-std::max(
        BoundRational(boost::multiprecision::abs(argument.lower)),
        BoundRational(boost::multiprecision::abs(argument.upper))));
    if (magnitude > 1024) return std::nullopt;
    const auto bound = rational_power(3, magnitude.convert_to<unsigned>());
    return Bounds{1 / bound, bound};
}

std::optional<Bounds> logarithm_bounds(const Bounds& argument)
{
    if (argument.lower <= 0) return std::nullopt;
    // For t>0, 1-1/t <= log(t) <= t-1.
    return Bounds{1 - 1 / argument.lower, argument.upper - 1};
}

Bounds sine_bounds(const Bounds& angle)
{
    const BoundRational midpoint = (angle.lower + angle.upper) / (pi_bounds.lower + pi_bounds.upper);
    const BoundInteger lobe = floor_rational(midpoint);
    const Bounds left = multiply_bounds({BoundRational(lobe), BoundRational(lobe)}, pi_bounds);
    const BoundRational next = BoundRational(lobe + 1);
    const Bounds right = multiply_bounds({next, next}, pi_bounds);
    if (angle.lower > left.upper && angle.upper < right.lower) {
        const auto distance = std::min(BoundRational(angle.lower - left.upper),
                                       BoundRational(right.lower - angle.upper));
        // Concavity of sin on [0, pi/2] gives a positive rational lower bound
        // from the distance to the two zeros of the lobe.
        const BoundRational magnitude = 2 * distance / pi_bounds.upper;
        return lobe % 2 == 0 ? Bounds{magnitude, 1} : Bounds{-1, -magnitude};
    }
    return {-1, 1};
}

Bounds cosine_bounds(const Bounds& angle)
{
    return sine_bounds(add_bounds(angle, {pi_bounds.lower / 2, pi_bounds.upper / 2}));
}

std::optional<Bounds> constant_bounds(const Expr& expression)
{
    using namespace SymEngine;
    if (exact_rational(expression)) {
        const BoundRational value(expression->__str__());
        return Bounds{value, value};
    }
    if (eq(*expression, *pi)) return pi_bounds;
    if (eq(*expression, *E)) return e_bounds;
    if (is_a<Pow>(*expression)) {
        const auto& power = down_cast<const Pow&>(*expression);
        if (eq(*power.get_base(), *E)) {
            const auto exponent = constant_bounds(power.get_exp());
            return exponent ? exponential_bounds(*exponent) : std::nullopt;
        }
        const auto base = constant_bounds(power.get_base());
        if (base && exact_rational(power.get_exp())) {
            return power_bounds(*base, BoundRational(power.get_exp()->__str__()));
        }
        return std::nullopt;
    }
    if (is_a<ASin>(*expression) || is_a<ATan>(*expression)) {
        return Bounds{-pi_bounds.upper / 2, pi_bounds.upper / 2};
    }
    if (is_a<ACos>(*expression)) return Bounds{0, pi_bounds.upper};
    if (is_a<Sin>(*expression) || is_a<Cos>(*expression) || is_a<Tan>(*expression) ||
        is_a<Log>(*expression) || is_a<Abs>(*expression)) {
        const auto argument = constant_bounds(expression->get_args().at(0));
        if (!argument) return std::nullopt;
        if (is_a<Sin>(*expression)) return sine_bounds(*argument);
        if (is_a<Cos>(*expression)) return cosine_bounds(*argument);
        if (is_a<Tan>(*expression)) {
            const auto cosine = cosine_bounds(*argument);
            if (!excludes_zero(cosine)) return std::nullopt;
            return multiply_bounds(sine_bounds(*argument), reciprocal_bounds(cosine));
        }
        if (is_a<Abs>(*expression)) return absolute_bounds(*argument);
        return logarithm_bounds(*argument);
    }
    const bool addition = is_a<Add>(*expression);
    if (!addition && !is_a<Mul>(*expression)) return std::nullopt;

    Bounds result{addition ? 0 : 1, addition ? 0 : 1};
    for (const auto& arg : expression->get_args()) {
        const auto part = constant_bounds(arg);
        if (!part) return std::nullopt;
        result = addition ? add_bounds(result, *part) : multiply_bounds(result, *part);
    }
    return result;
}

bool positive_exponential(const Expr& expression)
{
    using namespace SymEngine;
    return is_a<Pow>(*expression) && eq(*down_cast<const Pow&>(*expression).get_base(), *E);
}

void require_domain(const Expr& expression, const std::string& source, bool positive,
                    std::vector<std::string>& conditions, bool resolve = false, bool allow_zero = false)
{
    if (positive_exponential(expression)) return;
    const bool zero = SymEngine::eq(*expression, *SymEngine::zero);
    if (allow_zero && zero) return;
    const auto fact = positive ? (allow_zero ? SymEngine::is_nonnegative(*expression)
                                              : SymEngine::is_positive(*expression))
                               : SymEngine::is_nonzero(*expression);
    if (SymEngine::is_true(fact)) return;
    const auto bounds = constant_bounds(expression);
    const bool impossible = bounds && (positive ? (allow_zero ? bounds->upper < 0 : bounds->upper <= 0)
                                                : bounds->lower == 0 && bounds->upper == 0);
    const bool proven = bounds && (positive ? (allow_zero ? bounds->lower >= 0 : bounds->lower > 0)
                                            : excludes_zero(*bounds));
    const auto condition = source + (positive ? (allow_zero ? " >= 0" : " > 0") : " != 0");
    if (SymEngine::is_false(fact) || impossible || (zero && !allow_zero)) {
        throw std::domain_error("Invalid real domain: " + condition);
    }
    if (!proven) {
        if (resolve) throw std::domain_error("Cannot prove exact point domain: " + condition);
        add_condition(conditions, condition);
    }
}

void reject_nonfinite(const Expr& expression)
{
    if (SymEngine::is_a<SymEngine::Infty>(*expression) || SymEngine::is_a<SymEngine::NaN>(*expression)) {
        throw std::domain_error("Expression contains an undefined or infinite value");
    }
    if (SymEngine::is_a_Complex(*expression)) {
        throw std::domain_error("Expression contains a nonreal value");
    }
    for (const auto& argument : expression->get_args()) {
        reject_nonfinite(argument);
    }
}

// Builds the exact CAS expression after checking the original operands, so
// simplification cannot erase a domain restriction. On the real domain u!=0,
// log(abs(u)) = log(u^2)/2, which SymEngine differentiates without Abs derivatives.
Expr evaluate(const Node& node, std::vector<std::string>& conditions, bool rewrite_log_abs,
              bool point = false, const Expr* at = nullptr)
{
    using namespace SymEngine;
    if (node.kind == Kind::number) {
        // Strip leading zeroes to keep decimal integer semantics on every backend.
        const auto first = node.value.find_first_not_of('0');
        return SymEngine::parse(first == std::string::npos ? "0" : node.value.substr(first));
    }
    if (node.kind == Kind::variable) {
        if (at) return *at;
        return symbol(node.value);
    }
    if (node.kind == Kind::constant) {
        return node.value == "pi" ? pi : E;
    }
    const auto& left_node = node.children.at(0);
    if (node.kind == Kind::function && node.value == "log" &&
        left_node.kind == Kind::function && left_node.value == "abs") {
        const auto& argument = left_node.children.at(0);
        const auto value = evaluate(argument, conditions, rewrite_log_abs, point, at);
        require_domain(value, render(argument), false, conditions, point);
        return rewrite_log_abs ? div(log(pow(value, integer(2))), integer(2)) : log(abs(value));
    }
    if (node.kind == Kind::function && node.value == "abs") {
        throw std::invalid_argument("abs is supported only as the argument of log");
    }
    const auto left = evaluate(left_node, conditions, rewrite_log_abs, point, at);
    if (node.kind == Kind::negate) {
        return neg(left);
    }
    if (node.kind == Kind::function) {
        if (node.value == "sin") return sin(left);
        if (node.value == "cos") return cos(left);
        if (node.value == "atan") return atan(left);
        if (node.value == "asin" || node.value == "acos") {
            const auto radicand = sub(one, pow(left, integer(2)));
            const auto bounds = constant_bounds(left);
            if (bounds && (bounds->lower > 1 || bounds->upper < -1)) {
                throw std::domain_error("Inverse trigonometric argument outside [-1, 1]");
            }
            const bool constant_argument = point || !has_variable(left_node);
            const bool enclosed = bounds && bounds->lower >= -1 && bounds->upper <= 1;
            if (!eq(*left, *one) && !eq(*left, *minus_one) && !(constant_argument && enclosed)) {
                require_domain(radicand, "1-(" + render(left_node) + ")^2", true, conditions,
                               constant_argument, constant_argument);
            }
            return node.value == "asin" ? asin(left) : acos(left);
        }
        if (node.value == "exp") {
            if (left_node.kind == Kind::function && left_node.value == "log" &&
                !(left_node.children.at(0).kind == Kind::function && left_node.children.at(0).value == "abs")) {
                return evaluate(left_node.children.at(0), conditions, rewrite_log_abs, point, at);
            }
            return exp(left);
        }
        if (node.value == "tan") {
            require_domain(cos(left), "cos(" + render(left_node) + ")", false, conditions, point);
            return tan(left);
        }
        require_domain(left, render(left_node), true, conditions, point, point && node.value == "sqrt");
        if (node.value == "log" && positive_exponential(left)) {
            return down_cast<const Pow&>(*left).get_exp();
        }
        return node.value == "log" ? log(left) : sqrt(left);
    }
    const auto& right_node = node.children.at(1);
    const auto right = evaluate(right_node, conditions, rewrite_log_abs, point, at);
    switch (node.kind) {
    case Kind::add: return add(left, right);
    case Kind::subtract: return sub(left, right);
    case Kind::multiply: return mul(left, right);
    case Kind::divide:
        require_domain(right, render(right_node), false, conditions, point);
        return div(left, right);
    case Kind::power:
        if (has_variable(right_node) || !exact_rational(right)) {
            throw std::invalid_argument("Power exponent must be an exact rational constant");
        }
        if (is_a<Rational>(*right)) {
            const bool finite_at_zero = point && down_cast<const Rational&>(*right).is_positive();
            require_domain(left, render(left_node), true, conditions, point, finite_at_zero);
        } else if (down_cast<const Integer&>(*right).is_negative()) {
            require_domain(left, render(left_node), false, conditions, point);
        } else if (eq(*right, *zero) && eq(*left, *zero)) {
            throw std::domain_error("Zero to the power of zero is unsupported");
        }
        return pow(left, right);
    default: throw std::logic_error("Unexpected calculus AST operation");
    }
}

// Convert CAS reciprocal trigonometric functions back into the supported
// grammar. The same substitution also provides a rational trig form for
// exact equivalence checks.
void collect_trig(const Expr& expression, SymEngine::map_basic_basic& replacements, bool include_tan)
{
    using namespace SymEngine;
    const auto args = expression->get_args();
    if (is_a<Cot>(*expression)) replacements[expression] = div(cos(args[0]), sin(args[0]));
    if (is_a<Sec>(*expression)) replacements[expression] = div(one, cos(args[0]));
    if (is_a<Csc>(*expression)) replacements[expression] = div(one, sin(args[0]));
    if (include_tan && is_a<Tan>(*expression)) replacements[expression] = div(sin(args[0]), cos(args[0]));
    for (const auto& arg : args) collect_trig(arg, replacements, include_tan);
}

Expr rewrite_trig(const Expr& expression, bool include_tan)
{
    SymEngine::map_basic_basic replacements;
    collect_trig(expression, replacements, include_tan);
    return expression->xreplace(replacements);
}

std::string print_expression(const Expr& expression)
{
    auto result = rewrite_trig(expression, false)->__str__();
    for (auto pos = result.find("**"); pos != std::string::npos; pos = result.find("**", pos + 1)) {
        result.replace(pos, 2, "^");
    }
    return result;
}

void collect_pythagorean(const Expr& expression, SymEngine::map_basic_basic& replacements)
{
    using namespace SymEngine;
    if (is_a<Pow>(*expression)) {
        const auto& power = down_cast<const Pow&>(*expression);
        const bool square = eq(*power.get_exp(), *integer(2));
        const bool cube = eq(*power.get_exp(), *integer(3));
        if (is_a<Sin>(*power.get_base()) && (square || cube)) {
            const auto& sine = down_cast<const Sin&>(*power.get_base());
            const auto identity = sub(one, pow(cos(sine.get_arg()), integer(2)));
            replacements[expression] = square ? identity : mul(power.get_base(), identity);
        }
    }
    for (const auto& child : expression->get_args()) collect_pythagorean(child, replacements);
}

bool exact_equivalence(const Expr& left, const Expr& right)
{
    using namespace SymEngine;
    auto difference = sub(left, right);
    if (eq(*difference, *zero)) return true;
    difference = rewrite_trig(difference, true);
    Expr numerator, denominator;
    as_numer_denom(difference, outArg(numerator), outArg(denominator));
    numerator = expand(numerator);
    if (eq(*numerator, *zero)) return true;
    map_basic_basic replacements;
    collect_pythagorean(numerator, replacements);
    return eq(*expand(numerator->xreplace(replacements)), *zero);
}

Expr semantic_expression(const detail::CalculusParseResult& parsed)
{
    std::vector<std::string> ignored;
    return evaluate(parsed.root, ignored, true);
}

Expr evaluate_point(const Node& node, const Expr* at = nullptr)
{
    std::vector<std::string> conditions;
    const auto expression = evaluate(node, conditions, false, true, at);
    reject_nonfinite(expression);
    if (!conditions.empty()) throw std::domain_error("Unresolved exact point domain");
    return expression;
}

Expr constant_value(const Node& node)
{
    if (has_variable(node)) throw std::invalid_argument("Interval bounds and evaluation points must be constants");
    return evaluate_point(node);
}

std::string constant_text(const Expr& expression, const std::string& variable)
{
    const auto text = print_expression(expression);
    constant_value(parse_syntax(text, variable));
    return text;
}

[[noreturn]] void unproved_interval(const std::string& reason)
{
    throw std::domain_error("Cannot prove continuity on the closed interval: " + reason);
}

// The optional range is only needed by enclosing restricted operations. A
// continuous function or sum can have an unknown range without being rejected.
// Every domain check is made on the unsimplified AST, independently of CAS
// cancellation (for example x/x still has its original denominator).
std::optional<Bounds> prove_range(const Node& node, const Bounds& variable_range)
{
    if (!has_variable(node)) return constant_bounds(constant_value(node));
    if (node.kind == Kind::variable) return variable_range;

    const auto& left_node = node.children.at(0);
    if (node.kind == Kind::function && node.value == "log" &&
        left_node.kind == Kind::function && left_node.value == "abs") {
        const auto argument = prove_range(left_node.children.at(0), variable_range);
        if (!argument || !excludes_zero(*argument)) unproved_interval("log(abs(...)) argument may reach zero");
        return logarithm_bounds(absolute_bounds(*argument));
    }
    if (node.kind == Kind::function && node.value == "abs") {
        throw std::invalid_argument("abs is supported only as the argument of log");
    }
    const auto left = prove_range(left_node, variable_range);
    if (node.kind == Kind::negate) return left ? std::optional<Bounds>(negate_bounds(*left)) : std::nullopt;
    if (node.kind == Kind::function) {
        if (node.value == "sin") return left ? sine_bounds(*left) : Bounds{-1, 1};
        if (node.value == "cos") return left ? cosine_bounds(*left) : Bounds{-1, 1};
        if (node.value == "exp") return left ? exponential_bounds(*left) : std::nullopt;
        if (node.value == "atan") return Bounds{-pi_bounds.upper / 2, pi_bounds.upper / 2};
        if (node.value == "tan") {
            if (!left) unproved_interval("tan argument range is unknown");
            const auto cosine = cosine_bounds(*left);
            if (!excludes_zero(cosine)) unproved_interval("tan may encounter a pole");
            return multiply_bounds(sine_bounds(*left), reciprocal_bounds(cosine));
        }
        if (node.value == "asin" || node.value == "acos") {
            if (!left || left->lower < -1 || left->upper > 1) {
                unproved_interval("inverse trigonometric argument may leave [-1, 1]");
            }
            return node.value == "asin" ? Bounds{-pi_bounds.upper / 2, pi_bounds.upper / 2}
                                        : Bounds{0, pi_bounds.upper};
        }
        if (node.value == "log") {
            if (!left || left->lower <= 0) unproved_interval("log argument may be nonpositive");
            return logarithm_bounds(*left);
        }
        if (!left || left->lower < 0) unproved_interval("sqrt argument may be negative");
        return power_bounds(*left, BoundRational("1/2"));
    }

    const auto& right_node = node.children.at(1);
    if (node.kind == Kind::power) {
        if (has_variable(right_node)) throw std::invalid_argument("Power exponent must be an exact rational constant");
        const auto exponent_value = constant_value(right_node);
        if (!exact_rational(exponent_value)) throw std::invalid_argument("Power exponent must be an exact rational constant");
        const BoundRational exponent(exponent_value->__str__());
        const bool integer = boost::multiprecision::denominator(exponent) == 1;
        if (!integer && (!left || (exponent < 0 ? left->lower <= 0 : left->lower < 0))) {
            unproved_interval("fractional power base may leave its real domain");
        }
        if (integer && exponent <= 0 && (!left || !excludes_zero(*left))) {
            unproved_interval("nonpositive integer power base may reach zero");
        }
        return left ? power_bounds(*left, exponent) : std::nullopt;
    }
    const auto right = prove_range(right_node, variable_range);
    if (node.kind == Kind::divide && (!right || !excludes_zero(*right))) {
        unproved_interval("denominator may reach or cross zero");
    }
    if (!left || !right) return std::nullopt;
    switch (node.kind) {
    case Kind::add: return add_bounds(*left, *right);
    case Kind::subtract: return add_bounds(*left, negate_bounds(*right));
    case Kind::multiply:
        if (render(left_node) == render(right_node)) return power_bounds(*left, 2);
        return multiply_bounds(*left, *right);
    case Kind::divide: return multiply_bounds(*left, reciprocal_bounds(*right));
    default: throw std::logic_error("Unexpected interval AST operation");
    }
}

std::optional<int> compare_constants(const Expr& left, const Expr& right)
{
    const auto difference = SymEngine::sub(left, right);
    if (SymEngine::eq(*difference, *SymEngine::zero)) return 0;
    if (SymEngine::is_true(SymEngine::is_positive(*difference))) return 1;
    if (SymEngine::is_true(SymEngine::is_negative(*difference))) return -1;
    const auto bounds = constant_bounds(difference);
    if (bounds && bounds->lower > 0) return 1;
    if (bounds && bounds->upper < 0) return -1;
    if (exact_equivalence(left, right)) return 0;
    return std::nullopt;
}

} // namespace

std::string detail::render_calculus(const CalculusNode& node)
{
    return render(node);
}

detail::CalculusParseResult detail::parse_calculus_expression(const std::string& input,
                                                             const std::string& variable)
{
    try {
        auto root = parse_syntax(input, variable);
        std::vector<std::string> conditions;
        reject_nonfinite(evaluate(root, conditions, false));
        return {true, std::move(root), {}, std::move(conditions)};
    } catch (const std::exception& error) {
        return {false, {}, error.what(), {}};
    }
}

CalculusExpressionResult normalize_calculus_expression(const std::string& input, const std::string& variable)
{
    const auto parsed = detail::parse_calculus_expression(input, variable);
    if (!parsed.ok) return {false, {}, parsed.error, {}};
    try {
        auto conditions = parsed.conditions;
        const auto expression = evaluate(parsed.root, conditions, false);
        const auto output = print_expression(expression);
        const auto reparsed = detail::parse_calculus_expression(output, variable);
        if (!reparsed.ok) throw std::logic_error("Normalized expression cannot be reparsed: " + reparsed.error);
        return {true, output, {}, std::move(conditions)};
    } catch (const std::exception& error) {
        return {false, {}, error.what(), {}};
    }
}

CalculusExpressionResult differentiate_expression(const std::string& input, const std::string& variable)
{
    const auto parsed = detail::parse_calculus_expression(input, variable);
    if (!parsed.ok) return {false, {}, parsed.error, {}};
    try {
        const auto derivative = semantic_expression(parsed)->diff(SymEngine::symbol(variable));
        reject_nonfinite(derivative);
        const auto output = print_expression(derivative);
        const auto reparsed = detail::parse_calculus_expression(output, variable);
        if (!reparsed.ok) throw std::logic_error("Derivative cannot be reparsed: " + reparsed.error);
        return {true, output, {}, parsed.conditions};
    } catch (const std::exception& error) {
        return {false, {}, error.what(), {}};
    }
}

bool equivalent_calculus_expressions(const std::string& left, const std::string& right, const std::string& variable)
{
    try {
        const auto first = detail::parse_calculus_expression(left, variable);
        const auto second = detail::parse_calculus_expression(right, variable);
        return first.ok && second.ok && exact_equivalence(semantic_expression(first), semantic_expression(second));
    } catch (const std::exception&) {
        return false;
    }
}

bool verify_antiderivative(const std::string& integrand, const std::string& primitive, const std::string& variable)
{
    try {
        const auto expected = detail::parse_calculus_expression(integrand, variable);
        const auto candidate = detail::parse_calculus_expression(primitive, variable);
        return expected.ok && candidate.ok && exact_equivalence(semantic_expression(expected),
            semantic_expression(candidate)->diff(SymEngine::symbol(variable)));
    } catch (const std::exception&) {
        return false;
    }
}

CalculusIntervalResult validate_calculus_interval(const std::string& input, const std::string& lower,
                                                   const std::string& upper, const std::string& variable)
{
    try {
        const auto root = parse_syntax(input, variable);
        const auto first = constant_value(parse_syntax(lower, variable));
        const auto second = constant_value(parse_syntax(upper, variable));
        const auto order = compare_constants(first, second);
        if (!order) throw std::domain_error("Cannot prove exact ordering of interval bounds");
        if (*order == 0) {
            // An equal-bound interval is a single point. Check it without
            // throwing away exact cancellation between endpoint constants.
            evaluate_point(root, &first);
        } else {
            const auto start = constant_bounds(*order < 0 ? first : second);
            const auto end = constant_bounds(*order < 0 ? second : first);
            if (!start || !end) throw std::domain_error("Cannot prove finite exact interval bound enclosures");
            prove_range(root, {start->lower, end->upper});
        }
        return {true, {}, constant_text(first, variable), constant_text(second, variable)};
    } catch (const std::exception& error) {
        return {false, error.what(), {}, {}};
    }
}

CalculusExpressionResult evaluate_calculus_expression_at(const std::string& input, const std::string& value,
                                                          const std::string& variable)
{
    try {
        const auto root = parse_syntax(input, variable);
        const auto point = constant_value(parse_syntax(value, variable));
        const auto expression = evaluate_point(root, &point);
        // Point evaluation uses closed real domains and must round-trip through
        // that same exact grammar, without retaining the chosen variable.
        return {true, constant_text(expression, variable), {}, {}};
    } catch (const std::exception& error) {
        return {false, {}, error.what(), {}};
    }
}

} // namespace whales_union
