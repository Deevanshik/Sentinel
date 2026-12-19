
import pytest

from app.services.security_scanner import scan_container


def normal_config():
    return {
        "user": "1000:1000",
        "privileged": False,
        "published_ports": [],
        "cap_add": [],
        "environment_variable_names": [],
        "mounts": [],
        "network_mode": "bridge",
    }


def test_normal_container_has_no_findings():
    findings = scan_container(normal_config())
    assert findings == []


@pytest.mark.parametrize(
    "field,value,expected_rule",
    [
        ("privileged", True, "SEC001"),
        ("user", "", "SEC002"),
        ("published_ports", [
            {
                "container_port": "80/tcp",
                "host_port": "8080",
                "host_ip": "0.0.0.0",
            }
        ], "SEC003"),
        ("cap_add", ["SYS_ADMIN"], "SEC004"),
        ("environment_variable_names", [
            "DATABASE_PASSWORD"
        ], "SEC005"),
        ("mounts", [
            {
                "destination": "/var/run/docker.sock",
                "type": "bind",
                "rw": True,
            }
        ], "SEC006"),
        ("network_mode", "host", "SEC007"),
    ],
)
def test_security_rule_detection(field, value, expected_rule):
    config = normal_config()
    config[field] = value

    findings = scan_container(config)

    detected_rules = [finding["rule_id"] for finding in findings]

    assert expected_rule in detected_rules


def test_multiple_security_issues_are_detected():
    config = normal_config()
    config["privileged"] = True
    config["user"] = "root"
    config["network_mode"] = "host"

    findings = scan_container(config)

    detected_rules = {finding["rule_id"] for finding in findings}

    assert detected_rules == {"SEC001", "SEC002", "SEC007"}


def test_sensitive_environment_values_are_not_exposed():
    config = normal_config()
    config["environment_variable_names"] = ["DATABASE_PASSWORD"]

    findings = scan_container(config)

    assert len(findings) == 1
    assert "DATABASE_PASSWORD" in findings[0]["evidence"]["variable_names"]

    # The scanner should only receive variable names, never secret values.
    assert "secret-value" not in str(findings)
