# Research: Python 3.14 host tests

## Question

Which pinned test dependencies need to change to run every test outside Docker with the installed Python 3.14? Conclusive compatibility evidence means explicit upstream support and published distributions for the target interpreter. It does not establish a successful local installation or test run.

## Context

This note supports the [Batocera v44 workspace](../spec.md) and the [development verification simplification](development-verification-simplification.md). At investigation start, root `pyproject.toml` required `>=3.12,<3.13` and pinned Pillow 11.0.0, pytest 9.1.1, coverage 7.17.0 and pytest-cov 7.1.0.

The host-test interpreter changes to Python 3.14. Shared source and typechecking may retain Python 3.12 compatibility for existing stock/builder paths. This work does not authorize a Docker interpreter change, image rebuild, deployment or remote qualification.

## Method

Read the repository dependency declarations, official Pillow support matrix and release notes, and exact-version PyPI JSON metadata on 2026-11-27. Inspected package classifiers, `requires_python`, dependency requirements and published wheel filenames. No packages were installed and no tests, builds, linters or formatters were run for this research. The parent supplied the installed Python 3.14.0 observation; this note does not independently measure the host interpreter or its wheel-tag compatibility.

## Evidence

| Dependency       | Primary-source observation                                                                                                                                                                                                                                                                                                                                                                                           | Consequence                                                                                                          |
| ---------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| Pillow 11.0.0    | [Exact metadata and files](https://pypi.org/pypi/pillow/11.0.0/json) declare Python `>=3.9`, classify through 3.13, and contain no `cp314`, `abi3` or `py3-none` distributions. The [official support matrix](https://pillow.readthedocs.io/en/stable/installation/python-support.html) does not support Python 3.14 in Pillow 11.                                                                                   | A permissive minimum Python version alone is not official 3.14 support. Replace this pin for Python 3.14 host tests. |
| Pillow 11.3.0    | [Release notes](https://pillow.readthedocs.io/en/stable/releasenotes/11.3.0.html#python-3-14-beta) explicitly call its Python 3.14 beta wheels a preview, not official support.                                                                                                                                                                                                                                      | Do not choose 11.3.0 merely because a 3.14 wheel exists.                                                             |
| Pillow 12.0.0    | [Release notes](https://pillow.readthedocs.io/en/stable/releasenotes/12.0.0.html#python-3-14) state that 12.0.0 now officially supports Python 3.14. [Exact metadata and files](https://pypi.org/pypi/pillow/12.0.0/json) require Python `>=3.10`, classify 3.12 and 3.14, and publish `pillow-12.0.0-cp314-cp314-manylinux2014_x86_64.manylinux_2_17_x86_64.whl`, plus newer manylinux and musllinux x86_64 wheels. | 12.0.0 is the minimal officially supported replacement. It also supports Python 3.12.                                |
| pytest 9.1.1     | [Exact metadata and files](https://pypi.org/pypi/pytest/9.1.1/json) require Python `>=3.10`, explicitly classify 3.14 and publish `pytest-9.1.1-py3-none-any.whl`.                                                                                                                                                                                                                                                   | Retain the pin.                                                                                                      |
| coverage 7.17.0  | [Exact metadata and files](https://pypi.org/pypi/coverage/7.17.0/json) require Python `>=3.11`, explicitly classify 3.14 and state support for Python 3.11 through 3.16.0a1. Published files include `coverage-7.17.0-cp314-cp314-manylinux1_x86_64.manylinux_2_28_x86_64.manylinux_2_5_x86_64.whl`.                                                                                                                 | Retain the pin.                                                                                                      |
| pytest-cov 7.1.0 | [Exact metadata and files](https://pypi.org/pypi/pytest-cov/7.1.0/json) require Python `>=3.9`, explicitly classify 3.14 and publish `pytest_cov-7.1.0-py3-none-any.whl`. Requirements include `coverage[toml]>=7.10.6`, `pytest>=7` and `pluggy>=1.2`.                                                                                                                                                              | Retain the pin. Existing coverage and pytest pins satisfy these declared version requirements.                       |

## Findings

Only Pillow needs a version upgrade among these four packages for official Python 3.14 support. Recommend `pillow==12.0.0` for the Python 3.14 host environment. Newer Pillow releases are not required by this compatibility finding. This is a minimum-compatibility recommendation, not a security review or a recommendation to upgrade unrelated tools.

Pillow 12.0.0 supports Python 3.12 too, so interpreter compatibility does not require split pins. If the implementation preserves the old dependency selection for existing environments, mutually exclusive Python-version markers can retain 11.0.0 below 3.14 and select 12.0.0 on 3.14. That preservation is a project scope choice, not an upstream requirement.

The current project `requires-python` upper bound excludes 3.14. Host bootstrap metadata must admit the chosen interpreter. Broadening that bound does not require 3.14-only source syntax or changing existing Python 3.12 typechecking targets.

## Dead ends / failures

Pillow 11.3.0's preview wheels do not meet the official-support criterion. Pillow 11.0.0's `>=3.9` metadata does not establish support for every later Python release. No source-build workaround or runtime patch was attempted.

Classifiers and wheel publication cannot prove application API compatibility, successful dependency resolution, installation, subprocess coverage or passing tests on this host. Pillow 12.0.0 also has [documented backwards-incompatible changes](https://pillow.readthedocs.io/en/stable/releasenotes/12.0.0.html#backwards-incompatible-changes); runtime evidence must catch any affected project use rather than assuming it away.

## Reusable artifacts

The exact-version PyPI JSON URLs above provide the metadata and distribution listings. No additional permanent artifacts were created.

## Decision impact

Use installed Python 3.14 explicitly for tests outside Docker. Change only the Pillow selection and metadata/bootstrap interpreter boundary. Keep pytest 9.1.1, coverage 7.17.0 and pytest-cov 7.1.0. Preserve Python 3.12 source compatibility and existing Docker interpreter choices. This research supplies dependency facts, not a successful bootstrap.

## Follow-up questions

No upstream-support question remains for these four pins. Bootstrap and the parent must supply actual environment resolution, installation and Python 3.14 test/coverage evidence. This note claims none of those results.
