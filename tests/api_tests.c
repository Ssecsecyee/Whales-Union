#include "whales_union/api.h"

#include <ctype.h>
#include <stdio.h>
#include <string.h>

/* ABI values are part of the binary contract, not implementation details. */
_Static_assert(WU_API_VERSION == 1, "ABI version");
_Static_assert(WU_OP_EXPAND == 1 && WU_OP_COLLECT == 2 && WU_OP_EXPAND_STEPS == 3,
               "arithmetic operation values");
_Static_assert(WU_OP_FACTOR == 4 && WU_OP_SOLVE == 5 && WU_OP_NORMALIZE_CALCULUS == 6,
               "algebra and normalization operation values");
_Static_assert(WU_OP_DIFFERENTIATE == 7 && WU_OP_DIFFERENTIATE_STEPS == 8 &&
               WU_OP_INTEGRATE == 9 && WU_OP_DEFINITE_INTEGRAL == 10,
               "calculus operation values");
_Static_assert(WU_STATUS_OK == 0 && WU_STATUS_NO_REAL_ROOTS == 1 &&
               WU_STATUS_ALL_REAL_NUMBERS == 2 && WU_STATUS_INVALID_REQUEST == 3 &&
               WU_STATUS_ENGINE_ERROR == 4 && WU_STATUS_INTERNAL_ERROR == 5,
               "response status values");

static unsigned checks;
static unsigned failures;

#define CHECK(condition) do {                                              \
    ++checks;                                                              \
    if (!(condition)) {                                                    \
        ++failures;                                                        \
        fprintf(stderr, "line %d: %s\n", __LINE__, #condition);             \
    }                                                                      \
} while (0)

static int text_equal(const char* actual, const char* expected)
{
    return actual != NULL && expected != NULL && strcmp(actual, expected) == 0;
}

/* Formatting spaces are not part of a mathematical expression. */
static int compact_equal(const char* actual, const char* expected)
{
    if (actual == NULL || expected == NULL) {
        return 0;
    }
    for (;;) {
        while (isspace((unsigned char)*actual)) {
            ++actual;
        }
        while (isspace((unsigned char)*expected)) {
            ++expected;
        }
        if (*actual != *expected) {
            return 0;
        }
        if (*actual == '\0') {
            return 1;
        }
        ++actual;
        ++expected;
    }
}

static int nonempty(const char* value)
{
    return value != NULL && *value != '\0';
}

static wu_request request(uint32_t operation, const char* expression)
{
    const wu_request result = {(uint32_t)sizeof(wu_request), operation,
                               expression, NULL, NULL, NULL};
    return result;
}

static void check_accessors(const wu_response* response)
{
    size_t i;
    wu_step_view view;
    const size_t steps = wu_response_step_count(response);
    const size_t conditions = wu_response_condition_count(response);
    const size_t roots = wu_response_root_count(response);

    CHECK(wu_response_expression(response) != NULL);
    CHECK(wu_response_error(response) != NULL);
    CHECK(wu_response_primitive(response) != NULL);
    CHECK(wu_response_lower_value(response) != NULL);
    CHECK(wu_response_upper_value(response) != NULL);

    for (i = 0; i < steps; ++i) {
        const int found = wu_response_step_at(response, i, &view);
        CHECK(found == 1);
        if (found == 1) {
            CHECK(nonempty(view.rule_id));
            CHECK(nonempty(view.before));
            CHECK(nonempty(view.after));
            CHECK(view.variable != NULL);
        }
    }
    for (i = 0; i < conditions; ++i) {
        CHECK(nonempty(wu_response_condition_at(response, i)));
    }
    for (i = 0; i < roots; ++i) {
        CHECK(nonempty(wu_response_root_at(response, i)));
    }
    CHECK(wu_response_step_at(response, steps, &view) == 0);
    CHECK(wu_response_step_at(response, SIZE_MAX, &view) == 0);
    CHECK(wu_response_step_at(response, 0, NULL) == 0);
    CHECK(wu_response_condition_at(response, conditions) == NULL);
    CHECK(wu_response_condition_at(response, SIZE_MAX) == NULL);
    CHECK(wu_response_root_at(response, roots) == NULL);
    CHECK(wu_response_root_at(response, SIZE_MAX) == NULL);
}

