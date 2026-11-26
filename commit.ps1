# Комітить і пушить усі зміни репозиторію одним запуском: .\commit.ps1 "що змінилось"
# або подвійним кліком по commit.bat, тоді опис змін спитає сам.
param([string]$Message)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [Text.Encoding]::UTF8
Set-Location $PSScriptRoot

if (-not $Message) { $Message = Read-Host "Опис змін" }
if (-not $Message) { Write-Host "Опис порожній, нічого не роблю"; exit 1 }

git add -A
if (-not (git diff --cached --name-only)) {
    # нових змін немає, але могли лишитись незапушені коміти з минулого разу
    if (git log --oneline "@{u}..HEAD") {
        Write-Host "Нових змін немає, пушу незапушені коміти:"; git log --oneline "@{u}..HEAD"
        git pull -q --rebase
        git push
        if ($LASTEXITCODE -ne 0) { Write-Host "Push не вдався"; exit 1 }
        Write-Host "Готово: $(git log -1 --format='%h %s')"
    } else { Write-Host "Змін немає" }
    exit 0
}
$files = git -c core.quotepath=false diff --cached --name-only --diff-filter=d

# великі файли й ключі в репозиторій не пускаю
$bad = @()
foreach ($f in $files) {
    if ((Test-Path $f) -and (Get-Item $f).Length -gt 50MB) { $bad += "${f}: більше 50 MB" }
    if ((Test-Path $f) -and (Select-String -Path $f -Pattern "hf_[A-Za-z0-9]{30,}|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}" -Quiet -ErrorAction SilentlyContinue)) { $bad += "${f}: схоже на токен" }
}
if ($bad) {
    git reset -q
    Write-Host "Не комічу:"; $bad | ForEach-Object { Write-Host "  $_" }
    exit 1
}

Write-Host "Файли в коміті:"; git diff --cached --stat
git commit -q -m $Message
git pull -q --rebase
git push
if ($LASTEXITCODE -ne 0) { Write-Host "Коміт є локально, але push не вдався. Запусти commit.bat ще раз після входу в GitHub"; exit 1 }
Write-Host "Готово: $(git log -1 --format='%h %s')"
