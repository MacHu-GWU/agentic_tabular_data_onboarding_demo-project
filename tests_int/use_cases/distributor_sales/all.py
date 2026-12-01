# -*- coding: utf-8 -*-

if __name__ == "__main__":
    from agentic_tabular_data_onboarding_demo.tests import run_cov_test

    run_cov_test(
        __file__,
        "agentic_tabular_data_onboarding_demo.use_cases.distributor_sales",
        is_folder=True,
        preview=False,
    )