static wu_response* execute(const wu_request* input, uint32_t expected_status)
{
    wu_response* response = wu_execute(input);
    CHECK(response != NULL);
    if (response != NULL) {
        const uint32_t status = wu_response_status(response);
        CHECK(status == expected_status);
        if (status != expected_status) {
            fprintf(stderr, "operation %u: status %u, error [%s]\n",
                    input == NULL ? 0 : input->operation, status,
                    wu_response_error(response) == NULL ? "" : wu_response_error(response));
        }
        check_accessors(response);
        if (expected_status <= WU_STATUS_ALL_REAL_NUMBERS) {
            CHECK(text_equal(wu_response_error(response), ""));
        } else {
            CHECK(nonempty(wu_response_error(response)));
        }
    }
    return response;
}

static void check_no_endpoints(const wu_response* response)
{
    CHECK(text_equal(wu_response_primitive(response), ""));
    CHECK(text_equal(wu_response_lower_value(response), ""));
    CHECK(text_equal(wu_response_upper_value(response), ""));
}

static void check_no_partial_result(const wu_response* response)
{
    CHECK(text_equal(wu_response_expression(response), ""));
    check_no_endpoints(response);
    CHECK(wu_response_step_count(response) == 0);
    CHECK(wu_response_condition_count(response) == 0);
    CHECK(wu_response_root_count(response) == 0);
}

static int has_rule(const wu_response* response, const char* rule, const char* variable)
{
    size_t i;
    for (i = 0; i < wu_response_step_count(response); ++i) {
        wu_step_view step;
        if (wu_response_step_at(response, i, &step) == 1 &&
            text_equal(step.rule_id, rule) &&
            (variable == NULL || text_equal(step.variable, variable))) {
            return 1;
        }
    }
    return 0;
}

static int has_condition(const wu_response* response, const char* expected)
{
    size_t i;
    for (i = 0; i < wu_response_condition_count(response); ++i) {
        if (compact_equal(wu_response_condition_at(response, i), expected)) {
            return 1;
        }
    }
    return 0;
}

struct operation_case {
    uint32_t operation;
    const char* input;
    const char* expected;
    const char* rule;
    const char* variable;
};

static const struct operation_case operation_cases[] = {
    {WU_OP_EXPAND, "(x+1)^2-x^2-2*x", "1", NULL, NULL},
    {WU_OP_COLLECT, "3*x*y+2*y*x", "5*x*y", "COLLECT_LIKE_TERMS", NULL},
    {WU_OP_EXPAND_STEPS, "(x+1)^2-(x^2+2*x+1)", "0", "EXPAND_EXPONENT", NULL},
    {WU_OP_FACTOR, "x^2+2*x+1", "(x+1)^2", "FACTOR_QUADRATIC", NULL},
    {WU_OP_NORMALIZE_CALCULUS, "sin(pi/2)+1", "2", NULL, NULL},
    {WU_OP_DIFFERENTIATE, "t^3", "3*t^2", NULL, "t"},
    {WU_OP_DIFFERENTIATE_STEPS, "t^2", "2*t", "DIFF_POWER", "t"},
    {WU_OP_INTEGRATE, "2*x", "x^2", "INT_SCALAR", "x"}
};

static void test_operations(void)
{
    size_t i;
    for (i = 0; i < sizeof(operation_cases) / sizeof(operation_cases[0]); ++i) {
        const struct operation_case* test = &operation_cases[i];
        wu_request input = request(test->operation, test->input);
        wu_response* response;
        input.variable = test->operation <= WU_OP_EXPAND_STEPS ? "ignored-variable" : test->variable;
        /* Bounds are unused for each operation in this table. */
        input.lower = "invalid bound";
        input.upper = "invalid bound";
        response = execute(&input, WU_STATUS_OK);
        if (response == NULL) {
            continue;
        }

        if (!compact_equal(wu_response_expression(response), test->expected)) {
            fprintf(stderr, "operation %u: expected [%s], actual [%s]\n", test->operation,
                    test->expected, wu_response_expression(response) == NULL ? "" : wu_response_expression(response));
            CHECK(0);
        } else {
            CHECK(1);
        }

        if (test->rule == NULL) {
            CHECK(wu_response_step_count(response) == 0);
        } else {
            CHECK(wu_response_step_count(response) > 0);
            CHECK(has_rule(response, test->rule, test->variable == NULL ? "" : test->variable));
        }

        CHECK(wu_response_condition_count(response) == 0);
        CHECK(wu_response_root_count(response) == 0);
        check_no_endpoints(response);
        wu_response_free(response);
    }
}

