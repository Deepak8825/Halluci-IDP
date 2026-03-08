Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser -Force

# main.py lives in the subfolder
Set-Location -Path "D:\Halluci\hallucination_framework"

# Activate existing venv
& ".\venv\Scripts\Activate.ps1"

# Start the server
uvicorn main:app --reload --port 8000
