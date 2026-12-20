#include <whales_union/calculus.hpp>
#include <whales_union/detail/calculus_ast.hpp>
#include <whales_union/detail/normalize.hpp>

#include <symengine/add.h>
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

std::optional<Bounds> constant_bounds(const Expr& expression)
{
    using namespace SymEngine;
    if (exact_rational(expression)) {
        const BoundRational value(expression->__str__());
        return Bounds{value, value};
    }
    if (eq(*expression, *pi)) return Bounds{3, 4};
    if (eq(*expression, *E)) return Bounds{2, 3};
    const bool addition = is_a<Add>(*expression);
    if (!addition && !is_a<Mul>(*expression)) return std::nullopt;

    Bounds result{addition ? 0 : 1, addition ? 0 : 1};
    for (const auto& arg : expression->get_args()) {
        const auto part = constant_bounds(arg);
        if (!part) return std::nullopt;
        if (addition) {
            result.lower += part->lower;
            result.upper += part->upper;
        } else {
            const std::array<BoundRational, 4> products{result.lower * part->lower, result.lower * part->upper,
                                                        result.upper * part->lower, result.upper * part->upper};
            const auto limits = std::minmax_element(products.begin(), products.end());
            result = {*limits.first, *limits.second};
        }
    }
    return result;
}

bool positive_exponential(const Expr& expression)
{
    using namespace SymEngine;
    return is_a<Pow>(*expression) && eq(*down_cast<const Pow&>(*expression).get_base(), *E);
}

void require_domain(const Expr& expression, const std::string& source, bool positive,
                    std::vector<std::string>& conditions)
{
    if (positive_exponential(expression)) return;
    const auto fact = positive ? SymEngine::is_positive(*expression) : SymEngine::is_nonzero(*expression);
    if (SymEngine::is_true(fact)) return;
    const auto bounds = constant_bounds(expression);
    const bool impossible = bounds && (positive ? bounds->upper <= 0 : bounds->lower == 0 && bounds->upper == 0);
    const bool proven = bounds && (positive ? bounds->lower > 0 : bounds->lower > 0 || bounds->upper < 0);
    if (SymEngine::is_false(fact) || impossible || SymEngine::eq(*expression, *SymEngine::zero)) {
        throw std::domain_error("Invalid real domain: " + source + (positive ? " > 0" : " != 0"));
    }
    if (!proven) {
        add_condition(conditions, source + (positive ? " > 0" : " != 0"));
    }
}

void reject_nonfinite(const Expr& expression)
{
    if (SymEngine::is_a<SymEngine::Infty>(*expression) || SymEngine::is_a<SymEngine::NaN>(*expression)) {
        throw std::domain_error("Expression contains an undefined or infinite value");
    }
    for (const auto& argument : expression->get_args()) {
        reject_nonfinite(argument);
    }
}

// Builds the exact CAS expression after checking the original operands, so
// simplification cannot erase a domain restriction. On the real domain u!=0,
// log(abs(u)) = log(u^2)/2, which SymEngine differentiates without Abs derivatives.
Expr evaluate(const Node& node, std::vector<std::string>& conditions, bool rewrite_log_abs)
{
    using namespace SymEngine;
    if (node.kind == Kind::number) {
        // Strip leading zeroes to keep decimal integer semantics on every backend.
        const auto first = node.value.find_first_not_of('0');
        return SymEngine::parse(first == std::string::npos ? "0" : node.value.substr(first));
    }
    if (node.kind == Kind::variable) {
        return symbol(node.value);
    }
    if (node.kind == Kind::constant) {
        return node.value == "pi" ? pi : E;
    }
    const auto& left_node = node.children.at(0);
    if (node.kind == Kind::function && node.value == "log" &&
        left_node.kind == Kind::function && left_node.value == "abs") {
        const auto& argument = left_node.children.at(0);
        const auto value = evaluate(argument, conditions, rewrite_log_abs);
        require_domain(value, render(argument), false, conditions);
        return rewrite_log_abs ? div(log(pow(value, integer(2))), integer(2)) : log(abs(value));
    }
    if (node.kind == Kind::function && node.value == "abs") {
        throw std::invalid_argument("abs is supported only as the argument of log");
    }
    const auto left = evaluate(left_node, conditions, rewrite_log_abs);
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
            if (!eq(*left, *one) && !eq(*left, *minus_one)) {
                require_domain(radicand, "1-(" + render(left_node) + ")^2", true, conditions);
            }
            return node.value == "asin" ? asin(left) : acos(left);
        }
        if (node.value == "exp") {
            if (left_node.kind == Kind::function && left_node.value == "log" &&
                !(left_node.children.at(0).kind == Kind::function && left_node.children.at(0).value == "abs")) {
                return evaluate(left_node.children.at(0), conditions, rewrite_log_abs);
            }
            return exp(left);
        }
        if (node.value == "tan") {
            require_domain(cos(left), "cos(" + render(left_node) + ")", false, conditions);
            return tan(left);
        }
        require_domain(left, render(left_node), true, conditions);
        if (node.value == "log" && positive_exponential(left)) {
            return down_cast<const Pow&>(*left).get_exp();
        }
        return node.value == "log" ? log(left) : sqrt(left);
    }
    const auto& right_node = node.children.at(1);
    const auto right = evaluate(right_node, conditions, rewrite_log_abs);
    switch (node.kind) {
    case Kind::add: return add(left, right);
    case Kind::subtract: return sub(left, right);
    case Kind::multiply: return mul(left, right);
    case Kind::divide:
        require_domain(right, render(right_node), false, conditions);
        return div(left, right);
    case Kind::power:
        if (has_variable(right_node) || !exact_rational(right)) {
            throw std::invalid_argument("Power exponent must be an exact rational constant");
        }
        if (is_a<Rational>(*right)) {
            require_domain(left, render(left_node), true, conditions);
        } else if (down_cast<const Integer&>(*right).is_negative()) {
            require_domain(left, render(left_node), false, conditions);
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
        if (is_a<Sin>(*power.get_base()) && eq(*power.get_exp(), *integer(2))) {
            const auto& sine = down_cast<const Sin&>(*power.get_base());
            replacements[expression] = sub(one, pow(cos(sine.get_arg()), integer(2)));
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

} // namespace

std::string detail::render_calculus(const CalculusNode& node)
{
    return render(node);
}

detail::CalculusParseResult detail::parse_calculus_expression(const std::string& input,
                                                             const std::string& variable)
{
    try {
        validate_variable(variable);
        const auto tokens = normalize_expression_tokens(input, function_names);
        auto root = Parser(tokens, variable).parse();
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

} // namespace whales_union
