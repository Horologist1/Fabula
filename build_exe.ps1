# Genera dist\Fabula.exe: un único archivo con Python y Fábula dentro.
# Uso:  .\build_exe.ps1
.venv\Scripts\pyinstaller --onefile --windowed --name Fabula --noconfirm `
  --paths src `
  --icon assets/fabula.ico `
  --add-data "src/fabula/views/static;fabula/views/static" `
  --collect-submodules uvicorn `
  src/fabula/__main__.py
