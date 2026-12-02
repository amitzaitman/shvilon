@echo off
chcp 65001 >nul
echo מפעיל את אפליקציית שביל אופליין על http://localhost:8080 ...
start "" "http://localhost:8080"
python -m http.server 8080
if errorlevel 1 (
  py -m http.server 8080
)
