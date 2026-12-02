#!/usr/bin/env bash
cd "$(dirname "$0")"
echo "=== סנכרון נתוני אופליין (Leaflet מקומי + נקודות OSM + עמוד ענן) ==="
python3 sync_offline_data.py --vendor --osm --amudanan --region all
