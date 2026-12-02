שבילון – מדריך כיס לשביל ישראל, עם Organic Maps
====================================================

אתר: https://amitzaitman.github.io/shvilon/

מה יש כאן
- 56 מקטעי השביל: שם, אורך, נקודות התחלה וסיום.
- קו המסלול עצמו על מפה חיה (Israel Hiking Map / OpenStreetMap / OpenTopoMap).
- נקודות עניין (מים, חניוני לילה, תצפיות, הצטיידות) + נקודות אישיות, נ.צ. ברשת ישראל.
- חיבור ל-Organic Maps: פתיחת כל מקטע או נקודה באפליקציה, וייבוא המסלול אליה.

Organic Maps
- gpx/shvilon-trail.kml – 56 המקטעים כמסלולים.
- gpx/shvilon-water.kml, -springs, -camps, -supply, -views, -sites – נקודות לפי סוג; כל קובץ נכנס כרשימה נפרדת בצבע משלה.
- gpx/shvilon-NN.gpx   – מקטע בודד.
המפות עצמן (אופליין) נמצאות ב-Organic Maps: מתקינים, מורידים את מפת ישראל, ומייבאים את הקובץ.

מקורות ורישוי
- מסלול השביל: © תורמי OpenStreetMap, רישיון ODbL (relation 282071). https://www.openstreetmap.org/copyright
- החלוקה ל-56 מקטעים לפי אורכי המקטעים; גבולות המקטעים מקורבים (עד כ-1.5 ק"מ).
- האתר אינו כולל מפות סרוקות.

קבצים
- index.html, sw.js, manifest.webmanifest – האפליקציה (PWA).
- app_data.js, trail_data.js, maps_manifest.json, pois.json – הנתונים.
- vendor/leaflet – ספריית המפה, מקומית.
- sync_offline_data.py – סנכרון נקודות מעמוד ענן / OSM (אופציונלי, מהמחשב).
