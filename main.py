# -*- coding: utf-8 -*-
"""
פורטל האינטרנט שלי - My Internet Portal
A simple, accessible website launcher for elderly users.
Uses pywebview for a native Windows window.
"""

import os
import sys
import json
import glob
import hashlib
import webbrowser
import configparser
import urllib.parse
import re
import threading
import subprocess
from html.parser import HTMLParser
from pathlib import Path
from http.server import HTTPServer, SimpleHTTPRequestHandler
from urllib.parse import parse_qs

import requests
import webview


VERSION = "1.0.0"

# GitHub raw URL for version checking (update with your actual repo)
GITHUB_RAW_BASE = "https://raw.githubusercontent.com/user/web-portal/main"


# ---------- Paths ----------

def get_desktop_path():
    """Get the Windows Desktop path reliably, including OneDrive and Hebrew paths."""
    userprofile = os.environ.get("USERPROFILE", "")
    try:
        import ctypes.wintypes
        CSIDL_DESKTOPDIRECTORY = 0x0010
        buf = ctypes.create_unicode_buffer(ctypes.wintypes.MAX_PATH)
        ctypes.windll.shell32.SHGetFolderPathW(None, CSIDL_DESKTOPDIRECTORY, None, 0, buf)
        if buf.value and os.path.isdir(buf.value):
            return buf.value
    except Exception:
        pass
    desktop = os.path.join(userprofile, "Desktop")
    if os.path.isdir(desktop):
        return desktop
    return desktop


def get_data_path():
    """Get the app's own data directory for storing bookmarks JSON."""
    if getattr(sys, 'frozen', False):
        base = os.path.dirname(sys.executable)
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    data_dir = os.path.join(base, "data")
    os.makedirs(data_dir, exist_ok=True)
    return data_dir


def get_cache_path():
    """Get the cache directory for preview images."""
    cache_dir = os.path.join(get_data_path(), "cache")
    os.makedirs(cache_dir, exist_ok=True)
    return cache_dir


def get_app_dir():
    """Get the app's base directory."""
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


BOOKMARKS_FILE = os.path.join(get_data_path(), "bookmarks.json")
STATS_FILE = os.path.join(get_data_path(), "stats.json")
HIDDEN_FILE = os.path.join(get_data_path(), "hidden.json")


# ---------- Bookmark Storage ----------

