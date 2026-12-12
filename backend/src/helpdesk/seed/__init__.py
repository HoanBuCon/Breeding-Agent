"""Deterministic sample data: handwritten personas (YAML) plus Faker-generated employees."""

from helpdesk.seed.populate import DEFAULT_SEED, DEMO_PASSWORD, SeedError, populate

__all__ = ["DEFAULT_SEED", "DEMO_PASSWORD", "SeedError", "populate"]
