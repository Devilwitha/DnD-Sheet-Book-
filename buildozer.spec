[app]
title = DnD Lokal
package.name = dndlocal
package.domain = ch.bollisoft
source.dir = .
source.include_exts = py,png,jpg,kv,db,json,txt,ttf
source.exclude_dirs = tests,scripts,server,recipes,.github,.git,.venv,venv,.delegate,.local-tools,.test-output,.pytest_cache,build,dist,bin,__pycache__
source.exclude_patterns = requirements*.txt
version.regex = ^([0-9]+\.[0-9]+\.[0-9]+)
version.filename = %(source.dir)s/version.txt
# psutil fehlt bewusst: python-for-android hat kein Rezept dafür, pip würde es für den
# Build-Rechner kompilieren. Lokale Adressen liefert auf Android ifaddr (utils/network_setup.py).
# Eigene Rezepte unter recipes/: Pillow 9.5.0, zeroconf 0.147.0 (reines Python), ifaddr, reportlab.
requirements = python3,kivy==2.3.1,filetype==1.2.0,pyjnius,android,zeroconf==0.147.0,ifaddr==0.2.0,sqlite3,segno==1.6.6,Pillow==9.5.0,reportlab,charset-normalizer,certifi
icon.filename = %(source.dir)s/logo/logo.png
presplash.filename = %(source.dir)s/logo/logo.png
orientation = portrait,landscape,portrait-reverse,landscape-reverse
fullscreen = 0
android.permissions = INTERNET,ACCESS_NETWORK_STATE,ACCESS_WIFI_STATE,CHANGE_WIFI_MULTICAST_STATE,CAMERA,REQUEST_INSTALL_PACKAGES
android.api = 33
android.minapi = 21
android.ndk = 25b
android.ndk_api = 21
android.accept_sdk_license = True
android.add_src = android_src
android.add_activities = ch.bollisoft.dndlocal.scan.QrScanActivity
android.gradle_dependencies = com.google.zxing:core:3.5.4
android.add_compile_options = "sourceCompatibility = 1.8", "targetCompatibility = 1.8"
android.manifest.orientation = sensor
android.archs = arm64-v8a

# Release-Builds als APK (nicht AAB), damit die App sich selbst aktualisieren kann.
# Signiert wird mit den Umgebungsvariablen P4A_RELEASE_* (siehe README).
android.release_artifact = apk
android.allow_backup = False
p4a.branch = v2024.01.21
p4a.bootstrap = sdl2
p4a.local_recipes = recipes
# Klapp-Handys (Galaxy Z Fold): Aktivität überlebt Bildschirm- und Dichtewechsel, siehe scripts/p4a_hook.py.
p4a.hook = ./scripts/p4a_hook.py

[buildozer]
log_level = 2
warn_on_root = 1
