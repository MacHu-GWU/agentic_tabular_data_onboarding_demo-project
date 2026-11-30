# -*- coding: utf-8 -*-

"""
Public API. Users import from here::

    import agentic_tabular_data_onboarding_demo.api as atdo

    atdo.core.FieldSpec
    atdo.distributor_sales.OrderFields
"""

from .core import api as core
from .use_cases.distributor_sales import api as distributor_sales
