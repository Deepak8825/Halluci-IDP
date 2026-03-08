Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope CurrentUser -Force

# main.py and requirements.txt live in the subfolder
Set-Location -Path "D:\Halluci\hallucination_framework"

# Create venv only if it does not already exist
if (-Not (Test-Path -Path "venv")) {
    Write-Host "Creating virtual environment..."
    python -m venv venv
} else {
    Write-Host "Virtual environment already exists, skipping creation."
}

# Activate
& ".\venv\Scripts\Activate.ps1"

# Install dependencies
pip install -r requirements.txt

# Start the server
uvicorn main:app --reload --port 8000
