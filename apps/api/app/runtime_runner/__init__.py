"""Isolated runtime runner (ADR-0009).

The API and worker hosts never execute customer code. This package records
runtime jobs, talks to the separate runner fleet through a `RunnerDriver`,
and turns the artifacts the fleet returns into evidence (test results and
runtime observations). Nothing here imports subprocess or a container client;
`tests/test_runtime_runner.py` checks that.
"""
