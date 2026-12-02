"""Compare ZIP entry methods using fixed data in memory; no files are extracted."""
import io
import json
import zipfile


def main():
    payload = b"repeat-this-line\n" * 100
    for method in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", compression=method) as archive:
            archive.writestr("sample.txt", payload)
        with zipfile.ZipFile(io.BytesIO(buffer.getvalue())) as archive:
            info = archive.getinfo("sample.txt")
            restored = archive.read("sample.txt")
            assert restored == payload
            print(json.dumps({
                "method": info.compress_type,
                "original_bytes": info.file_size,
                "entry_bytes": info.compress_size,
                "archive_bytes": len(buffer.getvalue()),
                "identical": restored == payload,
            }))


if __name__ == "__main__":
    main()
