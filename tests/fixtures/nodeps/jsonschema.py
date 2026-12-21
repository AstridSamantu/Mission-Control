# Planted fault: makes "import jsonschema" fail, as on a machine where it is not installed.
raise ImportError("jsonschema is not installed (simulated by tests/fixtures/nodeps)")
