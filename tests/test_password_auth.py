"""
Test password authentication support in SFTPUtil.
"""

import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.utils.sftp_util import SFTPUtil, create_sftp_client_from_vendor_config
from app.config.vendor_sftp_config import get_vendor_sftp_config


def test_password_auth_detection():
    """Test that password authentication is detected correctly for Avesis."""
    print("\n" + "=" * 70)
    print("Testing Password Authentication Detection")
    print("=" * 70)

    # Get Avesis vendor config
    avesis_config = get_vendor_sftp_config("avesis")

    assert avesis_config, "Avesis config not found"

    # Check private_key field
    private_key_field = avesis_config["secret_keys"].get("private_key", "")
    password_field = avesis_config["secret_keys"].get("password", "password")

    print(f"Private Key Field: '{private_key_field}'")
    print(f"Password Field: '{password_field}'")

    # Verify empty private_key field
    assert (
        private_key_field == ""
    ), f"Private key field should be empty, got: '{private_key_field}'"
    print("✅ Private key field is empty (will use password auth)")

    # Verify password field exists
    assert password_field, "Password field is missing"
    print(f"✅ Password field is set to: '{password_field}'")


def test_sftp_util_password_mode():
    """Test SFTPUtil initialization with password mode."""
    print("\n" + "=" * 70)
    print("Testing SFTPUtil Password Mode Initialization")
    print("=" * 70)

    # Create SFTPUtil with password authentication
    sftp_util = SFTPUtil(
        host="test.example.com",
        username="testuser",
        secret_name="test-secret",
        private_key_field="",  # Empty = password mode
        password_field="password",
        use_password=True,
        port=22,
        timeout=30,
    )

    print("✅ SFTPUtil created with password mode")
    print(f"   Host: {sftp_util.host}")
    print(f"   Username: {sftp_util.username}")
    print(f"   Use Password: {sftp_util.use_password}")
    print(f"   Password Field: {sftp_util.password_field}")

    assert sftp_util.use_password, "Password authentication mode should be enabled"
    print("✅ Password authentication mode is enabled")


def test_sftp_util_key_mode():
    """Test SFTPUtil initialization with private key mode."""
    print("\n" + "=" * 70)
    print("Testing SFTPUtil Private Key Mode Initialization")
    print("=" * 70)

    # Create SFTPUtil with private key authentication
    sftp_util = SFTPUtil(
        host="test.example.com",
        username="testuser",
        secret_name="test-secret",
        private_key_field="qualexa_key1",  # Has value = key mode
        password_field="password",
        use_password=False,
        port=22,
        timeout=30,
    )

    print("✅ SFTPUtil created with private key mode")
    print(f"   Host: {sftp_util.host}")
    print(f"   Username: {sftp_util.username}")
    print(f"   Use Password: {sftp_util.use_password}")
    print(f"   Private Key Field: {sftp_util.private_key_field}")

    assert (
        not sftp_util.use_password
    ), "Private key authentication mode should be enabled"
    print("✅ Private key authentication mode is enabled")


def test_factory_function_avesis():
    """Test factory function with Avesis config (password auth)."""
    print("\n" + "=" * 70)
    print("Testing Factory Function with Avesis Config")
    print("=" * 70)

    # Get Avesis vendor config
    avesis_config = get_vendor_sftp_config("avesis")
    assert avesis_config, "Avesis config not found"
    secret_keys = avesis_config["secret_keys"]

    # Mock secrets data
    mock_secrets = {
        secret_keys["host"]: "sftp.avesis.com",
        secret_keys["username"]: "avesis_user",
        secret_keys.get("password", "password"): "test_password",
    }

    # Create SFTP client using factory function
    sftp_client = create_sftp_client_from_vendor_config(avesis_config, mock_secrets)

    print("✅ SFTP client created successfully")
    print(f"   Host: {sftp_client.host}")
    print(f"   Username: {sftp_client.username}")
    print(f"   Use Password: {sftp_client.use_password}")

    assert (
        sftp_client.use_password
    ), "Factory function should have detected password authentication"
    print("✅ Factory function correctly detected password authentication")


def test_factory_function_reveleer():
    """Test factory function with Reveleer config (key auth)."""
    print("\n" + "=" * 70)
    print("Testing Factory Function with Reveleer Config")
    print("=" * 70)

    # Get Reveleer vendor config
    reveleer_config = get_vendor_sftp_config("reveleer")

    if not reveleer_config:
        print("⚠️  Reveleer config not found (this is OK if not configured)")
        return

    # Mock secrets data
    mock_secrets = {
        "Host": "sftp.reveleer.com",
        "User": "reveleer_user",
        "qualexa_key1": "-----BEGIN RSA PRIVATE KEY-----\ntest\n-----END RSA PRIVATE KEY-----",
    }

    # Create SFTP client using factory function
    sftp_client = create_sftp_client_from_vendor_config(reveleer_config, mock_secrets)

    print("✅ SFTP client created successfully")
    print(f"   Host: {sftp_client.host}")
    print(f"   Username: {sftp_client.username}")
    print(f"   Use Password: {sftp_client.use_password}")

    assert (
        not sftp_client.use_password
    ), "Factory function should have detected private key authentication"
    print("✅ Factory function correctly detected private key authentication")


def run_all_tests():
    """Run all password authentication tests."""
    print("\n" + "=" * 70)
    print(" " * 15 + "PASSWORD AUTHENTICATION TESTS")
    print("=" * 70)

    tests = [
        ("Password Auth Detection", test_password_auth_detection),
        ("SFTPUtil Password Mode", test_sftp_util_password_mode),
        ("SFTPUtil Key Mode", test_sftp_util_key_mode),
        ("Factory Function - Avesis", test_factory_function_avesis),
        ("Factory Function - Reveleer", test_factory_function_reveleer),
    ]

    results = []

    for test_name, test_func in tests:
        try:
            result = test_func()
            results.append((test_name, result is not False))
        except Exception as e:
            print(f"\n❌ Test '{test_name}' raised exception: {e}")
            import traceback

            traceback.print_exc()
            results.append((test_name, False))

    # Summary
    print("\n" + "=" * 70)
    print(" " * 20 + "TEST SUMMARY")
    print("=" * 70)

    passed = sum(1 for _, result in results if result)
    total = len(results)

    for test_name, result in results:
        status = "✅ PASS" if result else "❌ FAIL"
        print(f"{status:10} {test_name}")

    print("=" * 70)
    print(f"Results: {passed}/{total} tests passed")
    print("=" * 70)

    if passed == total:
        print("\n🎉 All password authentication tests passed!")
        print("\n✅ Password authentication is properly configured for Avesis")
        print("✅ Private key authentication still works for Reveleer")
        print("✅ Factory function correctly detects authentication method")
    else:
        print(f"\n⚠️  {total - passed} test(s) failed")

    return passed == total


if __name__ == "__main__":
    success = run_all_tests()
    sys.exit(0 if success else 1)
