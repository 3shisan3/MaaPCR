cmake_minimum_required(VERSION 3.22)
project(MaaPCR LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

if(DEFINED MAAFW_INSTALL AND NOT "${MAAFW_INSTALL}" STREQUAL "")
    set(MAAPCR_MAAFW_INSTALL "${MAAFW_INSTALL}" CACHE PATH "MaaFramework install path used by MaaPCR" FORCE)
endif()

set(MAAPCR_MAAFW_INSTALL
    "${CMAKE_SOURCE_DIR}/build/maafw-install"
    CACHE PATH "MaaFramework install path used by MaaPCR"
)
set(MAAPCR_BUILD_MAAFW ON CACHE BOOL "Build MaaFramework before cpp-agent when using the in-tree install path")

add_subdirectory(agent/cpp-agent)

include(cmake/MaaPCRTools.cmake)

if(MAAPCR_BUILD_MAAFW AND TARGET cpp-agent AND TARGET build_maafw AND "${MAAPCR_MAAFW_INSTALL}" STREQUAL "${CMAKE_SOURCE_DIR}/build/maafw-install")
    add_dependencies(cpp-agent build_maafw)
endif()
