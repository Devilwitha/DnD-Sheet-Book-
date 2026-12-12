"""Geräteseite am PC. Inhalt und Aufbau wie ``ModelScreen`` (ui/model_screen.py);
mit psutil zeigt sie zusätzlich CPU-Auslastung und Akku."""
from ui.model_screen import DeviceInfoScreen


class SystemInfoScreen(DeviceInfoScreen):
    """Bildschirm zur Anzeige von Systeminformationen."""
