cmake_minimum_required(VERSION 3.22)
project(drone_description NONE)

find_package(ament_cmake REQUIRED)

install(DIRECTORY urdf launch DESTINATION share/${PROJECT_NAME})

if(BUILD_TESTING)
  find_package(ament_cmake_pytest REQUIRED)
  ament_add_pytest_test(test_model test/test_model.py)
endif()

ament_package()
