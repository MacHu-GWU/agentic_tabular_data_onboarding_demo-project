# -*- coding: utf-8 -*-

from agentic_tabular_data_onboarding_demo.example_package_1 import api


def test():
    _ = api
    _ = api.multi_two


if __name__ == "__main__":
    from agentic_tabular_data_onboarding_demo.tests import run_cov_test

    run_cov_test(
        __file__,
        "agentic_tabular_data_onboarding_demo.example_package_1.api",
        preview=False,
    )
