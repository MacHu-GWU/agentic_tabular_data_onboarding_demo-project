# -*- coding: utf-8 -*-

from agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.config import (
    ONBOARDING_CONFIG,
)

from agentic_tabular_data_onboarding_demo.core.api import OnboardingConfig
from agentic_tabular_data_onboarding_demo.core.api import build_system_prompt
from agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.schema import (
    OrderFields,
)


def test_config_reaches_the_prompt():
    assert isinstance(ONBOARDING_CONFIG, OnboardingConfig)
    prompt = build_system_prompt(
        OrderFields,
        [],
        agent_config=ONBOARDING_CONFIG.agent,
        validation_config=ONBOARDING_CONFIG.validation,
        ranking_config=ONBOARDING_CONFIG.ranking,
    )
    assert "## Facts about how fields relate" in prompt
    assert "order_date is never later than it" in prompt


if __name__ == "__main__":
    from agentic_tabular_data_onboarding_demo.tests import run_cov_test

    run_cov_test(
        __file__,
        "agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.config",
        preview=False,
    )
