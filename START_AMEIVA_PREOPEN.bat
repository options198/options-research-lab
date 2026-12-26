@echo off
setlocal
REM Private research; use only existing Moomoo access and authorized local recording.
REM No paid feed activation, no OpenAI, no automated model download.
set "AMEIVA_MOOMOO_EXISTING_RIGHTS=1"
set "AMEIVA_MOOMOO_AUTO_DISCOVERY=1"
set "AMEIVA_MOOMOO_SYMBOLS=SPY,QQQ"
set "AMEIVA_MOOMOO_ROTATING_WATCH=1"
set "AMEIVA_MOOMOO_CODES="
set "AMEIVA_ENABLE_OPTION_STREAM=0"
set "AMEIVA_OPRA_COLLECTION_APPROVED=0"
set "AMEIVA_OPRA_PREFLIGHT_APPROVED=0"
set "AMEIVA_ENABLE_LLM=0"
set "AMEIVA_ENABLE_LOCAL_LLM=1"
set "AMEIVA_OLLAMA_MODEL=qwen3:4b-instruct"
set "AMEIVA_ENABLE_WEB=0"
echo Start Moomoo OpenD and sign in before running this launcher.
echo Ollama is optional until installed. The readiness panel will report actual inference status.
echo To install the local model once: ollama pull qwen3:4b-instruct
call "%~dp0START_AMEIVA.bat"
exit /b %ERRORLEVEL%
