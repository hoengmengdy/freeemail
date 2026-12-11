# MailBox Hub - one-time local development setup (Windows PowerShell 5.1+).
# Run from the repository root:   powershell -ExecutionPolicy Bypass -File scripts\dev-setup.ps1
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    $secret = { python -c "import secrets; print(secrets.token_urlsafe(48))" }
    $content = Get-Content ".env" -Raw
    $content = $content -replace "(?m)^SECRET_KEY=.*$", ("SECRET_KEY=" + (& $secret))
    $content = $content -replace "(?m)^JWT_SECRET_KEY=.*$", ("JWT_SECRET_KEY=" + (& $secret))
    $content = $content -replace "(?m)^SETUP_TOKEN=.*$", ("SETUP_TOKEN=" + (& $secret))
    $content = $content -replace "(?m)^JWT_COOKIE_SECURE=.*$", "JWT_COOKIE_SECURE=false"
    $content = $content -replace "(?m)^CORS_ORIGINS=.*$", "CORS_ORIGINS=http://localhost:5173"
    $content = $content -replace "(?m)^DATABASE_URL=.*$", "DATABASE_URL=postgresql+psycopg://mailbox:mailbox@localhost:5432/mailbox_hub"
    Set-Content ".env" $content -Encoding utf8
    Write-Host "Created .env with fresh secrets. Your SETUP_TOKEN is in .env." -ForegroundColor Green
}

Write-Host "Installing backend dependencies..." -ForegroundColor Cyan
Push-Location backend
if (-not (Test-Path ".venv")) { python -m venv .venv }
& .\.venv\Scripts\python.exe -m pip install --upgrade pip | Out-Null
& .\.venv\Scripts\pip.exe install -r requirements-dev.txt
Pop-Location

Write-Host "Installing frontend dependencies..." -ForegroundColor Cyan
Push-Location frontend
npm install
Pop-Location

Write-Host "`nDone. Next steps:" -ForegroundColor Green
Write-Host "  1. Start PostgreSQL + Redis:  docker compose -f docker-compose.dev.yml up -d"
Write-Host "  2. Migrate the database:      cd backend; .\.venv\Scripts\flask.exe --app wsgi db upgrade"
Write-Host "  3. See README.md -> 'Run locally' for the backend, worker and frontend commands."
