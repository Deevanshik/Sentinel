
import re


# Capabilities that can significantly increase container privileges.
DANGEROUS_CAPABILITIES = {
    "ALL",
    "SYS_ADMIN",
    "SYS_MODULE",
    "SYS_PTRACE",
    "NET_ADMIN",
    "NET_RAW",
    "DAC_READ_SEARCH",
    "DAC_OVERRIDE",
    "SYS_RAWIO",
    "SYS_BOOT",
    "MKNOD",
}


# Environment variable names that commonly indicate secrets.
SENSITIVE_ENV_PATTERNS = [
    r"SECRET",
    r"PASSWORD",
    r"PASSWD",
    r"API_KEY",
    r"ACCESS_KEY",
    r"AUTH_TOKEN",
    r"PRIVATE_KEY",
    r"CREDENTIAL",
]


def create_finding(rule_id, title, description, severity, evidence):
    return {
        "rule_id": rule_id,
        "title": title,
        "description": description,
        "severity": severity,
        "evidence": evidence
    }


# --------------------------------------------------
# SEC001: Privileged containers
# --------------------------------------------------

def check_privileged(config):

    if not config.get("privileged", False):
        return None

    return create_finding(
        "SEC001",
        "Privileged container",
        "Container is running with privileged mode enabled, "
        "giving it extensive access to host resources.",
        "critical",
        {
            "privileged": True
        }
    )


# --------------------------------------------------
# SEC002: Root execution
# --------------------------------------------------

def check_root_execution(config):

    if "user" not in config:
        return None
    
    user = str(config.get("user") or "").strip()

    # Docker defaults to root when User is empty.
    is_root = user in {
        "",
        "root",
        "0",
        "0:0",
        "root:root"
    }

    if not is_root:
        return None

    return create_finding(
        "SEC002",
        "Container running as root",
        "Container is configured to run as root. "
        "Running as root can increase the impact of "
        "container compromise.",
        "high",
        {
            "configured_user": user or "default (root)"
        }
    )


# --------------------------------------------------
# SEC003: Host port exposure
# --------------------------------------------------

def check_host_port_exposure(config):

    published_ports = config.get("published_ports") or []

    if not published_ports:
        return None

    return create_finding(
        "SEC003",
        "Host port exposure",
        "Container has ports published on the Docker host. "
        "These ports may be reachable from outside the host "
        "depending on the host firewall and binding address.",
        "medium",
        {
            "published_ports": published_ports
        }
    )


# --------------------------------------------------
# SEC004: Excessive Linux capabilities
# --------------------------------------------------

def check_excessive_capabilities(config):

    added = {
        str(cap).upper().removeprefix("CAP_")
        for cap in (config.get("cap_add") or [])
    }

    dangerous = sorted(
        added.intersection(DANGEROUS_CAPABILITIES)
    )

    if not dangerous:
        return None

    return create_finding(
        "SEC004",
        "Excessive Linux capabilities",
        "Container has been granted dangerous Linux "
        "capabilities beyond the normal default set.",
        "high",
        {
            "dangerous_capabilities": dangerous
        }
    )


# --------------------------------------------------
# SEC005: Sensitive environment-variable indicators
# --------------------------------------------------

def check_sensitive_environment(config):

    env_names = config.get(
        "environment_variable_names"
    ) or []

    sensitive_names = []

    for name in env_names:

        name = str(name).upper()

        if any(
            re.search(pattern, name)
            for pattern in SENSITIVE_ENV_PATTERNS
        ):
            sensitive_names.append(name)

    if not sensitive_names:
        return None

    return create_finding(
        "SEC005",
        "Potential secrets in environment variables",
        "Environment variable names indicate that the "
        "container may be receiving sensitive credentials "
        "through environment variables. Review their usage "
        "and consider a dedicated secrets manager.",
        "high",
        {
            # Only names are retained, never values.
            "variable_names": sorted(set(sensitive_names))
        }
    )


# --------------------------------------------------
# SEC006: Docker socket mounts
# --------------------------------------------------

def check_docker_socket_mount(config):

    mounts = config.get("mounts") or []

    socket_mounts = []

    sensitive_paths = {
        "/var/run/docker.sock",
        "/run/docker.sock"
    }

    for mount in mounts:

        destination = mount.get("destination", "")

        if destination in sensitive_paths:

            socket_mounts.append({
                "destination": destination,
                "type": mount.get("type"),
                "read_write": mount.get("rw", False)
            })

    if not socket_mounts:
        return None

    return create_finding(
        "SEC006",
        "Docker socket mounted",
        "Container has access to the Docker socket. "
        "This can allow interaction with the Docker daemon "
        "and potentially compromise the host.",
        "critical",
        {
            "socket_mounts": socket_mounts
        }
    )


# --------------------------------------------------
# SEC007: Insecure network configuration
# --------------------------------------------------

def check_insecure_network(config):

    network_mode = str(
        config.get("network_mode") or ""
    ).lower()

    insecure_modes = {
        "host",
    }

    # Container namespace sharing can also weaken isolation.
    insecure = (
        network_mode in insecure_modes
        or network_mode.startswith("container:")
    )

    if not insecure:
        return None

    return create_finding(
        "SEC007",
        "Insecure network configuration",
        "Container uses host networking or shares another "
        "container's network namespace, weakening network "
        "isolation.",
        "high",
        {
            "network_mode": network_mode
        }
    )


# --------------------------------------------------
# Run all seven deterministic checks
# --------------------------------------------------

SECURITY_CHECKS = [
    check_privileged,
    check_root_execution,
    check_host_port_exposure,
    check_excessive_capabilities,
    check_sensitive_environment,
    check_docker_socket_mount,
    check_insecure_network,
]


def scan_container(config):

    findings = []

    for check in SECURITY_CHECKS:

        finding = check(config)

        if finding:
            findings.append(finding)

    return findings
