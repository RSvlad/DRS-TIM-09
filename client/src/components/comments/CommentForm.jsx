import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import api from "../../services/api";
import { useAuth } from "../../hooks/useAuth";
import { useToast } from "../../hooks/useToast";
import FormField from "../FormField";
import { COMMENT_LIMITS, IMAGE_TYPES, MAX_IMAGE_MB } from "../../services/config";
import * as check from "../../services/validation";

function validateForm(form, image) {
  return {
    title: check.text(form.title, { max: COMMENT_LIMITS.title }),
    text: check.text(form.text, { max: COMMENT_LIMITS.text }),
    image: image ? check.imageFile(image, { types: IMAGE_TYPES, maxMb: MAX_IMAGE_MB }) : null,
  };
}

const withoutEmpty = (errors) => Object.fromEntries(Object.entries(errors).filter(([, message]) => message));

/**
 * Forma za novi komentar (#23): naslov, tekst i slika ulova (opciono). Dostupna svakom prijavljenom korisniku.
 * Komentar se prvo snimi, pa se posebnim zahtevom doda slika (kao kod lokacije); ako slika ne uspe, komentar ostaje.
 * `onCreated(comment)` javlja listi novi komentar.
 */
export default function CommentForm({ locationId, onCreated }) {
  const { user } = useAuth();
  const toast = useToast();
  const [form, setForm] = useState({ title: "", text: "" });
  const [image, setImage] = useState(null);
  const [errors, setErrors] = useState({});
  const [formError, setFormError] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const fileInput = useRef(null);

  if (!user) {
    return (
      <p>
        <Link to="/login">Prijavite se</Link> da biste ostavili komentar.
      </p>
    );
  }

  const onChange = (event) => {
    const { name, value } = event.target;
    setForm((f) => ({ ...f, [name]: value }));
    setErrors((e) => ({ ...e, [name]: undefined }));
  };

  const onImageChange = (event) => {
    setImage(event.target.files[0] || null);
    setErrors((e) => ({ ...e, image: undefined }));
  };

  const reset = () => {
    setForm({ title: "", text: "" });
    setImage(null);
    if (fileInput.current) fileInput.current.value = "";
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (submitting) return;
    const found = withoutEmpty(validateForm(form, image));
    setErrors(found);
    setFormError(null);
    if (Object.keys(found).length > 0) {
      setFormError("Ispravite oznacena polja.");
      return;
    }

    setSubmitting(true);
    try {
      const { data } = await api.post(`/locations/${locationId}/comments`, {
        title: form.title.trim(),
        text: form.text.trim(),
      });
      let comment = data.comment;
      if (image) {
        try {
          const body = new FormData();
          body.append("file", image);
          const uploaded = await api.put(`/locations/${locationId}/comments/${comment.id}/image`, body);
          comment = uploaded.data.comment;
        } catch (err) {
          toast.error(`Komentar je sacuvan, ali slika nije: ${err.message}`);
        }
      }
      reset();
      toast.success("Komentar je objavljen.");
      onCreated(comment);
    } catch (err) {
      if (err.status === 401) return; // sesija je istekla, korisnik ide na prijavu
      if (err.details) {
        setErrors(err.details);
        setFormError("Ispravite oznacena polja.");
      } else {
        setFormError(err.message);
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} noValidate aria-label="Novi komentar" className="comment-form">
      <FormField name="title" label="Naslov" error={errors.title}>
        {(props) => <input {...props} type="text" value={form.title} onChange={onChange} maxLength={COMMENT_LIMITS.title} />}
      </FormField>
      <FormField name="text" label="Komentar" error={errors.text}>
        {(props) => <textarea {...props} rows={4} value={form.text} onChange={onChange} maxLength={COMMENT_LIMITS.text} />}
      </FormField>
      <FormField
        name="image"
        label="Slika ulova (neobavezno)"
        error={errors.image}
        hint={`JPEG, PNG, GIF ili WebP, najvise ${MAX_IMAGE_MB} MB.`}
      >
        {(props) => (
          <input {...props} ref={fileInput} type="file" accept={IMAGE_TYPES.join(",")} onChange={onImageChange} />
        )}
      </FormField>
      {formError && <p className="form-error" role="alert">{formError}</p>}
      <button type="submit" disabled={submitting}>{submitting ? "Slanje..." : "Objavi komentar"}</button>
    </form>
  );
}
