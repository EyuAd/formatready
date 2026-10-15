import shutil
from pathlib import Path
from django.conf import settings

def private_path(relative):
    root = settings.MEDIA_ROOT.resolve()
    path = (root / relative).resolve()
    if not path.is_relative_to(root) or path == root:
        raise ValueError('Invalid private path')
    return path

def delete_order_files(order):
    directory = private_path(str(order.id))
    if directory.exists():
        shutil.rmtree(directory)

def erase_order(order):
    from .models import Order
    Order.objects.filter(pk=order.pk).update(status='deleted', lease_token=None, original_path='',
        cover_data={}, heading_map={}, inspection={}, result={}, original_name='Deleted document', review_note='')
    delete_order_files(order)
