import tempfile
from pathlib import Path


def temp_db_path():
    folder = tempfile.TemporaryDirectory()
    path = Path(folder.name) / "timekanban.sqlite"
    return folder, path
