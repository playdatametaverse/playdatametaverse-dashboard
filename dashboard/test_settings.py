from .settings import *
ALLOWED_HOSTS=['testserver','localhost','127.0.0.1']
DATABASES={alias:{'ENGINE':'django.db.backends.sqlite3','NAME':':memory:'} for alias in ['default','game']}
PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher']
TEST_RUNNER='dashboard.test_runner.SharedContractRunner'

DASHBOARD_CREDENTIAL_KEY="MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA="
