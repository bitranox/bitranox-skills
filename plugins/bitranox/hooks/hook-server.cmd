@echo off
rem hook-server.cmd - start the bitranox hook server (hook_server.py) for Claude Code on Windows.
rem
rem The plugin's .mcp.json names "${CLAUDE_PLUGIN_ROOT}/hooks/hook-server" with no extension;
rem Claude Code starts an MCP stdio server through cmd.exe, which applies PATHEXT and runs this
rem file. It runs run-python.sh with Git for Windows' bash.exe, never a bare "bash": on PATH that
rem can be WSL's bash in System32, and on a default install Git's bin dir is not on PATH at all.
rem Where bash.exe is looked for, in order:
rem   1. CLAUDE_CODE_GIT_BASH_PATH, the variable Claude Code itself reads to find Git Bash
rem   2. beside git.exe on PATH: <git dir>\..\bin\bash.exe, then <git dir>\..\..\bin\bash.exe
rem   3. the Git for Windows install dirs under ProgramFiles, ProgramFiles(x86), LOCALAPPDATA\Programs
rem No bash.exe: one stderr line naming the problem, exit 1 (the server shows as not connected).
rem No parenthesised blocks below: a "(x86)" inside an expanded path would end such a block early.
setlocal
set "HOOKS=%~dp0"
set "HOOKS=%HOOKS:\=/%"
set "BASH_EXE="
set "GIT_DIR_FOUND="
if defined CLAUDE_CODE_GIT_BASH_PATH if exist "%CLAUDE_CODE_GIT_BASH_PATH%" set "BASH_EXE=%CLAUDE_CODE_GIT_BASH_PATH%"
for %%G in (git.exe) do set "GIT_DIR_FOUND=%%~dp$PATH:G"
if not defined BASH_EXE if defined GIT_DIR_FOUND if exist "%GIT_DIR_FOUND%..\bin\bash.exe" set "BASH_EXE=%GIT_DIR_FOUND%..\bin\bash.exe"
if not defined BASH_EXE if defined GIT_DIR_FOUND if exist "%GIT_DIR_FOUND%..\..\bin\bash.exe" set "BASH_EXE=%GIT_DIR_FOUND%..\..\bin\bash.exe"
if not defined BASH_EXE if exist "%ProgramFiles%\Git\bin\bash.exe" set "BASH_EXE=%ProgramFiles%\Git\bin\bash.exe"
if not defined BASH_EXE if exist "%ProgramFiles(x86)%\Git\bin\bash.exe" set "BASH_EXE=%ProgramFiles(x86)%\Git\bin\bash.exe"
if not defined BASH_EXE if exist "%LOCALAPPDATA%\Programs\Git\bin\bash.exe" set "BASH_EXE=%LOCALAPPDATA%\Programs\Git\bin\bash.exe"
if not defined BASH_EXE goto :nobash
"%BASH_EXE%" "%HOOKS%run-python.sh" "%HOOKS%hook_server.py"
exit /b %ERRORLEVEL%
:nobash
>&2 echo hook-server.cmd: no bash.exe of Git for Windows found (CLAUDE_CODE_GIT_BASH_PATH, beside git on PATH, the Git install dirs); install Git for Windows or set CLAUDE_CODE_GIT_BASH_PATH
exit /b 1
