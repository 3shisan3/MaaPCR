cmake_minimum_required(VERSION 3.22)
project(MaaPCR LANGUAGES CXX)

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

set(MAAPCR_MAAFW_INSTALL
    "${CMAKE_SOURCE_DIR}/build/maafw-install"
    CACHE PATH "MaaFramework install path used by MaaPCR"
)

add_subdirectory(agent/cpp-agent)

include(cmake/MaaPCRTools.cmake)
