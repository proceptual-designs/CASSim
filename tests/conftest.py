"""Test set-up shared by every test: the Nspire's dialect is the default (SDD-16 3.1 stage 3),
as in the app, so a test that makes a session without naming a dialect gets it."""

import cassim.devices.nspire.dialect  # noqa: F401  (registers the dialect)
