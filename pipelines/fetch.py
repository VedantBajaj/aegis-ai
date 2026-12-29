"""Download only approved snapshots. Keep local originals outside Docker builds and Git."""
import hashlib
import io
import json
import pathlib
import urllib.request
import zipfile

ROOT = pathlib.Path(__file__).resolve().parent
SOURCES = json.loads((ROOT / "sources.json").read_text(encoding="utf8"))


# Fail before publication when a publisher changes the underlying bytes.
def validate(data, source):
    if hashlib.sha256(data).hexdigest() != source["sha256"]:
        raise ValueError(f"Unrecognized revision of {source['file']}. Review the source and license first.")


# Read the two POS members from one download. Never extract arbitrary archive paths.
def fetch():
    folder = ROOT.parent / "artifacts/phase3/incoming"
    folder.mkdir(parents=True, exist_ok=True)
    downloads = {}
    for source in SOURCES:
        path = folder / source["file"]
        if path.exists():
            validate(path.read_bytes(), source)
        else:
            url = source["url"]
            if url not in downloads:
                with urllib.request.urlopen(url, timeout=90) as response:
                    downloads[url] = response.read(64 * 1024 * 1024)
            data = downloads[url]
            if "member" in source:
                with zipfile.ZipFile(io.BytesIO(data)) as archive:
                    data = archive.read(source["member"])
            validate(data, source)
            with path.open("xb") as stream:
                stream.write(data)
        print("Verified", path.name, source["doi"], source["license"])


if __name__ == "__main__":
    fetch()
