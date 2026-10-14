from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible
from django.utils.functional import cached_property
from django.core.signals import setting_changed


@deconstructible
class PrivatePaymentStorage(FileSystemStorage):
    def __init__(self):
        super().__init__()
        setting_changed.connect(self.clear_private_root)

    @cached_property
    def base_location(self):
        return str(settings.PRIVATE_PAYMENT_ROOT)

    def clear_private_root(self, setting, **kwargs):
        if setting == 'PRIVATE_PAYMENT_ROOT':
            self.__dict__.pop('base_location', None)
            self.__dict__.pop('location', None)
