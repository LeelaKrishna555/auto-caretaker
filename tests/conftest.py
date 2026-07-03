import google.auth
import unittest.mock
import sys

# Patch google.auth.default to bypass local missing credentials error
google.auth.default = lambda *args, **kwargs: (unittest.mock.MagicMock(), "mock-project-id")

# Patch google.cloud.logging client to avoid RpcError 403 on log writes during testing
google_cloud_logging_mock = unittest.mock.MagicMock()
sys.modules["google.cloud.logging"] = google_cloud_logging_mock

# Initialize vertexai global config variables to bypass validation
import google.cloud.aiplatform.initializer as initializer
initializer.global_config._project = 'mock-project-id'
initializer.global_config._location = 'us-central1'
initializer.global_config._credentials = unittest.mock.MagicMock()
