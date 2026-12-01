
.. image:: https://readthedocs.org/projects/agentic-tabular-data-onboarding-demo/badge/?version=latest
    :target: https://agentic-tabular-data-onboarding-demo.readthedocs.io/en/latest/
    :alt: Documentation Status

.. image:: https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/actions/workflows/main.yml/badge.svg
    :target: https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/actions?query=workflow:CI

.. image:: https://codecov.io/gh/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/branch/main/graph/badge.svg
    :target: https://codecov.io/gh/MacHu-GWU/agentic_tabular_data_onboarding_demo-project

.. image:: https://img.shields.io/pypi/v/agentic-tabular-data-onboarding-demo.svg
    :target: https://pypi.python.org/pypi/agentic-tabular-data-onboarding-demo

.. image:: https://img.shields.io/pypi/l/agentic-tabular-data-onboarding-demo.svg
    :target: https://pypi.python.org/pypi/agentic-tabular-data-onboarding-demo

.. image:: https://img.shields.io/pypi/pyversions/agentic-tabular-data-onboarding-demo.svg
    :target: https://pypi.python.org/pypi/agentic-tabular-data-onboarding-demo

.. image:: https://img.shields.io/badge/✍️_Release_History!--None.svg?style=social&logo=github
    :target: https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/blob/main/release-history.rst

.. image:: https://img.shields.io/badge/⭐_Star_me_on_GitHub!--None.svg?style=social&logo=github
    :target: https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project

------

.. image:: https://img.shields.io/badge/Link-API-blue.svg
    :target: https://agentic-tabular-data-onboarding-demo.readthedocs.io/en/latest/py-modindex.html

.. image:: https://img.shields.io/badge/Link-Install-blue.svg
    :target: `install`_

.. image:: https://img.shields.io/badge/Link-GitHub-blue.svg
    :target: https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project

.. image:: https://img.shields.io/badge/Link-Submit_Issue-blue.svg
    :target: https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/issues

.. image:: https://img.shields.io/badge/Link-Request_Feature-blue.svg
    :target: https://github.com/MacHu-GWU/agentic_tabular_data_onboarding_demo-project/issues

.. image:: https://img.shields.io/badge/Link-Download-blue.svg
    :target: https://pypi.org/pypi/agentic-tabular-data-onboarding-demo#files


Welcome to ``agentic_tabular_data_onboarding_demo`` Documentation
==============================================================================
.. image:: https://agentic-tabular-data-onboarding-demo.readthedocs.io/en/latest/_static/agentic_tabular_data_onboarding_demo-logo.png
    :target: https://agentic-tabular-data-onboarding-demo.readthedocs.io/en/latest/

``agentic_tabular_data_onboarding_demo`` turns user-uploaded tables (CSV, TSV, Excel) that are mostly right but messy into a clean Polars DataFrame that fits a predefined target schema. Column names may be renamed, reordered, or abbreviated; values may mix date formats, currency symbols, and many spellings of the same status.

The core rule: **the LLM judges, deterministic code executes.** Code ranks the candidate source columns for every target field; a `Strands <https://strandsagents.com/>`_ agent explores the file with read-only tools and decides which column holds each field, or raises an issue when it cannot tell; code validates that plan, then parses, checks, and quarantines the data. When the agent is unsure, nothing is loaded: you get a Markdown report with evidence computed from the data, so a person can decide without opening the file.

- ``core``: the reusable framework. Declare a target schema as an enum of ``FieldSpec``, then call ``onboard``.
- ``use_cases/distributor_sales``: an example use case, with mock files and golden answers to evaluate the agent against.


.. _install:

Install
------------------------------------------------------------------------------

``agentic_tabular_data_onboarding_demo`` is released on PyPI, so all you need is to:

.. code-block:: console

    $ pip install agentic-tabular-data-onboarding-demo

To upgrade to latest version:

.. code-block:: console

    $ pip install --upgrade agentic-tabular-data-onboarding-demo
