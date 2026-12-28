@echo off
rem Starts the helper. If Python is missing, it asks before it fetches the official one from python.org into this folder. Nothing is installed.
setlocal
chcp 65001 >nul
cd /d "%~dp0"
if not exist "xt2helper\guide.py" goto unpack
if exist "write-test" rmdir "write-test" 2>nul
mkdir "write-test" 2>nul || goto readonly
rmdir "write-test"
set "OK=import sys; sys.exit(sys.version_info[:2] < (3, 8))"
set "OWN=%~dp0python\python.exe"
if exist "%OWN%" goto own
py -3 -I -c "%OK%" >nul 2>nul
if not errorlevel 1 goto launcher
python -I -c "%OK%" >nul 2>nul
if not errorlevel 1 goto system

set "PV=3.14.11"
set "PA=amd64"
set "PSUM=52b9775fe08eb7344068fb2ea161482cd78fdccbbe921603271cd60aaaec5964"
if /i "%PROCESSOR_ARCHITECTURE%"=="ARM64" set "PA=arm64"
if /i "%PROCESSOR_ARCHITECTURE%"=="ARM64" set "PSUM=e3468b4af2bec7dd6390a271f347213b1a18658b0bf33a9d2b73554a2fba536e"
if /i "%PROCESSOR_ARCHITECTURE%"=="x86" if not defined PROCESSOR_ARCHITEW6432 goto byhand
echo.
echo   Hjelperen trenger Python. Den kan hente det fra python.org (12 MB) og legge det i denne mappen.
echo   Ingenting installeres i Windows.
echo.
echo   The helper needs Python. It can fetch it from python.org (12 MB) and put it in this folder.
echo   Nothing is installed in Windows.
echo.
choice /c JYN /n /m "  Hente? J = ja, N = nei / Fetch? Y = yes, N = no: "
if errorlevel 3 goto byhand
echo.
echo   Henter / Fetching ...
rem What an earlier attempt left. A folder without python.exe would be in the way of the new one
if exist "python" rmdir /s /q "python"
if exist "python-new" rmdir /s /q "python-new"
mkdir "python-new" || goto readonly
set "PURL=https://www.python.org/ftp/python/%PV%/python-%PV%-embed-%PA%.zip"
"%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -NonInteractive -Command "$ErrorActionPreference = 'Stop'; $ProgressPreference = 'SilentlyContinue'; [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -UseBasicParsing -UserAgent 'Mozilla/5.0' -Uri $env:PURL -OutFile 'python-new\python.zip'; if ((Get-FileHash -Algorithm SHA256 -LiteralPath 'python-new\python.zip').Hash -ne $env:PSUM) { throw 'The file is not the one that was expected.' }; Expand-Archive -LiteralPath 'python-new\python.zip' -DestinationPath 'python-new\files'"
if errorlevel 1 goto failed
move "python-new\files" "python" >nul || goto failed
rmdir /s /q "python-new"
if not exist "%OWN%" goto failed

:own
"%OWN%" -I -B -X utf8 helper.py %*
goto end
:launcher
py -3 -I -B -X utf8 helper.py %*
goto end
:system
python -I -B -X utf8 helper.py %*
goto end

:unpack
echo.
echo   Pakk ut hele zip-filen foerst: hoeyreklikk paa den, "Pakk ut alle". Start saa denne filen i den nye mappen.
echo   Unpack the whole zip first: right click on it, "Extract All". Then start this file in the new folder.
goto end
:readonly
echo.
echo   Flytt hele mappen til Dokumenter, og start filen paa nytt der. Her faar hjelperen ikke lagre noe.
echo   Move the whole folder to Documents, and start the file again there. The helper is not allowed to save anything here.
goto end
:failed
if exist "python-new" rmdir /s /q "python-new"
echo.
echo   Det gikk ikke. / It did not work.
:byhand
echo.
echo   Hent Python her, installer det, og start denne filen igjen:
echo   Get Python here, install it, and start this file again:
echo     https://www.python.org/downloads/
:end
echo.
pause
