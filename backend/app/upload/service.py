from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile

from .repository import UploadRepository, upload_metadata
from .schemas import UploadedFileResult

ALLOWED_TYPES = {
    "application/pdf": ".pdf",
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/gif": ".gif",
    "image/webp": ".webp",
    "image/heic": ".heic",
    "image/heif": ".heif",
}
_SIGNATURES = {
    "application/pdf": (b"%PDF-",),
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/gif": (b"GIF87a", b"GIF89a"),
    "image/webp": (b"RIFF",),
    "image/heic": (),
    "image/heif": (),
}


class UploadValidationError(ValueError):
    pass


class UploadService:
    def __init__(
        self, repository: UploadRepository, storage_dir: Path,
        max_file_size_bytes: int = 10 * 1024 * 1024,
        max_files: int = 10,
    ) -> None:
        self.repository = repository
        self.storage_dir = Path(storage_dir)
        self.max_file_size_bytes = max_file_size_bytes
        self.max_files = max_files

    async def store_many(self, files: list[UploadFile]) -> list[UploadedFileResult]:
        if not files:
            raise UploadValidationError("Envie ao menos um arquivo.")
        if len(files) > self.max_files:
            raise UploadValidationError(f"Limite de {self.max_files} arquivos por envio.")

        results = []
        for upload in files:
            results.append(await self._store_one(upload))
        return results

    async def _store_one(self, upload: UploadFile) -> UploadedFileResult:
        content_type = (upload.content_type or "").lower().split(";", 1)[0].strip()
        if content_type not in ALLOWED_TYPES:
            raise UploadValidationError("Tipo não permitido; envie imagem ou PDF.")
        original_name = Path((upload.filename or "arquivo").replace("\\", "/")).name
        if not original_name or original_name in {".", ".."}:
            original_name = "arquivo" + ALLOWED_TYPES[content_type]

        file_id = str(uuid4())
        destination_dir = self.storage_dir / file_id[:2]
        destination = destination_dir / f"{file_id}{ALLOWED_TYPES[content_type]}"
        size = 0
        first_chunk = b""
        try:
            destination_dir.mkdir(parents=True, exist_ok=True)
            with destination.open("xb") as target:
                while chunk := await upload.read(64 * 1024):
                    if not first_chunk:
                        first_chunk = chunk[:16]
                    size += len(chunk)
                    if size > self.max_file_size_bytes:
                        raise UploadValidationError(
                            f"Arquivo excede o limite de {self.max_file_size_bytes} bytes."
                        )
                    target.write(chunk)
            if size == 0:
                raise UploadValidationError("Arquivo vazio não é permitido.")
            if not self._matches_signature(content_type, first_chunk):
                raise UploadValidationError("Conteúdo do arquivo não corresponde ao tipo informado.")
            created_at = datetime.now(timezone.utc)
            self.repository.create(upload_metadata(
                upload_id=file_id,
                filename=original_name,
                content_type=content_type,
                size_bytes=size,
                stored_path=str(destination),
                created_at=created_at,
            ))
        except Exception:
            destination.unlink(missing_ok=True)
            try:
                destination_dir.rmdir()
            except OSError:
                pass
            raise
        finally:
            await upload.close()
        return UploadedFileResult(
            id=file_id, filename=original_name, content_type=content_type,
            size_bytes=size, status="stored", created_at=created_at,
        )

    @staticmethod
    def _matches_signature(content_type: str, header: bytes) -> bool:
        if content_type in {"image/heic", "image/heif"}:
            return header[4:8] == b"ftyp" and header[8:12] in {
                b"heic", b"heix", b"hevc", b"hevx", b"mif1", b"msf1", b"heif"
            }
        signatures = _SIGNATURES[content_type]
        if content_type == "image/webp":
            return header.startswith(b"RIFF") and header[8:12] == b"WEBP"
        return any(header.startswith(signature) for signature in signatures)
