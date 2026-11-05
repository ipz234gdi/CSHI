@echo off
rem Runs Gemma 4 E4B with the settings chosen in section 1.5 of the lab.
rem Change these paths if llama.cpp or the models are stored elsewhere.
set LLAMA=%USERPROFILE%\prism-llama\llama-server.exe
set MODELS=%USERPROFILE%\.lmstudio\models
set MODEL=%MODELS%\lmstudio-community\gemma-4-E4B-it-GGUF\gemma-4-E4B-it-Q4_K_M.gguf
set DRAFT=%MODELS%\unsloth\gemma-4-E4B-it-GGUF\mtp-gemma-4-E4B-it-Q8_0.gguf

"%LLAMA%" -m "%MODEL%" -a gemma-4-e4b --port 8081 -np 1 -c 4096 --spec-type draft-mtp -md "%DRAFT%" --spec-draft-n-max 2
