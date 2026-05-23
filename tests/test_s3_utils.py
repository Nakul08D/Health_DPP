import os
import io
import pytest
from botocore.exceptions import ClientError, BotoCoreError
from unittest.mock import MagicMock, patch

from app.utils.s3util import S3Utils

class DummyTransfer:
    def __init__(self, client, config):
        self.client = client
        self.config = config
        self.calls = []

    def upload_fileobj(self, fileobj, bucket, key):
        data = fileobj.read()
        self.calls.append((bucket, key, data))

@pytest.fixture(autouse=True)
def clear_env(monkeypatch):
    # Ensure environment keys are unset by default
    monkeypatch.delenv("AWS_ACCESS_KEY_ID", raising=False)
    monkeypatch.delenv("AWS_SECRET_ACCESS_KEY", raising=False)
    monkeypatch.delenv("AWS_SESSION_TOKEN", raising=False)
    monkeypatch.delenv("AWS_REGION", raising=False)
    yield

def test_create_s3_client_with_env_credentials(monkeypatch):
    # Set env creds
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "AKIA")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "SECRET")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "TOKEN")
    monkeypatch.setenv("AWS_REGION", "us-west-2")

    captured = {}
    def fake_client(service, **kwargs):
        captured['service'] = service
        captured.update(kwargs)
        return "CLIENT"

    monkeypatch.setattr("boto3.client", fake_client)

    util = S3Utils(bucket_name="mybucket")
    assert util.s3_client == "CLIENT"
    assert captured['service'] == 's3'
    # creds should be passed in
    assert captured['aws_access_key_id'] == "AKIA"
    assert captured['aws_secret_access_key'] == "SECRET"
    assert captured['aws_session_token'] == "TOKEN"
    assert captured['region_name'] == "us-west-2"

def test_create_s3_client_default_credentials(monkeypatch):
    # No env creds, only region override
    monkeypatch.setenv("AWS_REGION", "eu-central-1")
    captured = {}
    def fake_client(service, **kwargs):
        captured['service'] = service
        captured.update(kwargs)
        return "DEFCLIENT"
    monkeypatch.setenv("AWS_REGION", "eu-central-1")
    monkeypatch.setattr("boto3.client", fake_client)

    util = S3Utils(bucket_name="bucketX")
    assert util.s3_client == "DEFCLIENT"
    assert captured['service'] == 's3'
    # should have region_name only
    assert 'aws_access_key_id' not in captured
    assert captured['region_name'] == "eu-central-1"

def test_put_object_success(monkeypatch):
    util = S3Utils(bucket_name="b")
    # stub s3_client
    util.s3_client = MagicMock()
    res = util.put_object("key1", b"data")
    util.s3_client.put_object.assert_called_once_with(Bucket="b", Key="key1", Body=b"data")
    assert res == {'message': 'Upload successful', 'key': 'key1'}

def test_put_object_failure(monkeypatch):
    util = S3Utils(bucket_name="b")
    # stub to raise
    def raise_err(*args, **kwargs):
        raise ClientError({"Error": {}}, "Put")
    util.s3_client = MagicMock(put_object=raise_err)
    res = util.put_object("k2", b"d")
    assert 'error' in res
    assert "Put" in res['error']

def test_get_object_success(monkeypatch):
    util = S3Utils(bucket_name="b")
    # stub get_object to return body
    body = io.BytesIO(b"hello")
    util.s3_client = MagicMock(get_object=MagicMock(return_value={"Body": body}))
    data = util.get_object("k3")
    util.s3_client.get_object.assert_called_once_with(Bucket="b", Key="k3")
    assert data == b"hello"

def test_get_object_failure(monkeypatch):
    util = S3Utils(bucket_name="b")
    util.s3_client = MagicMock(get_object=MagicMock(side_effect=BotoCoreError()))
    data = util.get_object("k4")
    assert data is None

def test_upload_fileobj_with_config(monkeypatch):
    util = S3Utils(bucket_name="b")
    # stub S3Transfer
    dummy_transfer = DummyTransfer(None, None)
    monkeypatch.setattr(
    "boto3.s3.transfer.S3Transfer",
    lambda client, cfg: dummy_transfer
)
    util.s3_client = MagicMock()  # underlying client
    buf = io.BytesIO(b"XYZ")
    fake_cfg = object()
    res = util.upload_fileobj("k6", buf, config=fake_cfg)
    # S3Transfer.upload_fileobj was called
    assert res == {'message': 'Upload successful', 'key': 'k6'}

def test_upload_fileobj_failure(monkeypatch):
    util = S3Utils(bucket_name="b")
    # upload_fileobj raises
    def raise_err(*args, **kwargs):
        raise ClientError({"Error": {}}, "UpObj")
    util.s3_client = MagicMock(upload_fileobj=raise_err)
    buf = io.BytesIO(b"")
    res = util.upload_fileobj("k7", buf)
    assert 'error' in res
    assert "UpObj" in res['error']
