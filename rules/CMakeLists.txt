add_library(wu_rules src/collect.cpp src/steps.cpp src/factor.cpp src/equation.cpp src/derivative.cpp src/integral.cpp src/definite_integral.cpp)
set_target_properties(wu_rules PROPERTIES POSITION_INDEPENDENT_CODE ON)
target_include_directories(wu_rules PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
target_link_libraries(wu_rules PRIVATE wu_core wu_symengine)

add_executable(wu_collect src/main.cpp)
target_link_libraries(wu_collect PRIVATE wu_rules)

add_executable(wu_steps src/steps_main.cpp)
target_link_libraries(wu_steps PRIVATE wu_rules)

add_executable(wu_factor src/factor_main.cpp)
target_link_libraries(wu_factor PRIVATE wu_rules)

add_executable(wu_solve src/equation_main.cpp)
target_link_libraries(wu_solve PRIVATE wu_rules)

add_executable(wu_diff src/derivative_main.cpp)
target_link_libraries(wu_diff PRIVATE wu_rules)

add_executable(wu_integrate src/integral_main.cpp)
target_link_libraries(wu_integrate PRIVATE wu_rules)

add_executable(wu_definite src/definite_main.cpp)
target_link_libraries(wu_definite PRIVATE wu_rules)
