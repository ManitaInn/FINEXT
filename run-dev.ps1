# Works from wherever the repository is cloned.
$base = $PSScriptRoot

# "python -m uvicorn" because Windows app control can block the venv's uvicorn.exe launcher.
Start-Process powershell -ArgumentList @(
  "-NoExit",
  "-Command",
  "cd '$base\backend'; .\venv\Scripts\Activate.ps1; python -m uvicorn app.main:app --reload"
)

Start-Process powershell -ArgumentList @(
  "-NoExit",
  "-Command",
  "cd '$base\frontend'; npm install; npm run dev"
)