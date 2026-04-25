"""Tests for the sanitizer module — covers all 7 PII patterns and edge cases."""

import pytest
from ai_rflow.sanitizer import sanitize


# ── Email masking ─────────────────────────────────────────────────────────

class TestEmailMasking:
    def test_simple_email(self):
        assert "[EMAIL]" in sanitize("user@example.com")

    def test_email_in_sentence(self):
        result = sanitize("Contact admin@corp.io for help")
        assert "[EMAIL]" in result
        assert "admin@corp.io" not in result

    def test_email_with_dots_and_plus(self):
        result = sanitize("first.last+tag@sub.domain.org")
        assert "[EMAIL]" in result
        assert "first.last" not in result

    def test_multiple_emails(self):
        text = "From: a@x.com To: b@y.com CC: c@z.com"
        result = sanitize(text)
        assert result.count("[EMAIL]") == 3

    def test_email_in_connection_string(self):
        """Email-like pattern inside a URL should still be masked."""
        result = sanitize("smtp://user@mail.com:587")
        assert "[EMAIL]" in result


# ── IP address masking ────────────────────────────────────────────────────

class TestIPMasking:
    def test_simple_ipv4(self):
        assert "[IP_ADDR]" in sanitize("192.168.1.100")

    def test_ip_in_log_line(self):
        result = sanitize("Server 10.0.0.1 is down")
        assert "[IP_ADDR]" in result
        assert "10.0.0.1" not in result

    def test_localhost_ip(self):
        assert "[IP_ADDR]" in sanitize("127.0.0.1")

    def test_multiple_ips(self):
        text = "Source: 10.0.0.1, Dest: 10.0.0.2"
        result = sanitize(text)
        assert result.count("[IP_ADDR]") == 2

    def test_ip_in_url(self):
        result = sanitize("http://172.16.0.5:8080/api")
        assert "[IP_ADDR]" in result
        assert "172.16.0.5" not in result


# ── Connection string password masking ────────────────────────────────────

class TestConnectionStringMasking:
    def test_postgresql_conn(self):
        result = sanitize("postgresql://user:s3cret_pass@db:5432/main")
        assert "[PASSWORD]" in result
        assert "s3cret_pass" not in result

    def test_mysql_conn(self):
        result = sanitize("mysql://root:mypass123@localhost/db")
        assert "[PASSWORD]" in result
        assert "mypass123" not in result

    def test_mongodb_conn(self):
        result = sanitize("mongodb://admin:hunter2@mongo:27017/app")
        assert "[PASSWORD]" in result
        assert "hunter2" not in result

    def test_redis_conn(self):
        result = sanitize("redis://default:redisPass@cache:6379")
        assert "[PASSWORD]" in result
        assert "redisPass" not in result


# ── Generic password/key field masking ────────────────────────────────────

class TestPasswordFieldMasking:
    def test_password_equals(self):
        result = sanitize("password=hunter2")
        assert "[REDACTED]" in result
        assert "hunter2" not in result

    def test_password_colon(self):
        result = sanitize("password: my_secret_pw")
        assert "[REDACTED]" in result

    def test_api_key_field(self):
        result = sanitize("API_KEY: sk-abc123xyz")
        assert "[REDACTED]" in result
        assert "sk-abc123xyz" not in result

    def test_token_field(self):
        result = sanitize("token=xoxb-12345-abcde")
        assert "[REDACTED]" in result

    def test_secret_field(self):
        result = sanitize("secret = my_secret_value")
        assert "[REDACTED]" in result

    def test_passwd_field(self):
        result = sanitize("passwd=abc123")
        assert "[REDACTED]" in result

    def test_case_insensitive(self):
        result = sanitize("PASSWORD=MyPass")
        assert "[REDACTED]" in result

    def test_apikey_no_underscore(self):
        result = sanitize("apikey=abcdef12345")
        assert "[REDACTED]" in result


# ── AWS key masking ───────────────────────────────────────────────────────

class TestAWSKeyMasking:
    def test_akia_key(self):
        result = sanitize("AKIAIOSFODNN7EXAMPLE")
        assert "[AWS_KEY]" in result
        assert "AKIAIOSFODNN7EXAMPLE" not in result

    def test_asia_key(self):
        result = sanitize("ASIAQWERTYUIOP123456")
        assert "[AWS_KEY]" in result

    def test_aws_key_in_config(self):
        result = sanitize("aws_access_key_id=AKIAIOSFODNN7EXAMPLE")
        assert "[AWS_KEY]" in result


# ── Credit card masking ──────────────────────────────────────────────────

class TestCardMasking:
    def test_card_with_dashes(self):
        result = sanitize("Card: 4111-1111-1111-1111")
        assert "[CARD_NUMBER]" in result

    def test_card_with_spaces(self):
        result = sanitize("4111 1111 1111 1111")
        assert "[CARD_NUMBER]" in result

    def test_card_no_separators(self):
        result = sanitize("4111111111111111")
        assert "[CARD_NUMBER]" in result


# ── Phone number masking ─────────────────────────────────────────────────

class TestPhoneMasking:
    def test_international_phone(self):
        result = sanitize("+1-555-123-4567")
        assert "[PHONE]" in result
        assert "555-123-4567" not in result

    def test_phone_with_parens(self):
        result = sanitize("+1 (555) 123-4567")
        assert "[PHONE]" in result

    def test_phone_with_dots(self):
        result = sanitize("+7.495.123.4567")
        assert "[PHONE]" in result


# ── Safe text preservation ────────────────────────────────────────────────

class TestSafeText:
    def test_plain_error_message_unchanged(self):
        safe = "ERROR: Task failed with exit code 1 at 2024-03-15T10:30:00"
        assert sanitize(safe) == safe

    def test_traceback_unchanged(self):
        tb = (
            "Traceback (most recent call last):\n"
            '  File "/app/dag.py", line 42, in run_task\n'
            "    raise ValueError('invalid value')\n"
            "ValueError: invalid value"
        )
        assert sanitize(tb) == tb

    def test_sql_error_unchanged(self):
        sql = "ERROR: column 'emial' does not exist in table 'users'"
        assert sanitize(sql) == sql

    def test_dag_metadata_unchanged(self):
        meta = "dag_id=test_dag task_id=my_task try_number=2"
        assert sanitize(meta) == meta

    def test_empty_string(self):
        assert sanitize("") == ""


# ── Multiple patterns combined ────────────────────────────────────────────

class TestMultiplePatterns:
    def test_log_with_many_pii_types(self):
        text = (
            "User admin@corp.io connected from 10.0.0.1 "
            "with password=abc123 using card 4111-1111-1111-1111"
        )
        result = sanitize(text)
        assert "[EMAIL]" in result
        assert "[IP_ADDR]" in result
        assert "[REDACTED]" in result
        assert "[CARD_NUMBER]" in result
        assert "admin@corp.io" not in result
        assert "abc123" not in result

    def test_connection_string_with_ip(self):
        text = "postgresql://admin:secretpw@192.168.1.5:5432/mydb"
        result = sanitize(text)
        # Both password and IP are masked (email regex may also match parts)
        assert "secretpw" not in result
        assert "192.168.1.5" not in result
