@echo off
chcp 65001 >nul
echo === סנכרון נתוני אופליין (Leaflet מקומי + נקודות OSM + עמוד ענן) ===
python sync_offline_data.py --vendor --osm --amudanan --region all
if errorlevel 1 (
  py sync_offline_data.py --vendor --osm --amudanan --region all
)
pause
