שביל אופליין v2 – מפות קוד פתוח + 56 מפות שביל ישראל + עמוד ענן + ITM באופליין
==============================================================================

מה חדש בגרסה 2?
1. מסד נתונים מרחבי מקומי data/pois.sqlite עם אינדוקס R-Tree וחיפוש טקסט מלא בעברית (FTS5)
   (מתאים לשימוש ישיר גם באפליקציות Flutter / Android / iOS).
2. כלי סנכרון אופליין (sync_offline_data.py + sync_windows.bat / sync_mac_linux.sh):
   - שליפת נקודות עניין מאתר עמוד ענן (--amudanan) ומ-OpenStreetMap (--osm)
   - ייבוא ישיר של קבצי KML / GPX / JSON (כולל יצוא מעמוד ענן) (--import-file)
   - הורדת אריחי מפה מראש לתיקיית tiles/ (--tiles)
   - הורדת Leaflet מקומית ל-vendor/leaflet/ לעבודה מנותקת לחלוטין ללא CDN (--vendor)
3. באפליקציית הווב (index.html):
   - תמיכה מלאה ברשת ישראל החדשה (ITM / EPSG:2039) + קפיצה ישירה לכל נ.צ.
   - הורדת אריחי מפה לאזור המוצג ישירות מתוך הדפדפן/הנייד לזיכרון האופליין
   - סינון לפי מקור (עמוד ענן / OSM / מובנה / אישי), קישור מהיר לדף עמוד ענן וייבוא KML
   - כל 56 מפות שביל ישראל מובנות בפנים (maps/full/ + maps/thumb/) ללא שום מסך העלאה.

הפעלה מהירה:
- לחיצה כפולה על index.html לפתיחה מיידית.
- להפעלה עם Service Worker / אופליין Cache / PWA:
  Windows: run_windows.bat  |  Mac/Linux: ./run_mac_linux.sh
- לסנכרון נקודות מעמוד ענן ו-OSM והורדת Leaflet מקומי:
  Windows: sync_windows.bat |  Mac/Linux: ./sync_mac_linux.sh
