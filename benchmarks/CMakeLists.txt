add_executable(wu_benchmark benchmark.cpp)
target_link_libraries(wu_benchmark PRIVATE wu_rules wu_core)
target_compile_definitions(wu_benchmark PRIVATE WU_BENCHMARK_BUILD_CONFIG="$<CONFIG>")

if(WIN32)
    target_link_libraries(wu_benchmark PRIVATE Psapi)
endif()
