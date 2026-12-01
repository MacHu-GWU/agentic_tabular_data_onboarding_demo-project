# -*- coding: utf-8 -*-

from agentic_tabular_data_onboarding_demo.use_cases.distributor_sales import api


def test():
    _ = api
    _ = api.OrderFields
    _ = api.ONBOARDING_CONFIG
    _ = api.DATA_DIR
    _ = api.GOLDEN_CASES
    _ = api.get_golden_case


if __name__ == "__main__":
    from agentic_tabular_data_onboarding_demo.tests import run_cov_test

    run_cov_test(
        __file__,
        "agentic_tabular_data_onboarding_demo.use_cases.distributor_sales.api",
        preview=False,
    )
