#ifndef WHALES_UNION_API_H
#define WHALES_UNION_API_H

#include <stddef.h>
#include <stdint.h>

#define WU_API_VERSION 1

#if defined(_WIN32)
#  if defined(WU_API_BUILD)
#    define WU_API __declspec(dllexport)
#  else
#    define WU_API __declspec(dllimport)
#  endif
#  define WU_CALL __cdecl
#elif defined(__GNUC__) || defined(__clang__)
#  define WU_API __attribute__((visibility("default")))
#  define WU_CALL
#else
#  define WU_API
#  define WU_CALL
#endif

#ifdef __cplusplus
extern "C" {
#endif

enum wu_operation {
    WU_OP_EXPAND = 1,
    WU_OP_COLLECT = 2,
    WU_OP_EXPAND_STEPS = 3,
    WU_OP_FACTOR = 4,
    WU_OP_SOLVE = 5,
    WU_OP_NORMALIZE_CALCULUS = 6,
    WU_OP_DIFFERENTIATE = 7,
    WU_OP_DIFFERENTIATE_STEPS = 8,
    WU_OP_INTEGRATE = 9,
    WU_OP_DEFINITE_INTEGRAL = 10
};

enum wu_status {
    WU_STATUS_OK = 0,
    WU_STATUS_NO_REAL_ROOTS = 1,
    WU_STATUS_ALL_REAL_NUMBERS = 2,
    WU_STATUS_INVALID_REQUEST = 3,
    WU_STATUS_ENGINE_ERROR = 4,
    WU_STATUS_INTERNAL_ERROR = 5
};

typedef struct wu_request {
    uint32_t struct_size;
    uint32_t operation;
    const char* expression;
    const char* variable;
    const char* lower;
    const char* upper;
} wu_request;

typedef struct wu_response wu_response;

typedef struct wu_step_view {
    const char* rule_id;
    const char* before;
    const char* after;
    const char* variable;
} wu_step_view;

WU_API uint32_t WU_CALL wu_api_version(void);

/* Set struct_size to sizeof(wu_request); larger compatible structures are accepted.
 * Strings are UTF-8 and NUL-terminated.
 * NULL variable selects x. Only definite integrals require lower and upper.
 * The request is borrowed during this call. A NULL result means allocation
 * failure; otherwise release the result with wu_response_free. */
WU_API wu_response* WU_CALL wu_execute(const wu_request* request);
WU_API void WU_CALL wu_response_free(wu_response* response);

/* Responses are immutable. All returned strings are borrowed until free.
 * Do not free a response while another thread is reading it.
 * Absent scalar fields are empty strings; NULL responses yield NULL strings,
 * zero counts and WU_STATUS_INVALID_REQUEST. Invalid indices return NULL/0. */
WU_API uint32_t WU_CALL wu_response_status(const wu_response* response);
WU_API const char* WU_CALL wu_response_expression(const wu_response* response);
WU_API const char* WU_CALL wu_response_error(const wu_response* response);
WU_API const char* WU_CALL wu_response_primitive(const wu_response* response);
WU_API const char* WU_CALL wu_response_lower_value(const wu_response* response);
WU_API const char* WU_CALL wu_response_upper_value(const wu_response* response);
WU_API size_t WU_CALL wu_response_step_count(const wu_response* response);
WU_API size_t WU_CALL wu_response_condition_count(const wu_response* response);
WU_API size_t WU_CALL wu_response_root_count(const wu_response* response);
WU_API int WU_CALL wu_response_step_at(const wu_response* response, size_t index, wu_step_view* step);
WU_API const char* WU_CALL wu_response_condition_at(const wu_response* response, size_t index);
WU_API const char* WU_CALL wu_response_root_at(const wu_response* response, size_t index);

#ifdef __cplusplus
} /* extern "C" */
#endif

#endif /* WHALES_UNION_API_H */
