set(MAAPCR_ROOT "${CMAKE_SOURCE_DIR}")
set(MAAPCR_MAAFW_SOURCE "${MAAPCR_ROOT}/third_party/MaaFramework")
set(MAAPCR_MAAFW_BUILD "${MAAPCR_ROOT}/build/maafw-source")

if(NOT DEFINED MAAPCR_MAAFW_INSTALL OR "${MAAPCR_MAAFW_INSTALL}" STREQUAL "")
    set(MAAPCR_MAAFW_INSTALL "${MAAPCR_ROOT}/build/maafw-install")
endif()

find_package(Python3 COMPONENTS Interpreter REQUIRED)

add_custom_target(init_submodules
    COMMAND git submodule update --init --recursive
    WORKING_DIRECTORY "${MAAPCR_ROOT}"
    COMMENT "Initialize MaaPCR git submodules"
    VERBATIM
)

add_custom_target(build_maafw
    COMMAND ${CMAKE_COMMAND} -S "${MAAPCR_MAAFW_SOURCE}" -B "${MAAPCR_MAAFW_BUILD}" "-DCMAKE_INSTALL_PREFIX=${MAAPCR_MAAFW_INSTALL}"
    COMMAND ${CMAKE_COMMAND} --build "${MAAPCR_MAAFW_BUILD}" --config $<CONFIG> --target install
    WORKING_DIRECTORY "${MAAPCR_ROOT}"
    COMMENT "Build and install MaaFramework into ${MAAPCR_MAAFW_INSTALL}"
    VERBATIM
)

add_custom_target(package_maapcr
    COMMAND ${Python3_EXECUTABLE} "${MAAPCR_ROOT}/tools/build_and_install.py" --maafw-install "${MAAPCR_MAAFW_INSTALL}" --config $<CONFIG>
    DEPENDS build_maafw cpp-agent
    WORKING_DIRECTORY "${MAAPCR_ROOT}"
    COMMENT "Generate MaaPCR install/install-mxu/install-cli layouts"
    VERBATIM
)

add_custom_target(run_mxu
    COMMAND "${MAAPCR_ROOT}/install-mxu/MaaPCR.exe"
    DEPENDS package_maapcr
    WORKING_DIRECTORY "${MAAPCR_ROOT}/install-mxu"
    COMMENT "Run MaaPCR MXU GUI"
    VERBATIM
)
