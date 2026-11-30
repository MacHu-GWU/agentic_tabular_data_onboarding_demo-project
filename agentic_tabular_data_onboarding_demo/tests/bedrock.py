# -*- coding: utf-8 -*-

"""
The AWS Bedrock model used by integration tests and manual runs. Defaults can be
overridden with ATDO_AWS_PROFILE, ATDO_AWS_REGION, and ATDO_BEDROCK_MODEL_ID.
"""

from __future__ import annotations

import os

import boto3
from botocore.exceptions import ProfileNotFound
from strands.models.bedrock import BedrockModel

#: AWS profile holding the Bedrock credentials.
DEFAULT_AWS_PROFILE = "esc_app_dev_us_east_1"
#: AWS region of the Bedrock endpoint.
DEFAULT_AWS_REGION = "us-east-1"
#: Amazon Nova 2 Lite, cross-region inference profile.
DEFAULT_MODEL_ID = "us.amazon.nova-2-lite-v1:0"


class BedrockUnavailable(RuntimeError):
    """
    The AWS profile is missing or has no credentials.
    """


def make_bedrock_model(
    profile: str | None = None,
    region: str | None = None,
    model_id: str | None = None,
) -> BedrockModel:
    """
    Build the Bedrock model. Arguments left as None come from the environment
    variables, then the defaults of this module.

    :raises BedrockUnavailable: if the profile is missing or has no credentials.
    """
    profile = profile or os.environ.get("ATDO_AWS_PROFILE", DEFAULT_AWS_PROFILE)
    region = region or os.environ.get("ATDO_AWS_REGION", DEFAULT_AWS_REGION)
    model_id = model_id or os.environ.get("ATDO_BEDROCK_MODEL_ID", DEFAULT_MODEL_ID)
    try:
        session = boto3.Session(profile_name=profile, region_name=region)
    except ProfileNotFound as e:
        raise BedrockUnavailable(f"AWS profile {profile!r} not found") from e
    if session.get_credentials() is None:
        raise BedrockUnavailable(f"AWS profile {profile!r} has no credentials")
    return BedrockModel(model_id=model_id, boto_session=session)
