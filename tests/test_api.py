# -*- coding: utf-8 -*-

from agentic_tabular_data_onboarding_demo import api


def test():
    _ = api
    _ = api.DEFAULT_NAME
    _ = api.add_two
    _ = api.greet
    _ = api.Greeter
    _ = api.example_package_1
    _ = api.example_package_1.multi_two


if __name__ == "__main__":
    from agentic_tabular_data_onboarding_demo.tests import run_cov_test

    run_cov_test(
        __file__,
        "agentic_tabular_data_onboarding_demo.api",
        preview=False,
    )
