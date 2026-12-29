"""Evidence upload validation (format/size only, never authenticity or malware verification)."""
from pathlib import Path
import hashlib

MAX_FILE = 25 * 1024 * 1024
MAX_TOTAL = 50 * 1024 * 1024
MIME = {
    ".png":"image/png", ".jpg":"image/jpeg", ".jpeg":"image/jpeg", ".webp":"image/webp",
    ".mp4":"video/mp4", ".mov":"video/quicktime", ".webm":"video/webm",
    ".pdf":"application/pdf", ".txt":"text/plain",
}
EXTENSIONS = [x[1:] for x in MIME]

def validate_documents(files):
    """Input (filename, bytes), output normalized metadata and content."""
    files = list(files or [])
    if len(files)>5: raise ValueError("Attach at most five proof files.")
    out=[];total=0;hashes=set()
    for name,raw in files:
        name=Path(str(name).replace("\\","/")).name
        ext=Path(name).suffix.lower()
        if ext not in MIME:raise ValueError("Unsupported proof format. Use JPG, PNG, WEBP, MP4, MOV, WEBM, PDF or TXT.")
        if not isinstance(raw,(bytes,bytearray)) or not raw:raise ValueError("Empty proof file.")
        raw=bytes(raw);total+=len(raw)
        if len(raw)>MAX_FILE or total>MAX_TOTAL:raise ValueError("Proof files must be at most 25 MB each and 50 MB together.")
        # Shallow signature checks are only a file-format guard; uploaded content is never executed.
        valid=(
            (ext==".png" and raw.startswith(b"\x89PNG\r\n\x1a\n")) or
            (ext in (".jpg",".jpeg") and raw.startswith(b"\xff\xd8\xff")) or
            (ext==".webp" and raw[:4]==b"RIFF" and raw[8:12]==b"WEBP") or
            (ext in (".mp4",".mov") and raw[4:8] in (b"ftyp",b"moov",b"mdat",b"wide",b"free")) or
            (ext==".webm" and raw.startswith(b"\x1a\x45\xdf\xa3")) or
            (ext==".pdf" and raw.startswith(b"%PDF-")) or
            (ext==".txt" and b"\x00" not in raw)
        )
        if not valid:raise ValueError(f"{name}: content does not match the selected proof format.")
        digest=hashlib.sha256(raw).hexdigest()
        if digest in hashes:raise ValueError("The same proof was attached more than once.")
        hashes.add(digest)
        out.append((name[:180],MIME[ext],len(raw),digest,raw))
    return out
