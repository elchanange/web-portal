# הפורטל שלי - My Internet Portal

## Quick Setup (Development & Testing)

### 1. Create a virtual environment

```bash
cd C:\Users\elcha\web-portal
python -m venv venv
venv\Scripts\activate
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Run the app

```bash
python main.py
```

The app will open in a Chrome/Edge window. If neither is found, it opens in your default browser.

---

## Building a Standalone .exe

Run this single command from the project folder (with the venv activated):

```bash
pyinstaller --noconfirm --clean build.spec
```

The output will be in `dist\MyPortal\`. The executable is `dist\MyPortal\MyPortal.exe`.

### To create a TRUE single-file .exe (larger but simpler to distribute):

```bash
pyinstaller --noconfirm --onefile --noconsole --add-data "web;web" --name "MyPortal" main.py
```

The single .exe will be at `dist\MyPortal.exe`.

---

## How It Works

- **Home screen**: Shows a grid of large, colorful tiles for each saved website.
- **Click a tile**: Opens the website in your default browser (with a "Loading..." animation).
- **"הוסף אתר חדש" (Add new site)**: Opens a simple form to type a name and URL.
- **"סנכרון מקיצורים" (Sync shortcuts)**: Scans your Windows Desktop for `.url` shortcut files and imports them.
- **Delete**: Hover over a tile to see the ✕ button. Deleting requires holding the confirm button for 2 seconds (prevents accidental deletion).

## Data

- Bookmarks are stored in `data/bookmarks.json` next to the executable.
- When you add a site, a `.url` shortcut file is also created on your Desktop.
