# Copyright (C) 2026 Flaviu Tamas
# SPDX-License-Identifier: BSD-3-Clause

cmake_minimum_required(VERSION 3.16)
project(transparency_fixture LANGUAGES CXX)

find_package(Qt6 REQUIRED COMPONENTS Widgets OpenGLWidgets)
qt_standard_project_setup()
qt_add_executable(transparency-fixture fixture.cpp)
target_link_libraries(transparency-fixture PRIVATE Qt6::Widgets Qt6::OpenGLWidgets)
install(TARGETS transparency-fixture RUNTIME DESTINATION bin)
