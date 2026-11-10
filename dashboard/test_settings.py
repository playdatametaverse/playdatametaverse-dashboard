from .settings import *
MANAGER_API_ENABLED=False
ALLOWED_HOSTS=['testserver','localhost','127.0.0.1']
DATABASES={alias:{'ENGINE':'django.db.backends.sqlite3','NAME':':memory:'} for alias in ['default','game']}
PASSWORD_HASHERS=['django.contrib.auth.hashers.MD5PasswordHasher']
TEST_RUNNER='dashboard.test_runner.SharedContractRunner'
# Legacy mutation tests expect immediate game changes; cache tests enable 5s explicitly.
GAME_READ_CACHE_SECONDS=0

DASHBOARD_CREDENTIAL_KEY="MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA="
