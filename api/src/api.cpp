#include <whales_union/api.h>

#include <whales_union/calculus.hpp>
#include <whales_union/calculus_steps.hpp>
#include <whales_union/collect.hpp>
#include <whales_union/equation.hpp>
#include <whales_union/expand.hpp>
#include <whales_union/factor.hpp>
#include <whales_union/steps.hpp>

#include <mutex>
#include <new>
#include <string>
#include <utility>
#include <vector>

struct OwnedStep {
    std::string rule_id;
    std::string before;
    std::string after;
    std::string variable;
};

struct wu_response {
    uint32_t status = WU_STATUS_OK;
    std::string expression;
    std::string error;
    std::string primitive;
    std::string lower_value;
    std::string upper_value;
    std::vector<OwnedStep> steps;
    std::vector<std::string> conditions;
    std::vector<std::string> roots;
};

namespace {

// The pinned SymEngine build uses non-thread-safe reference counting. All CAS
// work (including destruction of its temporary objects) stays inside this lock.
std::mutex execution_mutex;

wu_response failure(uint32_t status, std::string message)
{
    wu_response response;
    response.status = status;
    response.error = std::move(message);
    return response;
}

wu_response engine_failure(std::string message)
{
    if (message.empty()) message = "Engine operation failed";
    return failure(WU_STATUS_ENGINE_ERROR, std::move(message));
}

std::vector<OwnedStep> take_steps(std::vector<whales_union::SolutionStep>& steps)
{
    std::vector<OwnedStep> result;
    result.reserve(steps.size());
    for (auto& step : steps) {
        result.push_back({std::move(step.rule_id), std::move(step.before), std::move(step.after), {}});
    }
    return result;
}

std::vector<OwnedStep> take_steps(std::vector<whales_union::CalculusStep>& steps)
{
    std::vector<OwnedStep> result;
    result.reserve(steps.size());
    for (auto& step : steps) {
        result.push_back({std::move(step.rule_id), std::move(step.input), std::move(step.result),
                          std::move(step.variable)});
    }
    return result;
}

template<class Result>
wu_response expression_response(Result& result)
{
    if (!result.ok) return engine_failure(std::move(result.error));
    wu_response response;
    response.expression = std::move(result.expression);
    return response;
}

wu_response convert(whales_union::ExpansionResult result)
{
    return expression_response(result);
}

wu_response convert(whales_union::CollectResult result)
{
    auto response = expression_response(result);
    if (result.ok) response.steps = take_steps(result.steps);
    return response;
}

wu_response convert(whales_union::CalculusExpressionResult result)
{
    auto response = expression_response(result);
    if (result.ok) response.conditions = std::move(result.conditions);
    return response;
}

wu_response convert(whales_union::CalculusStepsResult result)
{
    auto response = expression_response(result);
    if (result.ok) {
        response.conditions = std::move(result.conditions);
        response.steps = take_steps(result.steps);
    }
    return response;
}

wu_response convert(whales_union::DefiniteIntegralResult result)
{
    auto response = expression_response(result);
    if (result.ok) {
        response.primitive = std::move(result.primitive);
        response.lower_value = std::move(result.lower_value);
        response.upper_value = std::move(result.upper_value);
        response.steps = take_steps(result.steps);
    }
    return response;
}

wu_response convert(whales_union::EquationResult result)
{
    using whales_union::EquationStatus;
    wu_response response;
    switch (result.status) {
    case EquationStatus::solved: response.status = WU_STATUS_OK; break;
    case EquationStatus::no_real_roots: response.status = WU_STATUS_NO_REAL_ROOTS; break;
    case EquationStatus::all_real_numbers: response.status = WU_STATUS_ALL_REAL_NUMBERS; break;
    case EquationStatus::error: return engine_failure(std::move(result.error));
    default: return failure(WU_STATUS_INTERNAL_ERROR, "Unknown equation status");
    }
    if (result.steps.empty()) {
        return failure(WU_STATUS_INTERNAL_ERROR, "Equation result has no final step");
    }
    response.expression = result.steps.back().after;
    response.roots = std::move(result.roots);
    response.steps = take_steps(result.steps);
    return response;
}

wu_response execute_request(const wu_request& request)
{
    using namespace whales_union;
    const std::string expression(request.expression);
    switch (request.operation) {
    case WU_OP_EXPAND: return convert(expand_expression(expression));
    case WU_OP_COLLECT: return convert(collect_like_terms(expression));
    case WU_OP_EXPAND_STEPS: return convert(expand_with_steps(expression));
    default: break;
    }

    // These operations use the selected variable; the three multivariate
    // operations above deliberately never read the variable field.
    const std::string variable(request.variable ? request.variable : "x");
    switch (request.operation) {
    case WU_OP_FACTOR: return convert(factor_polynomial(expression, variable));
    case WU_OP_SOLVE: return convert(solve_equation(expression, variable));
    case WU_OP_NORMALIZE_CALCULUS: return convert(normalize_calculus_expression(expression, variable));
    case WU_OP_DIFFERENTIATE: return convert(differentiate_expression(expression, variable));
    case WU_OP_DIFFERENTIATE_STEPS: return convert(differentiate_with_steps(expression, variable));
    case WU_OP_INTEGRATE: return convert(integrate_with_steps(expression, variable));
    case WU_OP_DEFINITE_INTEGRAL:
        return convert(integrate_definite(expression, request.lower, request.upper, variable));
    default: return failure(WU_STATUS_INVALID_REQUEST, "Unknown operation");
    }
}

wu_response* internal_failure() noexcept
{
    try {
        return new wu_response(failure(WU_STATUS_INTERNAL_ERROR, "Unexpected internal exception"));
    } catch (...) {
        return nullptr;
    }
}

} // namespace

