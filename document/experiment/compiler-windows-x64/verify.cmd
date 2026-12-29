@echo off
setlocal EnableExtensions
pushd "%~dp0" || exit /b 1
set "seed=release"
if exist "Verto.exe" set "seed=."
set "out=build\windows"
if not exist "%out%\" mkdir "%out%" || goto failed

echo [1/3] Rebuilding the compiler twice...
"%seed%\Verto.exe" < "%seed%\Verto.vt" > "%out%\G2.exe" || goto failed
"%out%\G2.exe" < "%seed%\Verto.vt" > "%out%\G3.exe" || goto failed

echo [2/3] Comparing the complete binary images...
"%out%\G3.exe" < "examples\CheckPair.vt" > "%out%\CheckPair.exe" || goto failed
call :same "%seed%\Verto.exe" "%out%\G2.exe" || goto failed
call :same "%out%\G2.exe" "%out%\G3.exe" || goto failed

echo [3/3] Compiling and running the examples...
"%out%\G3.exe" < "examples\SwapBytes.vt" > "%out%\SwapBytes.exe" || goto failed
"%out%\SwapBytes.exe" < "examples\AB.bin" > "%out%\result.bin" || goto failed
call :same "examples\BA.bin" "%out%\result.bin" || goto failed
"%out%\CheckPair.exe" < "examples\AB.bin" > "%out%\mismatch.bin"
if not "%errorlevel%"=="1" goto failed
for %%F in ("%out%\mismatch.bin") do if not "%%~zF"=="0" goto failed
"%out%\G3.exe" < "examples\SwapRegisters.vt" > "%out%\SwapRegisters.exe" || goto failed
echo PASS - identical compilers, AB to BA, rejection with empty output and state program built.
popd
exit /b 0

:same
if not exist "%~1" exit /b 1
if not exist "%~2" exit /b 1
if not "%~z1"=="%~z2" exit /b 1
if "%~z1"=="0" exit /b 1
copy /b /y "%~1"+"%~2" "%out%\pair.bin" >nul || exit /b 1
"%out%\CheckPair.exe" < "%out%\pair.bin" > "%out%\match.bin" || exit /b 1
for %%F in ("%out%\match.bin") do if not "%%~zF"=="2" exit /b 1
exit /b 0

:failed
echo FAIL - see %out%.
popd
exit /b 1
