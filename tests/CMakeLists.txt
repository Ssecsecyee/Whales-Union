add_executable(wu_expansion_tests expansion_tests.cpp)
target_link_libraries(wu_expansion_tests PRIVATE wu_core wu_symengine)

add_test(NAME expansion.correctness COMMAND wu_expansion_tests)

add_executable(wu_like_terms_tests like_terms_tests.cpp)
target_link_libraries(wu_like_terms_tests PRIVATE wu_rules wu_core wu_symengine)

add_test(NAME like_terms.correctness COMMAND wu_like_terms_tests)
