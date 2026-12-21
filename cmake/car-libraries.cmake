# Optional external drivers only. Keep the TC26B iLLD, linker and startup from this project.
set(SEEKFREE_ROOT "" CACHE PATH "Seekfree TC264 library checkout")
set(LONGQIU_DRIVER "" CACHE PATH "Longqiu TC264 Driver folder containing LQ_GPIO.h")
function(add_car_libraries target)
  if(SEEKFREE_ROOT AND LONGQIU_DRIVER)
    message(FATAL_ERROR "Select one GPIO library per project (overlapping pin names)")
  endif()
  if(SEEKFREE_ROOT)
    set(lib "${SEEKFREE_ROOT}/libraries")
    target_sources(${target} PRIVATE "${lib}/zf_driver/zf_driver_gpio.c" "${lib}/zf_common/zf_common_fifo.c")
    target_include_directories(${target} PRIVATE "${lib}/zf_driver" "${lib}/zf_common"
      "${ILLD_ROOT}/src/TC26B/BaseSw/iLLD/TC26B/Tricore/Port/Std")
  elseif(LONGQIU_DRIVER)
    set(drivers "${ILLD_ROOT}/src/TC26B/BaseSw/iLLD/TC26B/Tricore")
    target_sources(${target} PRIVATE "${CMAKE_CURRENT_FUNCTION_LIST_DIR}/longqiu-gpio.c")
    target_include_directories(${target} PRIVATE "${LONGQIU_DRIVER}" "${drivers}/_PinMap"
      "${drivers}/Cpu/Irq" "${drivers}/Scu/Std" "${drivers}/Src/Std")
  endif()
endfunction()
