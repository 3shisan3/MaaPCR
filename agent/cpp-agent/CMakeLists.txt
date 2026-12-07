cmake_minimum_required(VERSION 3.22)
project(maapcr-cpp-agent LANGUAGES CXX)

file(GLOB_RECURSE MAAPCR_CPP_AGENT_SRC CONFIGURE_DEPENDS
    source/*.cpp
    source/*.h
)

# source/battle/tools/ holds standalone utilities with their own main().
# They are built by hand (see the header comment in each file), not linked here.
list(FILTER MAAPCR_CPP_AGENT_SRC EXCLUDE REGEX "/battle/tools/")

add_executable(cpp-agent ${MAAPCR_CPP_AGENT_SRC})

include("${CMAKE_SOURCE_DIR}/cmake/MaaPCRDetectMaaDeps.cmake")

set(MAAPCR_MAAFW_SOURCE "${CMAKE_SOURCE_DIR}/third_party/MaaFramework")
maapcr_detect_maadeps_triplet(MAAPCR_MAADEPS_TRIPLET)
set(MAAPCR_MAADEPS_PREFIX "${MAAPCR_MAAFW_SOURCE}/source/MaaUtils/MaaDeps/vcpkg/installed/${MAAPCR_MAADEPS_TRIPLET}")
message(STATUS "MaaPCR MaaDeps triplet: ${MAAPCR_MAADEPS_TRIPLET}")

target_include_directories(cpp-agent PRIVATE
    "${MAAPCR_MAAFW_SOURCE}/include"
)

if(EXISTS "${MAAPCR_MAAFW_INSTALL}/include")
    target_include_directories(cpp-agent PRIVATE
        "${MAAPCR_MAAFW_INSTALL}/include"
    )
endif()

if(EXISTS "${MAAPCR_MAADEPS_PREFIX}/include")
    target_include_directories(cpp-agent PRIVATE
        "${MAAPCR_MAADEPS_PREFIX}/include"
    )
endif()

target_link_directories(cpp-agent PRIVATE
    "${MAAPCR_MAAFW_INSTALL}/lib"
)

target_link_libraries(cpp-agent PRIVATE
    MaaAgentServer
    MaaFramework
)

if(WIN32)
    target_link_libraries(cpp-agent PRIVATE ws2_32)
else()
    target_link_libraries(cpp-agent PRIVATE dl pthread)
endif()

if(MSVC)
    target_compile_options(cpp-agent PRIVATE /utf-8)
endif()
