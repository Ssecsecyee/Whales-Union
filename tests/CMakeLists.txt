add_executable(wu_expansion_tests expansion_tests.cpp)
target_link_libraries(wu_expansion_tests PRIVATE wu_core wu_symengine)

add_test(NAME expansion.correctness COMMAND wu_expansion_tests)

add_executable(wu_like_terms_tests like_terms_tests.cpp)
target_link_libraries(wu_like_terms_tests PRIVATE wu_rules wu_core wu_symengine)

add_test(NAME like_terms.correctness COMMAND wu_like_terms_tests)

add_executable(wu_expansion_steps_tests expansion_steps_tests.cpp)
target_link_libraries(wu_expansion_steps_tests PRIVATE wu_rules wu_core wu_symengine)

add_test(NAME expansion_steps.correctness COMMAND wu_expansion_steps_tests)

add_executable(wu_factor_tests factor_tests.cpp)
target_link_libraries(wu_factor_tests PRIVATE wu_rules wu_core wu_symengine)

add_test(NAME factor.correctness COMMAND wu_factor_tests)

add_executable(wu_equation_tests equation_tests.cpp)
target_link_libraries(wu_equation_tests PRIVATE wu_rules wu_core wu_symengine)

add_test(NAME equation.correctness COMMAND wu_equation_tests)

add_executable(wu_derivative_tests derivative_tests.cpp)
target_link_libraries(wu_derivative_tests PRIVATE wu_rules wu_core)

add_test(NAME derivative.correctness COMMAND wu_derivative_tests)

add_executable(wu_integral_tests integral_tests.cpp)
target_link_libraries(wu_integral_tests PRIVATE wu_rules wu_core)

add_test(NAME integral.correctness COMMAND wu_integral_tests)

add_executable(wu_definite_integral_tests definite_integral_tests.cpp)
target_link_libraries(wu_definite_integral_tests PRIVATE wu_rules wu_core)

add_test(NAME definite_integral.correctness COMMAND wu_definite_integral_tests)