def load_bookmarks():
    if os.path.exists(BOOKMARKS_FILE):
        with open(BOOKMARKS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


def save_bookmarks(bookmarks):
    with open(BOOKMARKS_FILE, "w", encoding="utf-8") as f:
        json.dump(bookmarks, f, ensure_ascii=False, indent=2)


# ---------- Hidden Sites ----------

def load_hidden():
    if os.path.exists(HIDDEN_FILE):
        try:
            with open(HIDDEN_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            pass
    return []


def save_hidden(hidden):
    with open(HIDDEN_FILE, "w", encoding="utf-8") as f:
        json.dump(hidden, f, ensure_ascii=False, indent=2)


def is_hidden(url):
    hidden = load_hidden()
    return url.rstrip("/").lower() in hidden


def hide_url(url):
    hidden = load_hidden()
    key = url.rstrip("/").lower()
    if key not in hidden:
        hidden.append(key)
        save_hidden(hidden)


def unhide_url(url):
    hidden = load_hidden()
    key = url.rstrip("/").lower()
    hidden = [h for h in hidden if h != key]
    save_hidden(hidden)


# ---------- Click Stats ----------

def load_stats():
    if os.path.exists(STATS_FILE):
        try:
            with open(STATS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, IOError):
            pass
    return {}


def save_stats(stats):
    with open(STATS_FILE, "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)


def increment_click(url):
    stats = load_stats()
    key = url.rstrip("/").lower()
    stats[key] = stats.get(key, 0) + 1
    save_stats(stats)
    return stats[key]


def get_click_count(url):
    stats = load_stats()
    key = url.rstrip("/").lower()
    return stats.get(key, 0)


# ---------- Chrome Bookmarks ----------

def get_browser_bookmarks_paths():
    """Find Bookmarks JSON files for Chrome and Edge."""
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    if not local_app_data:
        return []
    candidates = [
        os.path.join(local_app_data, "Google", "Chrome", "User Data", "Default", "Bookmarks"),
        os.path.join(local_app_data, "Microsoft", "Edge", "User Data", "Default", "Bookmarks"),
    ]
    return [p for p in candidates if os.path.exists(p)]


def _extract_chrome_urls(node, results):
    """Recursively extract bookmarks from Chrome's JSON tree."""
    if node.get("type") == "url":
        url = node.get("url", "")
        name = node.get("name", "")
        if url.startswith(("http://", "https://")):
            results.append({"name": name, "url": url})
    for child in node.get("children", []):
        _extract_chrome_urls(child, results)


def sync_browser_bookmarks():
    """Import new Chrome & Edge bookmarks into our bookmarks list. Returns count of new imports."""
    paths = get_browser_bookmarks_paths()
    if not paths:
        return 0

    browser_entries = []
    for bpath in paths:
        try:
            with open(bpath, "r", encoding="utf-8") as f:
                data = json.load(f)
            roots = data.get("roots", {})
            for key in roots:
                if isinstance(roots[key], dict):
                    _extract_chrome_urls(roots[key], browser_entries)
        except (json.JSONDecodeError, IOError):
            continue

    bookmarks = load_bookmarks()
    existing_urls = {b["url"].rstrip("/").lower() for b in bookmarks}
    hidden = set(load_hidden())
    imported = 0
    for entry in browser_entries:
        normalized = entry["url"].rstrip("/").lower()
        if normalized not in existing_urls and normalized not in hidden:
            bookmarks.append({"name": entry["name"], "url": entry["url"]})
            existing_urls.add(normalized)
            imported += 1

    if imported > 0:
        save_bookmarks(bookmarks)
    return imported


# ---------- .url File Handling ----------

def parse_url_file(filepath):
    """Parse a Windows .url shortcut file."""
    try:
        raw = Path(filepath).read_bytes()
        text = None
        for enc in ("utf-8-sig", "utf-8", "cp1255", "latin-1"):
            try:
                text = raw.decode(enc)
                break
            except (UnicodeDecodeError, ValueError):
                continue
        if not text:
            return None
        for line in text.splitlines():
            if line.strip().upper().startswith("URL="):
                return line.strip()[4:]
    except Exception:
        pass
    return None


def create_url_file(name, url, folder=None):
    target_dir = folder or get_desktop_path()
    safe_name = re.sub(r'[<>:"/\\|?*]', '', name).strip()
    if not safe_name:
        safe_name = "bookmark"
    filepath = os.path.join(target_dir, f"{safe_name}.url")
    with open(filepath, "w", encoding="utf-8") as f:
        f.write("[InternetShortcut]\n")
        f.write(f"URL={url}\n")
    return filepath


# ---------- Favicon ----------

def get_favicon_url(site_url):
    try:
        parsed = urllib.parse.urlparse(site_url)
        domain = parsed.netloc or parsed.path.split("/")[0]
        domain = domain.replace("www.", "")
        return f"https://www.google.com/s2/favicons?sz=128&domain={domain}"
    except Exception:
        return ""


# ---------- OG Image / Preview ----------

class MetaTagParser(HTMLParser):
    """Lightweight HTML parser to extract og:image and twitter:image meta tags."""

    def __init__(self):
        super().__init__()
        self.preview_url = None

    def handle_starttag(self, tag, attrs):
        if tag != "meta" or self.preview_url:
            return
        attrs_dict = {k.lower(): v for k, v in attrs}
        prop = attrs_dict.get("property", "").lower()
        name = attrs_dict.get("name", "").lower()
        content = attrs_dict.get("content", "")
        if content and prop in ("og:image", "twitter:image"):
            self.preview_url = content
        elif content and name in ("og:image", "twitter:image"):
            self.preview_url = content


def fetch_preview_image(url):
    """Fetch og:image for a URL, download and cache it. Returns local path or None."""
    try:
        url_hash = hashlib.md5(url.encode()).hexdigest()
        cache_dir = get_cache_path()
        cached_file = os.path.join(cache_dir, f"{url_hash}.jpg")

        # Return cached version if exists
        if os.path.exists(cached_file):
            return cached_file

        # Fetch the page HTML to find og:image
        resp = requests.get(url, timeout=5, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        })
        resp.raise_for_status()

        # Only parse first 50KB to find meta tags quickly
        html_snippet = resp.text[:50000]
        parser = MetaTagParser()
        parser.feed(html_snippet)

        if not parser.preview_url:
            return None

        image_url = parser.preview_url
        # Handle relative URLs
        if image_url.startswith("//"):
            image_url = "https:" + image_url
        elif image_url.startswith("/"):
            parsed = urllib.parse.urlparse(url)
            image_url = f"{parsed.scheme}://{parsed.netloc}{image_url}"

        # Download the image (max 2MB)
        img_resp = requests.get(image_url, timeout=5, stream=True, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        })
        img_resp.raise_for_status()

        content_length = int(img_resp.headers.get("content-length", 0))
        if content_length > 2 * 1024 * 1024:
            return None

        # Download in chunks, enforce 2MB limit
        data = b""
        for chunk in img_resp.iter_content(chunk_size=8192):
            data += chunk
            if len(data) > 2 * 1024 * 1024:
                return None

        if len(data) < 100:  # Too small to be a real image
            return None

        with open(cached_file, "wb") as f:
            f.write(data)

        return cached_file

    except Exception:
        return None


# ---------- Auto-Update ----------

def check_for_update():
    """Check GitHub for a newer version. Returns dict with update info."""
    try:
        resp = requests.get(f"{GITHUB_RAW_BASE}/version.txt", timeout=5)
        resp.raise_for_status()
        remote_version = resp.text.strip()
        if remote_version != VERSION:
            return {"available": True, "current": VERSION, "latest": remote_version}
        return {"available": False, "current": VERSION, "latest": remote_version}
    except Exception as e:
        return {"available": False, "current": VERSION, "error": str(e)}


def do_update():
    """Download new exe and create a swap script to replace current exe."""
    try:
        app_dir = get_app_dir()
        update_dir = os.path.join(app_dir, "_update")
        os.makedirs(update_dir, exist_ok=True)

        # Download new exe
        exe_url = f"{GITHUB_RAW_BASE}/dist/MyPortal.exe"
        resp = requests.get(exe_url, timeout=30, stream=True)
        resp.raise_for_status()

        new_exe_path = os.path.join(update_dir, "MyPortal_new.exe")
        with open(new_exe_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=8192):
                f.write(chunk)

        # Create swap batch script
        if getattr(sys, 'frozen', False):
            current_exe = sys.executable
        else:
            current_exe = os.path.join(app_dir, "MyPortal.exe")

        bat_path = os.path.join(update_dir, "update.bat")
        with open(bat_path, "w", encoding="utf-8") as f:
            f.write("@echo off\n")
            f.write("timeout /t 2 /nobreak >nul\n")
            f.write(f'copy /Y "{new_exe_path}" "{current_exe}"\n')
            f.write("if errorlevel 1 (\n")
            f.write(f'  start "" "{current_exe}"\n')
            f.write("  exit /b\n")
            f.write(")\n")
            f.write(f'start "" "{current_exe}"\n')
            f.write(f'rmdir /S /Q "{update_dir}"\n')

        # Run the batch script and exit
        subprocess.Popen(
            ["cmd", "/c", bat_path],
            creationflags=subprocess.CREATE_NO_WINDOW
        )

        return {"success": True, "message": "מתחיל עדכון... האפליקציה תיפתח מחדש."}

    except Exception as e:
        return {"success": False, "message": f"שגיאה בעדכון: {str(e)}"}


# ---------- API class exposed to JS via pywebview ----------

class Api:
    def get_sites(self):
        # Auto-sync Chrome & Edge bookmarks on every load
        sync_browser_bookmarks()
        bookmarks = load_bookmarks()
        stats = load_stats()
        for b in bookmarks:
            b["icon"] = get_favicon_url(b["url"])
            key = b["url"].rstrip("/").lower()
            b["clicks"] = stats.get(key, 0)
        # Sort by clicks descending
        bookmarks.sort(key=lambda b: b["clicks"], reverse=True)
        return bookmarks

    def scan_desktop_shortcuts(self):
        desktop = get_desktop_path()
        bookmarks = load_bookmarks()
        existing_urls = {b["url"].rstrip("/").lower() for b in bookmarks}
        imported = 0
        for filepath in glob.glob(os.path.join(desktop, "*.url")):
            url = parse_url_file(filepath)
            if url and url.rstrip("/").lower() not in existing_urls:
                name = Path(filepath).stem
                bookmarks.append({"name": name, "url": url})
                existing_urls.add(url.rstrip("/").lower())
                imported += 1
        if imported > 0:
            save_bookmarks(bookmarks)
        return imported

    def add_site(self, name, url):
        url = url.strip()
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        name = name.strip()
        if not name:
            parsed = urllib.parse.urlparse(url)
            name = parsed.netloc.replace("www.", "")
        bookmarks = load_bookmarks()
        for b in bookmarks:
            if b["url"].rstrip("/").lower() == url.rstrip("/").lower():
                return {"success": False, "message": "האתר הזה כבר קיים ברשימה"}
        bookmarks.append({"name": name, "url": url})
        save_bookmarks(bookmarks)
        return {"success": True, "message": "האתר נוסף בהצלחה!"}

    def hide_site(self, url):
        """Hide a site (soft delete). It won't come back from browser sync."""
        hide_url(url)
        bookmarks = load_bookmarks()
        bookmarks = [b for b in bookmarks if b["url"].rstrip("/").lower() != url.rstrip("/").lower()]
        save_bookmarks(bookmarks)
        return {"success": True}

    def get_hidden_sites(self):
        """Return list of hidden URLs for the restore/trash view."""
        return load_hidden()

    def restore_site(self, url):
        """Restore a hidden site so it reappears on next sync."""
        unhide_url(url)
        return {"success": True}

    def open_site(self, url):
        increment_click(url)
        webbrowser.open(url)
        return True

    def update_site_name(self, url, new_name):
        bookmarks = load_bookmarks()
        for b in bookmarks:
            if b["url"].rstrip("/").lower() == url.rstrip("/").lower():
                b["name"] = new_name.strip()
                break
        save_bookmarks(bookmarks)
        return {"success": True}

    def get_preview_image(self, url):
        """Fetch and cache og:image for a URL. Returns file path or empty string."""
        cached = fetch_preview_image(url)
        if cached:
            # Return as a file:/// URL for the webview
            return "file:///" + cached.replace("\\", "/")
        return ""

    def get_version(self):
        return VERSION

    def check_for_update(self):
        return check_for_update()

    def do_update(self):
        result = do_update()
        if result.get("success"):
            # Give time for the response to reach JS before quitting
            threading.Timer(1.0, lambda: os._exit(0)).start()
        return result


# ---------- Main ----------

def get_web_dir():
    if getattr(sys, 'frozen', False):
        # PyInstaller extracts --add-data files to sys._MEIPASS
        bundle_dir = getattr(sys, '_MEIPASS', os.path.dirname(sys.executable))
        return os.path.join(bundle_dir, "web")
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")


if __name__ == "__main__":
    api = Api()
    web_dir = get_web_dir()
    index_path = os.path.join(web_dir, "index.html")

    window = webview.create_window(
        title="הפורטל שלי",
        url=index_path,
        js_api=api,
        width=1200,
        height=800,
        min_size=(800, 600),
        text_select=False,
    )

    webview.start(debug=False)
