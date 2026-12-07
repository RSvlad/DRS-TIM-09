"""Zajednicki servis za slike. Koriste ga profil, lokacije, komentari i ulovi.

Slika se cuva u tabeli `images` (vidi `models/image.py`), a entitet koji je koristi cuva samo `image_id`.
Klijentu se vraca URL `/uploads/<id>` (`image_url`), koji servira `routes.py`.

Upotreba u ruti koja prima multipart formu (npr. izmena profila sa slikom):

    from app.modules.uploads import service as uploads

    file = request.files.get("image")            # FileStorage ili None ako slika nije poslata
    if file:
        uploads.set_image(user, file, current_user())   # snimi novu, zameni `user.image_id`, obrisi staru
    db.session.commit()                          # servis nikad ne radi commit, to radi ruta

    {"image_url": uploads.image_url(user.image_id)}     # None ako entitet nema sliku

Greske su `ApiError` (422 za neispravan tip ili praznu sliku, 413 za preveliku), pa ih ruta ne hvata.
Entitet koji koristi sliku dodaje kolonu `image_id` (FK na `images.id`, `ondelete="SET NULL"`, `nullable=True`).
"""
from __future__ import annotations

from typing import Any, Optional

from flask import current_app
from sqlalchemy import delete
from werkzeug.datastructures import FileStorage

from ...errors import ApiError, ValidationError
from ...extensions import db
from ...models.image import Image
from ...models.user import User

FILE_FIELD = "file"  # ime polja u multipart formi za samostalni upload (POST /uploads)

_SUPPORTED = "JPEG, PNG, GIF i WebP"


def _detect_type(data: bytes) -> Optional[str]:
    """Tip slike po potpisu (prvim bajtovima). Zaglavlje `Content-Type` koje salje klijent se ne uzima za istinito."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


def image_url(image_id: Optional[int]) -> Optional[str]:
    """Putanja slike za klijenta (klijent dodaje adresu engine-a), ili None kada slike nema."""
    return "/uploads/{}".format(image_id) if image_id else None


def save_image(file: Optional[FileStorage], owner: User) -> Image:
    """Proverava tip i velicinu i dodaje sliku u sesiju (flush, bez commit-a). Vraca `Image` sa popunjenim `id`."""
    if file is None or not file.filename:
        raise ValidationError(details={FILE_FIELD: "Izaberite sliku."})

    max_bytes = current_app.config["MAX_IMAGE_BYTES"]
    data = file.stream.read(max_bytes + 1)  # cita se jedan bajt viska da bi se prevelika slika prepoznala
    if len(data) > max_bytes:
        raise ApiError(
            "Slika je prevelika. Najvece dozvoljeno je {} MB.".format(max_bytes // (1024 * 1024)),
            code="image_too_large",
            status_code=413,
        )

    content_type = _detect_type(data)
    if content_type is None:
        raise ValidationError(details={FILE_FIELD: "Dozvoljeni formati slike: {}.".format(_SUPPORTED)})

    image = Image(owner_id=owner.id, content_type=content_type, data=data, size=len(data))
    db.session.add(image)
    db.session.flush()
    return image


def delete_image(image_id: Optional[int]) -> None:
    """Brise sliku (bez commit-a). Pre poziva entitet mora da prestane da je koristi."""
    if image_id:
        db.session.execute(delete(Image).where(Image.id == image_id))


def set_image(entity: Any, file: FileStorage, owner: User, attr: str = "image_id") -> Image:
    """Snima novu sliku, upisuje njen id u `entity.<attr>` i brise staru, ako je entitet imao neku (bez commit-a).

    Stara slika se brise tek kad entitet pokazuje na novu, pa ne puca spoljni kljuc.
    Ako snimanje nove ne uspe (neispravan fajl), entitet i stara slika ostaju netaknuti.
    """
    new = save_image(file, owner)
    old_id = getattr(entity, attr)
    setattr(entity, attr, new.id)
    db.session.flush()
    delete_image(old_id)
    return new
