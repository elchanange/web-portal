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
import webbrowser
import configparser
import urllib.parse
import re
import threading
from pathlib import Path
from http.server import HTTPServer, SimpleHTTPRequestHandler
from urllib.parse import parse_qs

import webview


# ---------- Paths ----------

def get_desktop_path():
    """Get the Windows Desktop path reliably, including OneDrive and Hebrew paths."""
    userprofile = os.environ.get("USERPROFILE", "")
    # Use the Windows Shell API to get the real desktop path
    try:
        import ctypes.wintypes
        CSIDL_DESKTOPDIRECTORY = 0x0010
        buf = ctypes.create_unicode_buffer(ctypes.wintypes.MAX_PATH)
        ctypes.windll.shell32.SHGetFolderPathW(None, CSIDL_DESKTOPDIRECTORY, None, 0, buf)
        if buf.value and os.path.isdir(buf.value):
            return buf.value
    except Exception:
        pass
    # Fallback: standard Desktop folder
    desktop = os.path.join(userprofile, "Desktop")
    if os.path.isdir(desktop):
        return desktop
    return candidates[0]


def get_data_path():
    """Get the app's own data directory for storing bookmarks JSON."""
    if getattr(sys, 'frozen', False):
        base = os.path.dirname(sys.executable)
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    data_dir = os.path.join(base, "data")
    os.makedirs(data_dir, exist_ok=True)
    return data_dir


BOOKMARKS_FILE = os.path.join(get_data_path(), "bookmarks.json")


# ---------- Bookmark Storage ----------

def load_bookmarks():
    if os.path.exists(BOOKMARKS_FILE):
        with open(BOOKMARKS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return []


def save_bookmarks(bookmarks):
    with open(BOOKMARKS_FILE, "w", encoding="utf-8") as f:
        json.dump(bookmarks, f, ensure_ascii=False, indent=2)


# ---------- .url File Handling ----------

def parse_url_file(filepath):
    """Parse a Windows .url shortcut file. Reads raw bytes to handle
    filenames and content with any encoding (Hebrew, etc.)."""
    try:
        raw = Path(filepath).read_bytes()
        # Try common encodings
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


# ---------- API class exposed to JS via pywebview ----------

class Api:
    def get_sites(self):
        bookmarks = load_bookmarks()
        for b in bookmarks:
            b["icon"] = get_favicon_url(b["url"])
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
        try:
            create_url_file(name, url)
        except Exception:
            pass
        return {"success": True, "message": "האתר נוסף בהצלחה!"}

    def delete_site(self, url):
        bookmarks = load_bookmarks()
        bookmarks = [b for b in bookmarks if b["url"].rstrip("/").lower() != url.rstrip("/").lower()]
        save_bookmarks(bookmarks)
        return {"success": True}

    def open_site(self, url):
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


# ---------- Main ----------

def get_web_dir():
    if getattr(sys, 'frozen', False):
        return os.path.join(os.path.dirname(sys.executable), "web")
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
