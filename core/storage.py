import shutil
import base64
import hashlib
import hmac
import json
import time
from pathlib import Path
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import Storage

def private_path(relative):
    root = settings.MEDIA_ROOT.resolve()
    path = (root / relative).resolve()
    if not path.is_relative_to(root) or path == root:
        raise ValueError('Invalid private path')
    return path

def delete_order_files(order):
    delete_prefix(str(order.id) + '/')

def read_private(relative):
    private_path(relative)
    if settings.USE_BLOB:
        from vercel.blob.sync import get_blob, head_blob
        from vercel.blob.errors import BlobNotFoundError
        try:
            if head_blob(relative).size > 64 * 1024 * 1024:
                raise ValueError('Stored file exceeds limit')
            return get_blob(relative, access='private').body
        except BlobNotFoundError as exc:
            raise FileNotFoundError(relative) from exc
    return private_path(relative).read_bytes()

def write_private(relative, content, content_type='application/octet-stream'):
    path = private_path(relative)
    if settings.USE_BLOB:
        from vercel.blob.sync import put_blob
        put_blob(relative, content, access='private', content_type=content_type,
                 add_random_suffix=False, allow_overwrite=False)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('xb') as output:
            output.write(content)

def delete_prefix(prefix):
    path = private_path(prefix)
    if settings.USE_BLOB:
        from vercel.blob.sync import query_blobs, delete_blob
        for blob in query_blobs(prefix=prefix):
            delete_blob(blob.url)
    elif path.is_dir():
        shutil.rmtree(path)

def file_capability(relative, operation, *, seconds=60, size=0):
    private_path(relative)
    payload = {'path': relative, 'op': operation, 'exp': int(time.time()) + seconds, 'size': size}
    encoded = base64.urlsafe_b64encode(json.dumps(payload, separators=(',', ':')).encode()).decode().rstrip('=')
    signature = hmac.new(settings.BLOB_BRIDGE_SECRET.encode(), encoded.encode(), hashlib.sha256).hexdigest()
    return encoded + '.' + signature

class PrivateBlobStorage(Storage):
    """Django FileField adapter for administrator-supplied source guidelines."""
    def _open(self, name, mode='rb'):
        return ContentFile(read_private(name), name=name)
    def _save(self, name, content):
        write_private(name, content.read())
        return name
    def exists(self, name):
        from vercel.blob.sync import head_blob
        from vercel.blob.errors import BlobNotFoundError
        try:
            head_blob(name)
            return True
        except BlobNotFoundError:
            return False
    def size(self, name):
        from vercel.blob.sync import head_blob
        return head_blob(name).size
    def delete(self, name):
        from vercel.blob.sync import delete_blob
        delete_blob(name)
    def url(self, name):
        raise ValueError('Private guidelines require the authenticated download view.')

def erase_order(order):
    from .models import Order
    # Personal cover defaults and logos are copied into an order for reproducibility.
    # They must leave with the document when its files/details are erased.
    snapshot = {key: value for key, value in order.template_snapshot.items() if key not in ('cover_defaults', 'logo_png')}
    Order.objects.filter(pk=order.pk).update(status='deleted', lease_token=None, original_path='',
        cover_data={}, heading_map={}, inspection={}, result={}, original_name='Deleted document', review_note='',
        template_snapshot=snapshot)
    delete_order_files(order)
