# Run from a Windows checkout with Python 3.12 and internet access.
$ErrorActionPreference = "Stop"
Push-Location $PSScriptRoot
try {
    $python = Join-Path $PSScriptRoot ".venv-voice\Scripts\python.exe"
    if (!(Test-Path -LiteralPath $python)) {
        py -3.12 -m venv .venv-voice
        if ($LASTEXITCODE) { throw "Python 3.12 environment creation failed." }
    }
    & $python -m pip install -r requirements.txt faster-whisper
    if ($LASTEXITCODE) { throw "Could not install dependencies. Check internet access." }
    & $python -c "from huggingface_hub import snapshot_download; snapshot_download('Systran/faster-whisper-base', local_dir='models/whisper-base')"
    if ($LASTEXITCODE) { throw "Speech model download failed." }
    $env:REPAIRFLOW_WHISPER_DIR = Join-Path $PSScriptRoot "models\whisper-base"
    & $python -c "from faster_whisper import WhisperModel; from repair_agent.voice import speak, transcribe; m=WhisperModel('models/whisper-base',device='cpu',compute_type='int8',local_files_only=True); t=transcribe(m,speak('My washing machine is leaking near the blue gate.'),'en'); print('Transcript:',t); raise SystemExit(0 if 'blue' in t.lower() and 'gate' in t.lower() else 1)"
    if ($LASTEXITCODE) { throw "Speech check failed. Check the Windows English voice and model files." }
    Write-Host "English speech check passed. Open Custom and record a fictional reply."
    & $python -m streamlit run app.py --server.address 127.0.0.1 --server.port 8502
} finally {
    Pop-Location
}
