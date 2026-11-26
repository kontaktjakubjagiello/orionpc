@echo off
reg add "HKLM\SYSTEM\CurrentControlSet\Control\GraphicsDrivers" /v TdrDelay /t REG_DWORD /d 20 /f > "C:\Users\konta\Documents\deepseek-harness\default-workspace\ctest_tmp\tdr_done.log" 2>&1
reg add "HKLM\SYSTEM\CurrentControlSet\Control\GraphicsDrivers" /v TdrDdiDelay /t REG_DWORD /d 20 /f >> "C:\Users\konta\Documents\deepseek-harness\default-workspace\ctest_tmp\tdr_done.log" 2>&1
reg query "HKLM\SYSTEM\CurrentControlSet\Control\GraphicsDrivers" >> "C:\Users\konta\Documents\deepseek-harness\default-workspace\ctest_tmp\tdr_done.log" 2>&1