static void test_calculus_conditions(void)
{
    wu_request input = request(WU_OP_DIFFERENTIATE_STEPS, "log(abs(x))");
    wu_response* response = execute(&input, WU_STATUS_OK);
    if (response != NULL) {
        CHECK(compact_equal(wu_response_expression(response), "x^(-1)"));
        CHECK(has_condition(response, "x!=0"));
        CHECK(has_rule(response, "DIFF_CHAIN", "x"));
        CHECK(wu_response_root_count(response) == 0);
        check_no_endpoints(response);
        wu_response_free(response);
    }

    input = request(WU_OP_INTEGRATE, "1/x");
    response = execute(&input, WU_STATUS_OK);
    if (response != NULL) {
        CHECK(compact_equal(wu_response_expression(response), "log(abs(x))"));
        CHECK(has_condition(response, "x!=0"));
        CHECK(has_rule(response, "INT_RECIPROCAL", "x"));
        CHECK(wu_response_root_count(response) == 0);
        check_no_endpoints(response);
        wu_response_free(response);
    }

    input = request(WU_OP_NORMALIZE_CALCULUS, "x/x");
    response = execute(&input, WU_STATUS_OK);
    if (response != NULL) {
        CHECK(text_equal(wu_response_expression(response), "1"));
        CHECK(has_condition(response, "x!=0"));
        CHECK(wu_response_step_count(response) == 0);
        wu_response_free(response);
    }
}

static void test_equations(void)
{
    static const struct {
        const char* input;
        uint32_t status;
        const char* expression;
        size_t roots;
    } cases[] = {
        {"x^2=4", WU_STATUS_OK, "x in {-2,2}", 2},
        {"x^2+1=0", WU_STATUS_NO_REAL_ROOTS, "x in {}", 0},
        {"x+1=x+1", WU_STATUS_ALL_REAL_NUMBERS, "x in R", 0}
    };
    size_t i;
    for (i = 0; i < sizeof(cases) / sizeof(cases[0]); ++i) {
        wu_request input = request(WU_OP_SOLVE, cases[i].input);
        wu_response* response = execute(&input, cases[i].status);
        if (response != NULL) {
            wu_step_view step;
            const size_t count = wu_response_step_count(response);
            CHECK(compact_equal(wu_response_expression(response), cases[i].expression));
            CHECK(wu_response_root_count(response) == cases[i].roots);
            if (cases[i].roots == 2) {
                CHECK(text_equal(wu_response_root_at(response, 0), "-2"));
                CHECK(text_equal(wu_response_root_at(response, 1), "2"));
            }
            CHECK(count > 0);
            if (count > 0 && wu_response_step_at(response, count - 1, &step) == 1) {
                CHECK(text_equal(wu_response_expression(response), step.after));
            }
            CHECK(wu_response_condition_count(response) == 0);
            check_no_endpoints(response);
            wu_response_free(response);
        }
    }
}

static void test_definite_integral(void)
{
    wu_request input = request(WU_OP_DEFINITE_INTEGRAL, "2*t");
    wu_response* response;
    input.variable = "t";
    input.lower = "2";
    input.upper = "0";
    response = execute(&input, WU_STATUS_OK);
    if (response != NULL) {
        CHECK(text_equal(wu_response_expression(response), "-4"));
        CHECK(compact_equal(wu_response_primitive(response), "t^2"));
        CHECK(text_equal(wu_response_lower_value(response), "4"));
        CHECK(text_equal(wu_response_upper_value(response), "0"));
        CHECK(has_rule(response, "INT_EVALUATE_BOUNDS", "t"));
        CHECK(wu_response_root_count(response) == 0);
        CHECK(wu_response_condition_count(response) == 0);
        wu_response_free(response);
    }
}

static void check_failure(const wu_request* input, uint32_t status)
{
    wu_response* response = execute(input, status);
    if (response != NULL) {
        check_no_partial_result(response);
        wu_response_free(response);
    }
}

static void test_invalid_requests(void)
{
    wu_request input;
    check_failure(NULL, WU_STATUS_INVALID_REQUEST);

    input = request(0, "x");
    check_failure(&input, WU_STATUS_INVALID_REQUEST);
    input = request(UINT32_MAX, "x");
    check_failure(&input, WU_STATUS_INVALID_REQUEST);
    input = request(WU_OP_EXPAND, "x");
    input.struct_size = 0;
    check_failure(&input, WU_STATUS_INVALID_REQUEST);
    input.struct_size = (uint32_t)sizeof(wu_request) - 1;
    check_failure(&input, WU_STATUS_INVALID_REQUEST);
    input = request(WU_OP_EXPAND, NULL);
    check_failure(&input, WU_STATUS_INVALID_REQUEST);

    input = request(WU_OP_DEFINITE_INTEGRAL, "x");
    check_failure(&input, WU_STATUS_INVALID_REQUEST);
    input.upper = "1";
    check_failure(&input, WU_STATUS_INVALID_REQUEST);
    input.upper = NULL;
    input.lower = "0";
    check_failure(&input, WU_STATUS_INVALID_REQUEST);
}

