$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$BackendPy = Join-Path $Root "backend\.venv\Scripts\python.exe"
$AiPy = Join-Path $Root ".ai-venv\Scripts\python.exe"

if (-not (Test-Path $BackendPy)) {
    throw "Missing backend venv: $BackendPy"
}
if (-not (Test-Path $AiPy)) {
    throw "Missing AI venv: $AiPy"
}

Write-Host "Ensuring AI models exist..."
& $AiPy (Join-Path $Root "ai-core\download_models.py")

Write-Host "Seeding demo database..."
& $BackendPy (Join-Path $Root "backend\scripts\seed_demo.py")

$LearningToken = (& $BackendPy (Join-Path $Root "backend\scripts\issue_service_token.py") --service ai-learning --minutes 240).Trim()
$ExamToken = (& $BackendPy (Join-Path $Root "backend\scripts\issue_service_token.py") --service ai-exam --minutes 240).Trim()

Write-Host "Starting Backend (http://127.0.0.1:8000)..."
$BackendProc = Start-Process -FilePath $BackendPy `
    -ArgumentList "-m", "uvicorn", "app.main:app", "--app-dir", (Join-Path $Root "backend"), "--host", "127.0.0.1", "--port", "8000" `
    -PassThru

Write-Host "Starting AI Server (http://127.0.0.1:8010)..."
$AiProc = Start-Process -FilePath $AiPy `
    -ArgumentList (Join-Path $Root "ai-core\ai_server.py"), `
        "--host", "127.0.0.1", "--port", "8010", `
        "--face-model", (Join-Path $Root "ai-core\models\face_landmarker.task"), `
        "--object-model", (Join-Path $Root "ai-core\models\yolo11n.onnx"), `
        "--backend-url", "http://127.0.0.1:8000", `
        "--learning-token", $LearningToken, `
        "--exam-token", $ExamToken `
    -PassThru

Write-Host "Starting Frontend (http://127.0.0.1:8080)..."
$FrontendProc = Start-Process -FilePath $BackendPy `
    -ArgumentList (Join-Path $Root "frontend\serve.py"), "--host", "127.0.0.1", "--port", "8080" `
    -PassThru

Write-Host ""
Write-Host "All services started:"
Write-Host "  Frontend: http://127.0.0.1:8080 (or http://localhost:8080)"
Write-Host "  Backend:  http://127.0.0.1:8000/api/v1/docs"
Write-Host "  AI Core:  http://127.0.0.1:8010/health"
Write-Host "Press Enter to stop all services..."
try {
    Read-Host | Out-Null
} finally {
    foreach ($p in @($FrontendProc, $AiProc, $BackendProc)) {
        if ($p -and -not $p.HasExited) {
            Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
        }
    }
    Write-Host "Stopped all local services."
}
