"""
Step 00 — Download the raw data from the UCI Machine Learning Repository (Pair A).

Only needed when data/raw/ is empty (new laptop, Streamlit Community Cloud).
The files are verified with SHA-256 checksums, so we know they are exactly the
files the whole project was built and checked on.

Source: Diabetes 130-US Hospitals for Years 1999-2008, UCI #296, doi:10.24432/C5230J

Writes: data/raw/diabetic_data.csv, data/raw/IDS_mapping.csv
Run   : python pipeline/00_download.py
"""
import hashlib
import io
import urllib.request
import zipfile

from common import RAW_DIR, RAW_DATA_FILE, RAW_MAPPING_FILE

UCI_URL = ("https://archive.ics.uci.edu/static/public/296/"
           "diabetes+130-us+hospitals+for+years+1999-2008.zip")

# SHA-256 of the files used for every result in this project
EXPECTED_SHA256 = {
    "diabetic_data.csv": "0689e7ec031237dc63031b938805c48377748761a3b26acab621567afa24df97",
    "IDS_mapping.csv": "f1bb82b471cb34649352597572c9b1fb00bd27f77b9f5a22a03dc3eb1039749e",
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    if RAW_DATA_FILE.exists() and RAW_MAPPING_FILE.exists():
        print("Raw files already present in data/raw/ — nothing to download.")
        return

    print(f"Downloading {UCI_URL} ...")
    with urllib.request.urlopen(UCI_URL, timeout=120) as response:
        archive = zipfile.ZipFile(io.BytesIO(response.read()))

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    for name, expected in EXPECTED_SHA256.items():
        content = archive.read(name)
        if sha256(content) != expected:
            raise ValueError(f"{name}: checksum does not match — the source file has changed")
        (RAW_DIR / name).write_bytes(content)
        print(f"  {name}: {len(content):,} bytes, checksum OK")


if __name__ == "__main__":
    main()
