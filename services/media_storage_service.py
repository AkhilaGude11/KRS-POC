from pathlib import Path

MEDIA_ROOT = Path(__file__).resolve().parent.parent / "media"


def get_media_directory(document_id, version_id):
    media_dir = MEDIA_ROOT / document_id / version_id
    media_dir.mkdir(parents=True, exist_ok=True)
    return media_dir


def save_binary_media(media_dir, filename, data):
    file_path = Path(media_dir) / filename
    file_path.write_bytes(data)
    return str(file_path.relative_to(MEDIA_ROOT)).replace("\\", "/")


def get_media_root():
    MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
    return MEDIA_ROOT
