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

add_executable(wu_api_tests api_tests.c)
set_target_properties(wu_api_tests PROPERTIES C_STANDARD 11 C_STANDARD_REQUIRED YES C_EXTENSIONS NO)
target_link_libraries(wu_api_tests PRIVATE wu_api)

add_test(NAME api.correctness COMMAND wu_api_tests)
if(WIN32)
    set_tests_properties(api.correctness PROPERTIES
        ENVIRONMENT_MODIFICATION "PATH=path_list_prepend:$<TARGET_FILE_DIR:wu_api>")
endif()

find_package(Python3 COMPONENTS Interpreter QUIET)
if(Python3_Interpreter_FOUND)
    add_test(NAME api.python
        COMMAND "${Python3_EXECUTABLE}" "${CMAKE_CURRENT_SOURCE_DIR}/python_api_tests.py"
                "$<TARGET_FILE:wu_api>")
    set_tests_properties(api.python PROPERTIES ENVIRONMENT "PYTHONDONTWRITEBYTECODE=1")
endif()
