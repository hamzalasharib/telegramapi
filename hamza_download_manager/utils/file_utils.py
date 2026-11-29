import os, re, hashlib
from pathlib import Path
from urllib.parse import urlparse, unquote

CATEGORIES = {
    "Videos": {".mp4",".mkv",".avi",".mov",".webm",".flv",".wmv",".m4v",".mpg",".mpeg",".3gp"},
    "Music": {".mp3",".wav",".flac",".aac",".ogg",".m4a",".wma",".opus"},
    "Documents": {".pdf",".doc",".docx",".xls",".xlsx",".ppt",".pptx",".txt",".rtf",".odt",".csv",".epub"},
    "Programs": {".exe",".msi",".dmg",".pkg",".deb",".rpm",".apk",".appimage"},
    "Compressed": {".zip",".rar",".7z",".tar",".gz",".bz2",".xz",".iso"},
    "Images": {".jpg",".jpeg",".png",".gif",".bmp",".svg",".webp",".ico"},
}
def categorize(filename: str) -> str:
    ext = Path(filename).suffix.lower()
    for cat, exts in CATEGORIES.items():
        if ext in exts: return cat
    return "Other"
def filename_from_url(url: str, headers=None) -> str:
    if headers:
        cd = headers.get("Content-Disposition","")
        m = re.search(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)"?', cd)
        if m: return sanitize_filename(unquote(m.group(1)))
    name = unquote(Path(urlparse(url).path).name) or "download.bin"
    return sanitize_filename(name)
def sanitize_filename(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip().strip(".")
    return name[:200] or "download.bin"
def safe_path(directory: str, filename: str) -> Path:
    # Prevent path traversal
    base = Path(directory).resolve()
    target = (base / sanitize_filename(filename)).resolve()
    if base not in target.parents and target != base:
        raise ValueError("Invalid path")
    return target
def unique_path(path: Path) -> Path:
    if not path.exists(): return path
    stem, suffix, parent, i = path.stem, path.suffix, path.parent, 1
    while True:
        cand = parent / f"{stem} ({i}){suffix}"
        if not cand.exists(): return cand
        i += 1
def human_size(n) -> str:
    if n is None or n < 0: return "Unknown"
    for u in ["B","KB","MB","GB","TB"]:
        if n < 1024: return f"{n:.1f} {u}" if u!="B" else f"{int(n)} B"
        n /= 1024
    return f"{n:.1f} PB"
def human_speed(n) -> str: return human_size(n) + "/s"
def human_time(sec) -> str:
    if sec is None or sec == float("inf") or sec < 0: return "--:--"
    sec = int(sec)
    if sec < 60: return f"{sec}s"
    if sec < 3600: return f"{sec//60}m {sec%60}s"
    return f"{sec//3600}h {(sec%3600)//60}m"
def sha256_file(path, chunk=1024*1024) -> str:
    h = hashlib.sha256()
    with open(path,"rb") as f:
        while True:
            b = f.read(chunk)
            if not b: break
            h.update(b)
    return h.hexdigest()
def validate_url(url: str) -> bool:
    try:
        p = urlparse(url); return p.scheme in ("http","https") and bool(p.netloc)
    except Exception: return False
