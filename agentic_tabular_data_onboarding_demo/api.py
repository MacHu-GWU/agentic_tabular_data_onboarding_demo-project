# -*- coding: utf-8 -*-

"""
Public API. Users import from here::

    import agentic_tabular_data_onboarding_demo.api as atdo

    atdo.core.FieldSpec
    atdo.distributor_sales.OrderFields

``core`` is the reusable framework. ``distributor_sales`` is an example use
case built on it, exported here because this package is a demo.
"""

from .core import api as core
from .use_cases.distributor_sales import api as distributor_sales
