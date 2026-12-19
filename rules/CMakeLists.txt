add_library(wu_rules src/collect.cpp)
target_include_directories(wu_rules PUBLIC ${CMAKE_CURRENT_SOURCE_DIR}/include)
target_link_libraries(wu_rules PRIVATE wu_core wu_symengine)

add_executable(wu_collect src/main.cpp)
target_link_libraries(wu_collect PRIVATE wu_rules)
