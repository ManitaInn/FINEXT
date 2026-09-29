$base = "C:\Users\USER\Downloads\FINEXT"

Start-Process powershell -ArgumentList @(
  "-NoExit",
  "-Command",
  "cd '$base\backend'; .\venv\Scripts\Activate.ps1; uvicorn app.main:app --reload"
)

Start-Process powershell -ArgumentList @(
  "-NoExit",
  "-Command",
  "cd '$base\frontend'; npm install; npm run dev"
)