static void test_engine_errors(void)
{
    static const struct {
        uint32_t operation;
        const char* expression;
    } cases[] = {
        {WU_OP_EXPAND, "1/0"},
        {WU_OP_COLLECT, "(x+1)^2"},
        {WU_OP_EXPAND_STEPS, "x/x"},
        {WU_OP_FACTOR, "x^3"},
        {WU_OP_SOLVE, "x=1=2"},
        {WU_OP_NORMALIZE_CALCULUS, "\xED\x95\x9C"},
        {WU_OP_DIFFERENTIATE, "log(-1)"},
        {WU_OP_DIFFERENTIATE_STEPS, "x^x"},
        {WU_OP_INTEGRATE, "exp(x^2)"}
    };
    size_t i;
    wu_request input;
    for (i = 0; i < sizeof(cases) / sizeof(cases[0]); ++i) {
        input = request(cases[i].operation, cases[i].expression);
        check_failure(&input, WU_STATUS_ENGINE_ERROR);
    }
    input = request(WU_OP_DEFINITE_INTEGRAL, "1/x");
    input.lower = "-1";
    input.upper = "1";
    check_failure(&input, WU_STATUS_ENGINE_ERROR);
}

static void test_null_accessors(void)
{
    wu_step_view step;
    CHECK(wu_response_status(NULL) == WU_STATUS_INVALID_REQUEST);
    CHECK(wu_response_expression(NULL) == NULL);
    CHECK(wu_response_error(NULL) == NULL);
    CHECK(wu_response_primitive(NULL) == NULL);
    CHECK(wu_response_lower_value(NULL) == NULL);
    CHECK(wu_response_upper_value(NULL) == NULL);
    CHECK(wu_response_step_count(NULL) == 0);
    CHECK(wu_response_condition_count(NULL) == 0);
    CHECK(wu_response_root_count(NULL) == 0);
    CHECK(wu_response_step_at(NULL, 0, &step) == 0);
    CHECK(wu_response_step_at(NULL, 0, NULL) == 0);
    CHECK(wu_response_condition_at(NULL, 0) == NULL);
    CHECK(wu_response_root_at(NULL, 0) == NULL);
    wu_response_free(NULL);
}

static void test_response_lifetime(void)
{
    char source[] = "1/x";
    wu_request input = request(WU_OP_INTEGRATE, source);
    wu_response* first = execute(&input, WU_STATUS_OK);
    wu_step_view step;
    wu_response* solved;
    const char* first_root;
    const char* expression;
    const char* condition;
    const char* rule;
    const char* before;
    const char* after;
    size_t i;

    if (first == NULL) {
        return;
    }
    expression = wu_response_expression(first);
    condition = wu_response_condition_at(first, 0);
    if (wu_response_step_at(first, 0, &step) != 1) {
        CHECK(0);
        wu_response_free(first);
        return;
    }
    rule = step.rule_id;
    before = step.before;
    after = step.after;
    CHECK(text_equal(step.variable, "x"));
    input = request(WU_OP_SOLVE, "x^2=4");
    solved = execute(&input, WU_STATUS_OK);
    if (solved == NULL) {
        wu_response_free(first);
        return;
    }
    first_root = wu_response_root_at(solved, 0);


    /* Requests are borrowed only during wu_execute. */
    source[0] = '7';
    for (i = 0; i < 64; ++i) {
        wu_request other_input = request(WU_OP_EXPAND, "6*7");
        wu_response* other = execute(&other_input, WU_STATUS_OK);
        if (other != NULL) {
            CHECK(text_equal(wu_response_expression(other), "42"));
        }
        CHECK(compact_equal(expression, "log(abs(x))"));
        CHECK(compact_equal(condition, "x!=0"));
        CHECK(text_equal(rule, "INT_RECIPROCAL"));
        CHECK(compact_equal(before, "1/x"));
        CHECK(compact_equal(after, "log(abs(x))"));
        CHECK(text_equal(first_root, "-2"));
        wu_response_free(other);
        CHECK(compact_equal(expression, "log(abs(x))"));
    }
    wu_response_free(solved);
    CHECK(compact_equal(expression, "log(abs(x))"));
    wu_response_free(first);
}

int main(void)
{
    CHECK(wu_api_version() == WU_API_VERSION);
    test_operations();
    test_calculus_conditions();
    test_equations();
    test_definite_integral();
    test_invalid_requests();
    test_engine_errors();
    test_null_accessors();
    test_response_lifetime();

    printf("%u C ABI assertions passed, %u failed\n", checks - failures, failures);
    return failures == 0 ? 0 : 1;
}
