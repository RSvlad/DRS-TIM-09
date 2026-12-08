from flask import Response, jsonify, request
from sqlalchemy.orm import undefer

from ...errors import NotFoundError
from ...extensions import db
from ...models.image import Image
from ..auth.decorators import current_user, login_required
from . import bp, service


@bp.post("")
@login_required
def upload():
    """Samostalni upload: multipart polje `file`. Vraca 201 `{image: {id, url}}`."""
    image = service.save_image(request.files.get(service.FILE_FIELD), current_user())
    db.session.commit()
    return jsonify({"image": {"id": image.id, "url": service.image_url(image.id)}}), 201


@bp.get("/<int:image_id>")
def get_image(image_id: int):
    """Sadrzaj slike. Javno je dostupna jer je `<img>` ne moze poslati JWT zaglavlje."""
    image = db.session.get(Image, image_id, options=[undefer(Image.data)])
    if image is None:
        raise NotFoundError("Slika ne postoji.", code="image_not_found")

    response = Response(image.data, mimetype=image.content_type)
    # Zamena slike pravi novi id, sadrzaj jednog id-a se nikad ne menja, pa se sme kesirati do mile volje.
    response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response
