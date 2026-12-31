"""
Files of the attachments, read from the object storage and served by this site.

`Attachment.url` holds the address saved by the imports: the one of the storage, often
behind the address of another application. Only the bucket and the key are used: the
file is read from our own storage, whatever the host of the address.
"""

import posixpath
import re
from functools import lru_cache
from typing import NamedTuple
from urllib.parse import unquote

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from django.conf import settings
from django.urls import reverse

# Files of the community process (signed and encoded addresses), then the photos sent
# by upload_realisation_images (plain names). Nothing else of the storage is served.
PROOF_OF_WORK = re.compile(r"/([a-z0-9][a-z0-9.-]+)/(proof_of_work/[^?]+)")
REALISATION = re.compile(r"/([a-z0-9][a-z0-9.-]+)/(realisation/.+)")

# Any other type (html, svg...) could run scripts on our domain: download only.
INLINE_CONTENT_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
    ".pdf": "application/pdf",
}


class StoredFile(NamedTuple):
    bucket: str
    key: str

    @property
    def name(self):
        return posixpath.basename(self.key)

    @property
    def extension(self):
        return posixpath.splitext(self.key)[1].lower()

    @property
    def content_type(self):
        """None when the browser must not display the file."""
        return INLINE_CONTENT_TYPES.get(self.extension)


def find_stored_file(url):
    """The file of our storage behind a saved address, or None."""
    match = PROOF_OF_WORK.search(url or "")
    if match:
        bucket, key = match[1], unquote(match[2]).rstrip("/")
    else:
        match = REALISATION.search(url or "")
        if not match:
            return None
        bucket, key = match.groups()
    if ".." in key.split("/"):
        return None
    return StoredFile(bucket, key)


def get_file_url(attachment_id, url):
    """The address to give to the browser for an attachment."""
    stored = find_stored_file(url)
    if stored is None:
        return (url or "").split("?")[0]
    # the templates choose how to show a file from the end of its address
    name = f"{attachment_id}{stored.extension}"
    return reverse("administrativelevels:attachment_file", args=[attachment_id, name])


@lru_cache(maxsize=1)
def get_client():
    return boto3.client(
        "s3",
        endpoint_url=settings.AWS_S3_ENDPOINT_URL,
        aws_access_key_id=settings.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=settings.AWS_SECRET_ACCESS_KEY,
        config=Config(
            connect_timeout=5,
            read_timeout=20,
            retries={"max_attempts": 2},
            max_pool_connections=20,
        ),
    )


def open_stored_file(stored):
    """The answer of the storage: `Body` to read, `ContentLength`.

    FileNotFoundError if the file is missing, ClientError or BotoCoreError otherwise.
    """
    try:
        return get_client().get_object(Bucket=stored.bucket, Key=stored.key)
    except ClientError as error:
        if error.response["Error"]["Code"] in ("NoSuchKey", "404"):
            raise FileNotFoundError(stored.key) from error
        raise
