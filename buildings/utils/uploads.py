"""اعتبارسنجی امن فایل آپلودی: حجم، پسوند و «امضای واقعی محتوا» (نه فقط نام فایل)."""
from django.conf import settings

SIGNATURES = {
    "jpg": [b"\xff\xd8\xff"],
    "jpeg": [b"\xff\xd8\xff"],
    "png": [b"\x89PNG\r\n\x1a\n"],
    "webp": [b"RIFF"],
    "pdf": [b"%PDF-"],
}
IMAGE_EXT = {"jpg", "jpeg", "png", "webp"}


class UploadError(ValueError):
    pass


def validate_upload(f, allowed=("jpg", "jpeg", "png", "webp", "pdf"), max_mb=None):
    """خطا با پیام فارسی؛ در غیر این صورت None. فایل خالی/None قبول است (فیلد اختیاری)."""
    if not f:
        return None
    max_mb = max_mb or getattr(settings, "MAX_UPLOAD_MB", 5)
    if f.size > max_mb * 1024 * 1024:
        raise UploadError(f"حجم فایل بیشتر از {max_mb} مگابایت است.")
    name = (f.name or "").lower()
    ext = name.rsplit(".", 1)[-1] if "." in name else ""
    if ext not in allowed:
        raise UploadError("فقط عکس (JPG، PNG، WEBP) یا PDF قابل بارگذاری است.")
    head = f.read(16)
    f.seek(0)
    if not any(head.startswith(sig) for sig in SIGNATURES.get(ext, [])):
        raise UploadError("محتوای فایل با نوع آن هم‌خوانی ندارد.")
    if ext == "webp" and head[8:12] != b"WEBP":
        raise UploadError("محتوای فایل با نوع آن هم‌خوانی ندارد.")
    if ext in IMAGE_EXT:
        try:
            from PIL import Image
            img = Image.open(f)
            img.verify()
        except ImportError:  # Pillow نصب نیست: بررسی امضا کافی است
            pass
        except Exception:
            raise UploadError("فایل تصویر خراب یا نامعتبر است.")
        finally:
            f.seek(0)
    return None