extern "C" {

uint32_t WU_CALL wu_api_version(void)
{
    return WU_API_VERSION;
}

wu_response* WU_CALL wu_execute(const wu_request* request)
{
    try {
        if (!request || request->struct_size < sizeof(wu_request)) {
            return new wu_response(failure(WU_STATUS_INVALID_REQUEST, "Invalid request size or null request"));
        }
        if (request->operation < WU_OP_EXPAND || request->operation > WU_OP_DEFINITE_INTEGRAL) {
            return new wu_response(failure(WU_STATUS_INVALID_REQUEST, "Unknown operation"));
        }
        if (!request->expression) {
            return new wu_response(failure(WU_STATUS_INVALID_REQUEST, "Expression is required"));
        }
        if (request->operation == WU_OP_DEFINITE_INTEGRAL && (!request->lower || !request->upper)) {
            return new wu_response(failure(WU_STATUS_INVALID_REQUEST, "Definite integral bounds are required"));
        }

        const std::lock_guard<std::mutex> lock(execution_mutex);
        return new wu_response(execute_request(*request));
    } catch (const std::bad_alloc&) {
        return nullptr;
    } catch (...) {
        return internal_failure();
    }
}

void WU_CALL wu_response_free(wu_response* response)
{
    delete response;
}

uint32_t WU_CALL wu_response_status(const wu_response* response)
{
    return response ? response->status : static_cast<uint32_t>(WU_STATUS_INVALID_REQUEST);
}

const char* WU_CALL wu_response_expression(const wu_response* response)
{
    return response ? response->expression.c_str() : nullptr;
}

const char* WU_CALL wu_response_error(const wu_response* response)
{
    return response ? response->error.c_str() : nullptr;
}

const char* WU_CALL wu_response_primitive(const wu_response* response)
{
    return response ? response->primitive.c_str() : nullptr;
}

const char* WU_CALL wu_response_lower_value(const wu_response* response)
{
    return response ? response->lower_value.c_str() : nullptr;
}

const char* WU_CALL wu_response_upper_value(const wu_response* response)
{
    return response ? response->upper_value.c_str() : nullptr;
}

size_t WU_CALL wu_response_step_count(const wu_response* response)
{
    return response ? response->steps.size() : 0;
}

size_t WU_CALL wu_response_condition_count(const wu_response* response)
{
    return response ? response->conditions.size() : 0;
}

size_t WU_CALL wu_response_root_count(const wu_response* response)
{
    return response ? response->roots.size() : 0;
}

int WU_CALL wu_response_step_at(const wu_response* response, size_t index, wu_step_view* step)
{
    if (!step) return 0;
    *step = {};
    if (!response || index >= response->steps.size()) return 0;
    const auto& value = response->steps[index];
    *step = {value.rule_id.c_str(), value.before.c_str(), value.after.c_str(), value.variable.c_str()};
    return 1;
}

const char* WU_CALL wu_response_condition_at(const wu_response* response, size_t index)
{
    return response && index < response->conditions.size() ? response->conditions[index].c_str() : nullptr;
}

const char* WU_CALL wu_response_root_at(const wu_response* response, size_t index)
{
    return response && index < response->roots.size() ? response->roots[index].c_str() : nullptr;
}

} // extern "C"
