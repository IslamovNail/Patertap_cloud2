import json
import os
import sys
from pathlib import Path

import boto3
import pytest
from moto import mock_aws

sys.dont_write_bytecode = True  # keep __pycache__ out of the Lambda zip
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

os.environ.update({
    "AWS_DEFAULT_REGION": "eu-central-1",
    "AWS_REGION": "eu-central-1",
    "AWS_ACCESS_KEY_ID": "testing",
    "AWS_SECRET_ACCESS_KEY": "testing",
    "LISTINGS_TABLE": "t-listings",
    "ROOMMATES_TABLE": "t-roommates",
    "INQUIRIES_TABLE": "t-inquiries",
    "USAGE_TABLE": "t-usage",
    "AI_IP_HOURLY_LIMIT": "3",
    "AI_DAILY_LIMIT": "100",
    "WRITE_IP_HOURLY_LIMIT": "50",
    "ENVIRONMENT": "test",
})
os.environ.pop("GEMINI_API_KEY", None)

import ai  # noqa: E402
import app  # noqa: E402

LISTINGS = json.loads((ROOT / "data" / "listings.json").read_text(encoding="utf-8"))
ROOMMATES = json.loads((ROOT / "data" / "roommates.json").read_text(encoding="utf-8"))


def _create_tables(ddb):
    ddb.create_table(
        TableName="t-listings", BillingMode="PAY_PER_REQUEST",
        KeySchema=[{"AttributeName": "id", "KeyType": "HASH"}],
        AttributeDefinitions=[
            {"AttributeName": "id", "AttributeType": "S"},
            {"AttributeName": "city", "AttributeType": "S"},
            {"AttributeName": "price", "AttributeType": "N"},
        ],
        GlobalSecondaryIndexes=[{
            "IndexName": "city-price-index",
            "KeySchema": [{"AttributeName": "city", "KeyType": "HASH"}, {"AttributeName": "price", "KeyType": "RANGE"}],
            "Projection": {"ProjectionType": "ALL"},
        }],
    )
    ddb.create_table(
        TableName="t-roommates", BillingMode="PAY_PER_REQUEST",
        KeySchema=[{"AttributeName": "id", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "id", "AttributeType": "S"}],
    )
    ddb.create_table(
        TableName="t-inquiries", BillingMode="PAY_PER_REQUEST",
        KeySchema=[{"AttributeName": "listing_id", "KeyType": "HASH"}, {"AttributeName": "created_at", "KeyType": "RANGE"}],
        AttributeDefinitions=[{"AttributeName": "listing_id", "AttributeType": "S"}, {"AttributeName": "created_at", "AttributeType": "S"}],
    )
    ddb.create_table(
        TableName="t-usage", BillingMode="PAY_PER_REQUEST",
        KeySchema=[{"AttributeName": "pk", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "pk", "AttributeType": "S"}],
    )


@pytest.fixture()
def aws():
    with mock_aws():
        ddb = boto3.resource("dynamodb", region_name="eu-central-1")
        _create_tables(ddb)
        with ddb.Table("t-listings").batch_writer() as w:
            for item in LISTINGS:
                w.put_item(Item=item)
        with ddb.Table("t-roommates").batch_writer() as w:
            for item in ROOMMATES:
                w.put_item(Item=item)
        app._ddb = None
        app._tables.clear()
        ai._key.update(value=None, loaded_at=0)
        yield ddb


def call(method, path, query=None, body=None, ip="1.1.1.1", user=None, lang=None):
    event = {
        "rawPath": path,
        "queryStringParameters": query,
        "headers": {"content-type": "application/json", "cloudfront-viewer-address": f"{ip}:5555"},
        "requestContext": {"http": {"method": method, "sourceIp": "9.9.9.9"}},
        "body": json.dumps(body) if body is not None else None,
        "isBase64Encoded": False,
    }
    if lang:
        event["headers"]["accept-language"] = lang
    if user:  # what the API Gateway JWT authorizer puts into the event
        event["requestContext"]["authorizer"] = {"jwt": {"claims": user, "scopes": None}}
    res = app.handler(event, None)
    return res["statusCode"], (json.loads(res["body"]) if res["body"] else None)
