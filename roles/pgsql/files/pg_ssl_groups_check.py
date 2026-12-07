#!/usr/bin/env python3
# -*- coding: utf-8 -*-
#==============================================================#
# File      :   pg_ssl_groups_check.py
# Desc      :   Inspect and resolve PostgreSQL OpenSSL TLS groups
# Path      :   roles/pgsql/files/pg_ssl_groups_check.py
# License   :   Apache-2.0 @ https://pigsty.io/docs/about/license/
# Copyright :   2018-2026  Ruohang Feng / Vonng (rh@vonng.com)
#==============================================================#
import argparse
import ctypes
import json
import os
import re
import subprocess
import sys

try:
    import pwd
except ImportError:
    pwd = None

try:
    import yaml as _yaml
except ImportError:
    _yaml = None

SSL_CTRL_SET_GROUPS_LIST = 92
SSL_ERROR_WANT_READ = 2

AUTO_HYBRID_GROUPS = "?X25519MLKEM768/?X25519:prime256v1:secp384r1"
PQTLS_STRICT_GROUPS = "X25519MLKEM768/?X25519:prime256v1:secp384r1"
NIST_GROUPS = "prime256v1:secp384r1"
DEFAULT_PG18_GROUPS = "X25519:prime256v1"
VALID_GROUPS_RE = re.compile(r"^[A-Za-z0-9_:?/*+-]+$")

PRESET_MAP = {
    "pqtls": PQTLS_STRICT_GROUPS,
    "nist": NIST_GROUPS,
}


def load_env_file(path, base_env=None):
    env = dict(os.environ if base_env is None else base_env)
    if not path or not os.path.isfile(path):
        return env
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for raw in f:
                line = raw.strip()
                if not line or line.startswith("#") or line.startswith(";"):
                    continue
                if line.startswith("export "):
                    line = line[7:].strip()
                if "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k, v = k.strip(), v.strip()
                if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
                    v = v[1:-1]
                if k:
                    env[k] = v
    except OSError:
        pass
    return env


def drop_privileges_if_possible(dbsu, base_env=None):
    env = dict(os.environ if base_env is None else base_env)
    if not dbsu or pwd is None or os.geteuid() != 0:
        return env
    try:
        pw = pwd.getpwnam(dbsu)
    except KeyError:
        return env
    os.initgroups(dbsu, pw.pw_gid)
    os.setgid(pw.pw_gid)
    os.setuid(pw.pw_uid)
    target_dir = pw.pw_dir if (pw.pw_dir and os.path.isdir(pw.pw_dir)) else "/"
    try:
        os.chdir(target_dir)
    except OSError:
        os.chdir("/")
    env["USER"] = dbsu
    env["LOGNAME"] = dbsu
    if pw.pw_dir:
        env["HOME"] = pw.pw_dir
    return env


def apply_process_env(env):
    for k, v in env.items():
        if k not in ("PATH", "PWD", "HOME", "USER", "LOGNAME"):
            os.environ[k] = v


def inspect_postgres_gucs(pg_bin, env):
    proc = subprocess.run(
        [pg_bin, "--describe-config"],
        env=env,
        capture_output=True,
        text=True,
        timeout=15,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        raise RuntimeError(f"postgres --describe-config failed (rc={proc.returncode}): {err}")
    names = {line.split("\t", 1)[0] for line in proc.stdout.splitlines() if line}
    return ("ssl_groups" in names), ("ssl_ecdh_curve" in names)


def resolve_linked_openssl(pg_bin, env):
    proc = subprocess.run(
        ["ldd", pg_bin],
        env=env,
        capture_output=True,
        text=True,
        timeout=15,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        return None, None, f"ldd failed on {pg_bin}: {err}"
    ssl_so = None
    crypto_so = None
    for raw in proc.stdout.splitlines():
        line = raw.strip()
        if "=>" not in line:
            continue
        left, right = line.split("=>", 1)
        soname = left.strip()
        target = right.strip().split(" ", 1)[0].strip()
        if soname.startswith("libssl.so"):
            if not target.startswith("/") or not os.path.exists(target):
                return None, None, f"unresolved libssl dependency in ldd: {line}"
            ssl_so = target
        elif soname.startswith("libcrypto.so"):
            if not target.startswith("/") or not os.path.exists(target):
                return None, None, f"unresolved libcrypto dependency in ldd: {line}"
            crypto_so = target
    if not ssl_so or not crypto_so:
        return None, None, f"postgres binary {pg_bin} does not dynamically link OpenSSL libssl/libcrypto"
    return crypto_so, ssl_so, ""


class OpenSSLGroupVerifier:
    def __init__(self, crypto_so, ssl_so):
        self.crypto_so = crypto_so
        self.ssl_so = ssl_so
        self.crypto = ctypes.CDLL(crypto_so, ctypes.RTLD_GLOBAL)
        self.ssl = ctypes.CDLL(ssl_so)

        self.crypto.OpenSSL_version_num.argtypes = []
        self.crypto.OpenSSL_version_num.restype = ctypes.c_ulong
        self.crypto.OpenSSL_version.argtypes = [ctypes.c_int]
        self.crypto.OpenSSL_version.restype = ctypes.c_char_p
        self.crypto.ERR_clear_error.argtypes = []
        self.crypto.ERR_clear_error.restype = None
        self.crypto.ERR_get_error.argtypes = []
        self.crypto.ERR_get_error.restype = ctypes.c_ulong
        self.crypto.ERR_error_string_n.argtypes = [ctypes.c_ulong, ctypes.c_char_p, ctypes.c_size_t]
        self.crypto.ERR_error_string_n.restype = None

        self.crypto.BIO_s_mem.argtypes = []
        self.crypto.BIO_s_mem.restype = ctypes.c_void_p
        self.crypto.BIO_new.argtypes = [ctypes.c_void_p]
        self.crypto.BIO_new.restype = ctypes.c_void_p
        self.crypto.BIO_ctrl_pending.argtypes = [ctypes.c_void_p]
        self.crypto.BIO_ctrl_pending.restype = ctypes.c_size_t

        self.ssl.TLS_server_method.argtypes = []
        self.ssl.TLS_server_method.restype = ctypes.c_void_p
        self.ssl.TLS_client_method.argtypes = []
        self.ssl.TLS_client_method.restype = ctypes.c_void_p
        self.ssl.SSL_CTX_new.argtypes = [ctypes.c_void_p]
        self.ssl.SSL_CTX_new.restype = ctypes.c_void_p
        self.ssl.SSL_CTX_free.argtypes = [ctypes.c_void_p]
        self.ssl.SSL_CTX_free.restype = None
        self.ssl.SSL_CTX_ctrl.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_long, ctypes.c_char_p]
        self.ssl.SSL_CTX_ctrl.restype = ctypes.c_long
        self.ssl.SSL_new.argtypes = [ctypes.c_void_p]
        self.ssl.SSL_new.restype = ctypes.c_void_p
        self.ssl.SSL_free.argtypes = [ctypes.c_void_p]
        self.ssl.SSL_free.restype = None
        self.ssl.SSL_set_bio.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
        self.ssl.SSL_set_bio.restype = None
        self.ssl.SSL_connect.argtypes = [ctypes.c_void_p]
        self.ssl.SSL_connect.restype = ctypes.c_int
        self.ssl.SSL_get_error.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self.ssl.SSL_get_error.restype = ctypes.c_int

        self.version_num = int(self.crypto.OpenSSL_version_num())
        raw_ver = self.crypto.OpenSSL_version(0)
        self.version_text = raw_ver.decode("utf-8", errors="replace") if raw_ver else hex(self.version_num)

    def _drain_error(self):
        msgs = []
        buf = ctypes.create_string_buffer(256)
        while True:
            code = self.crypto.ERR_get_error()
            if not code:
                break
            self.crypto.ERR_error_string_n(code, buf, len(buf))
            msgs.append(buf.value.decode("utf-8", errors="replace"))
        return "; ".join(msgs) if msgs else "no valid TLS groups available"

    def check_groups(self, groups_str):
        if groups_str is None or groups_str == "":
            return False, "empty ssl_groups string"
        encoded = groups_str.encode("utf-8")
        self.crypto.ERR_clear_error()

        sctx = self.ssl.SSL_CTX_new(self.ssl.TLS_server_method())
        if not sctx:
            return False, f"SSL_CTX_new(server) failed: {self._drain_error()}"
        try:
            if self.ssl.SSL_CTX_ctrl(sctx, SSL_CTRL_SET_GROUPS_LIST, 0, encoded) != 1:
                return False, self._drain_error()
        finally:
            self.ssl.SSL_CTX_free(sctx)

        # Construct an in-memory ClientHello to confirm >=1 usable group survives '?' and provider policy
        cctx = self.ssl.SSL_CTX_new(self.ssl.TLS_client_method())
        if not cctx:
            return False, f"SSL_CTX_new(client) failed: {self._drain_error()}"
        ssl_obj = None
        try:
            if self.ssl.SSL_CTX_ctrl(cctx, SSL_CTRL_SET_GROUPS_LIST, 0, encoded) != 1:
                return False, self._drain_error()
            ssl_obj = self.ssl.SSL_new(cctx)
            if not ssl_obj:
                return False, f"SSL_new failed: {self._drain_error()}"
            rbio = self.crypto.BIO_new(self.crypto.BIO_s_mem())
            wbio = self.crypto.BIO_new(self.crypto.BIO_s_mem())
            self.ssl.SSL_set_bio(ssl_obj, rbio, wbio)
            rc = self.ssl.SSL_connect(ssl_obj)
            err = self.ssl.SSL_get_error(ssl_obj, rc)
            pending = int(self.crypto.BIO_ctrl_pending(wbio))
            if err == SSL_ERROR_WANT_READ and pending > 0:
                self.crypto.ERR_clear_error()
                return True, ""
            return False, self._drain_error()
        finally:
            if ssl_obj:
                self.ssl.SSL_free(ssl_obj)
            self.ssl.SSL_CTX_free(cctx)


def parse_yaml_text(text, patroni_bin="/usr/bin/patronictl"):
    if _yaml is not None:
        return _yaml.safe_load(text)
    # Fallback to patronictl's own interpreter if PyYAML is installed in a separate venv
    if patroni_bin and os.path.isfile(patroni_bin):
        try:
            with open(patroni_bin, "r", encoding="utf-8", errors="ignore") as f:
                first = f.readline().strip()
            if first.startswith("#!"):
                interp = first[2:].strip().split()
                proc = subprocess.run(
                    interp + ["-c", "import json, sys, yaml; print(json.dumps(yaml.safe_load(sys.stdin.read())))"],
                    input=text,
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                if proc.returncode == 0:
                    return json.loads(proc.stdout)
        except Exception:
            pass
    raise RuntimeError("PyYAML is required to parse patronictl show-config output")


def read_dcs_config(patroni_bin, patroni_conf, scope, group, env):
    cmd = [patroni_bin, "-c", patroni_conf, "show-config", scope]
    if group is not None and str(group) != "":
        cmd.extend(["--group", str(group)])
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=15)
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "").strip()
        return False, {}, f"patronictl show-config failed (rc={proc.returncode}): {err}"
    try:
        data = parse_yaml_text(proc.stdout, patroni_bin=patroni_bin)
    except Exception as exc:
        return False, {}, f"failed to parse patronictl show-config YAML: {exc}"
    if data is None:
        data = {}
    if not isinstance(data, dict):
        return False, {}, "unexpected non-mapping output from patronictl show-config"
    return True, data, ""


def normalize_ssl_groups_setting(val):
    if not isinstance(val, str):
        raise ValueError(f"pg_ssl_groups must be a string, got {type(val).__name__}")
    s = val.strip()
    if s == "":
        return "default"
    if s != "default" and not VALID_GROUPS_RE.match(s):
        raise ValueError(f"invalid characters in pg_ssl_groups={val!r}")
    return s


def extract_member_param_override(host_label, pg_parameters):
    if pg_parameters is None:
        return None
    if not isinstance(pg_parameters, dict):
        raise ValueError(f"pg_parameters on {host_label} must be a mapping")
    has_new = "ssl_groups" in pg_parameters and pg_parameters["ssl_groups"] is not None
    has_old = "ssl_ecdh_curve" in pg_parameters and pg_parameters["ssl_ecdh_curve"] is not None
    if has_new and has_old:
        raise ValueError(
            f"pg_parameters on {host_label} defines both 'ssl_groups' and 'ssl_ecdh_curve'; choose one entry point"
        )
    if has_new:
        return str(pg_parameters["ssl_groups"]).strip()
    if has_old:
        return str(pg_parameters["ssl_ecdh_curve"]).strip()
    return None


def resolve_cluster_ssl_groups(payload):
    """
    Pure cluster-wide resolver invoked locally during pg_config.
    payload keys:
      cluster: str
      current_host: str
      current_role: str
      pg_version: int
      check_mode: bool
      members: dict[host -> {
          "pg_ssl_groups": any,
          "pg_parameters": dict,
          "pg_version": int,
          "probe": dict | None,
      }]
    Returns (effective_ssl_groups: str, notice: str). Raises ValueError on validation failure.
    """
    cluster = payload["cluster"]
    current_host = payload["current_host"]
    current_role = payload.get("current_role", "replica")
    check_mode = bool(payload.get("check_mode", False))
    members = payload["members"]

    if not members:
        raise ValueError(f"empty member list for cluster {cluster}")

    norm_settings = {}
    param_overrides = {}
    for host, mdata in sorted(members.items()):
        norm_settings[host] = normalize_ssl_groups_setting(mdata.get("pg_ssl_groups", "auto"))
        param_overrides[host] = extract_member_param_override(host, mdata.get("pg_parameters", {}))

    distinct_settings = sorted(set(norm_settings.values()))
    if len(distinct_settings) > 1:
        detail = ", ".join(f"{h}={v!r}" for h, v in sorted(norm_settings.items()))
        raise ValueError(
            f"inconsistent pg_ssl_groups across cluster {cluster} (case-sensitive): {detail}"
        )

    mode = distinct_settings[0]

    # Explicit non-default/non-auto setting
    if mode not in ("auto", "default"):
        conflicting = [h for h, ov in sorted(param_overrides.items()) if ov is not None]
        if conflicting:
            raise ValueError(
                f"explicit pg_ssl_groups={mode!r} conflicts with pg_parameters ssl_groups/ssl_ecdh_curve "
                f"on {', '.join(conflicting)}; configure only one entry point"
            )
        for host, mdata in sorted(members.items()):
            ver = int(mdata.get("pg_version", payload.get("pg_version", 18)))
            if ver < 18:
                raise ValueError(
                    f"pg_ssl_groups={mode!r} on {host} requires PostgreSQL 18+ (current pg_version={ver})"
                )

        target = PRESET_MAP.get(mode, mode)
        cur_probe = (members[current_host].get("probe") or {})
        if not cur_probe.get("installed", False):
            if check_mode:
                return target, f"[UNVERIFIED] pg_ssl_groups={mode!r} not verified on {current_host} (postgres binary not installed yet)"
            raise ValueError(f"postgres binary not installed on {current_host}: {cur_probe.get('lib_error', '')}")

        unverified_peers = []
        for host, mdata in sorted(members.items()):
            probe = mdata.get("probe")
            if not probe:
                unverified_peers.append(host)
                continue
            if not probe.get("installed", False):
                if check_mode:
                    unverified_peers.append(host)
                    continue
                raise ValueError(f"postgres binary not installed on {host}: {probe.get('lib_error', '')}")
            if not probe.get("has_ssl_groups", False):
                raise ValueError(
                    f"pg_ssl_groups={mode!r} rejected on {host}: installed postgres binary does not support ssl_groups"
                )
            if probe.get("status") != "ok":
                raise ValueError(
                    f"pg_ssl_groups={mode!r} cannot be verified on {host}: {probe.get('lib_error') or probe.get('status')}"
                )
            res = (probe.get("results") or {}).get(target)
            if not res or not res.get("ok", False):
                err = res.get("error", "unverified candidate") if res else "missing candidate result"
                raise ValueError(
                    f"pg_ssl_groups={mode!r} ({target!r}) rejected on {host} "
                    f"[{probe.get('ssl_so')} / {probe.get('openssl_version')}]: {err}"
                )
        if unverified_peers:
            return target, f"[UNVERIFIED] pg_ssl_groups={mode!r} not verified on {', '.join(unverified_peers)}"
        return target, ""

    # Explicit 'default' (or ''): omit ssl_groups in bootstrap.dcs
    if mode == "default":
        return "", ""

    # mode == 'auto'
    cur_probe = members[current_host].get("probe") or {}
    if cur_probe.get("dcs_initialized", False):
        existing = cur_probe.get("dcs_ssl_groups")
        return (existing if existing is not None else ""), "preserved existing Patroni DCS ssl_groups"

    missing_hosts = [h for h, m in sorted(members.items()) if m.get("probe") is None]
    uninstalled_hosts = [
        h for h, m in sorted(members.items())
        if m.get("probe") is not None and not m["probe"].get("installed", False)
    ]

    if uninstalled_hosts:
        if check_mode:
            return "", f"[UNVERIFIED] pg_ssl_groups=auto unverified in check mode (postgres not installed on {', '.join(uninstalled_hosts)})"
        raise ValueError(f"postgres binary not installed on {', '.join(uninstalled_hosts)}")

    if missing_hosts:
        # Initial cluster bootstrap on primary requires all members' facts to pick one cluster-wide bootstrap.dcs value
        if current_role == "primary" and not cur_probe.get("data_initialized", False):
            raise ValueError(
                f"pg_ssl_groups=auto cannot determine cluster-wide bootstrap value for {cluster}: "
                f"unverified members {missing_hosts}. Run across the full cluster (-l {cluster}) "
                f"or set an explicit pg_ssl_groups value (pqtls / nist / default)."
            )
        # Non-primary expansion or already-initialized local node: replica-check enforces live DCS compatibility before launch
        return "", f"[UNVERIFIED] partial play skipped cluster-wide auto bootstrap convergence (missing {missing_hosts})"

    # All cluster members have valid probes
    probes = {h: m["probe"] for h, m in sorted(members.items())}

    # Handle legacy pg_parameters ssl_groups / ssl_ecdh_curve under auto
    non_null_overrides = [ov for ov in param_overrides.values() if ov is not None]
    if non_null_overrides:
        all_set = len(non_null_overrides) == len(members)
        distinct_ov = sorted(set(non_null_overrides))
        if all_set and len(distinct_ov) == 1:
            user_val = distinct_ov[0]
            if user_val == "" or not VALID_GROUPS_RE.match(user_val):
                raise ValueError(f"invalid ssl_groups/ssl_ecdh_curve={user_val!r} in pg_parameters")
            if all(p.get("has_ssl_groups", False) for p in probes.values()):
                for host, p in probes.items():
                    if p.get("status") != "ok":
                        raise ValueError(
                            f"cannot verify pg_parameters ssl_groups={user_val!r} on {host}: {p.get('lib_error')}"
                        )
                    res = (p.get("results") or {}).get(user_val)
                    if not res or not res.get("ok", False):
                        err = res.get("error", "rejected") if res else "unprobed"
                        raise ValueError(
                            f"pg_parameters ssl_groups={user_val!r} rejected on {host} "
                            f"[{p.get('ssl_so')} / {p.get('openssl_version')}]: {err}"
                        )
                return user_val, "propagated consistent pg_parameters ssl_groups to bootstrap.dcs"
            return "", ""

        # Inconsistent per-instance pg_parameters overrides: fail if any PG18+ member cannot cold-boot with built-in default
        broken_default_hosts = [
            h for h, p in probes.items()
            if p.get("has_ssl_groups", False)
            and (p.get("status") != "ok" or not ((p.get("results") or {}).get(DEFAULT_PG18_GROUPS) or {}).get("ok", False))
        ]
        if broken_default_hosts:
            raise ValueError(
                f"inconsistent per-instance pg_parameters ssl_groups/ssl_ecdh_curve across cluster {cluster}, "
                f"and PostgreSQL default {DEFAULT_PG18_GROUPS!r} cannot start on {broken_default_hosts}; "
                f"set cluster-level pg_ssl_groups (e.g. 'nist' or an explicit group list) instead."
            )
        return "", ""

    # Standard whole-cluster auto convergence
    if any(not p.get("has_ssl_groups", False) for p in probes.values()):
        return "", ""
    if any(p.get("status") != "ok" for p in probes.values()):
        return "", ""

    def all_accept(cand):
        return all(((p.get("results") or {}).get(cand) or {}).get("ok", False) for p in probes.values())

    if all_accept(AUTO_HYBRID_GROUPS):
        return AUTO_HYBRID_GROUPS, ""
    if all_accept(DEFAULT_PG18_GROUPS):
        return "", ""
    if all_accept(NIST_GROUPS):
        return NIST_GROUPS, ""

    raise ValueError(
        f"pg_ssl_groups=auto found no common usable TLS group list across cluster {cluster}"
    )


def cmd_probe(args):
    base_env = drop_privileges_if_possible(args.dbsu)
    env = load_env_file(args.env_file, base_env=base_env)
    if args.pgdata:
        env["PGDATA"] = args.pgdata
    apply_process_env(env)

    data_initialized = bool(args.pgdata and os.path.isfile(os.path.join(args.pgdata, "PG_VERSION")))
    out = {
        "installed": False,
        "status": "unverified",
        "data_initialized": data_initialized,
        "dcs_initialized": False,
        "dcs_ssl_groups": None,
        "has_ssl_groups": False,
        "has_ssl_ecdh_curve": False,
        "ssl_so": None,
        "crypto_so": None,
        "openssl_version": None,
        "openssl_version_num": 0,
        "lib_error": "",
        "results": {},
    }

    if (
        args.patroni_conf
        and os.path.isfile(args.patroni_conf)
        and os.path.isfile("/pg/cert/ca.crt")
        and os.path.isfile(args.patroni_bin)
        and args.scope
    ):
        ok, dcs_data, _ = read_dcs_config(args.patroni_bin, args.patroni_conf, args.scope, args.group, env)
        if ok and dcs_data:
            out["dcs_initialized"] = True
            params = (dcs_data.get("postgresql") or {}).get("parameters") or {}
            if isinstance(params, dict):
                if "ssl_groups" in params and params["ssl_groups"] is not None:
                    out["dcs_ssl_groups"] = str(params["ssl_groups"])
                elif "ssl_ecdh_curve" in params and params["ssl_ecdh_curve"] is not None:
                    out["dcs_ssl_groups"] = str(params["ssl_ecdh_curve"])

    if not os.path.isfile(args.pg_bin):
        out["lib_error"] = f"postgres binary not found: {args.pg_bin}"
        print(json.dumps(out))
        return 0 if args.check_mode else 2

    out["installed"] = True
    try:
        has_groups, has_curve = inspect_postgres_gucs(args.pg_bin, env)
    except Exception as exc:
        out["status"] = "error"
        out["lib_error"] = str(exc)
        print(json.dumps(out))
        return 2

    out["has_ssl_groups"] = has_groups
    out["has_ssl_ecdh_curve"] = has_curve

    crypto_so, ssl_so, lib_err = resolve_linked_openssl(args.pg_bin, env)
    if lib_err:
        out["status"] = "unknown_libssl"
        out["lib_error"] = lib_err
        print(json.dumps(out))
        return 0

    out["crypto_so"] = crypto_so
    out["ssl_so"] = ssl_so
    try:
        verifier = OpenSSLGroupVerifier(crypto_so, ssl_so)
    except Exception as exc:
        out["status"] = "unknown_libssl"
        out["lib_error"] = f"failed to load OpenSSL ({ssl_so}): {exc}"
        print(json.dumps(out))
        return 0

    out["status"] = "ok"
    out["openssl_version"] = verifier.version_text
    out["openssl_version_num"] = verifier.version_num
    for cand in args.candidate or []:
        if cand and cand not in out["results"]:
            ok, err = verifier.check_groups(cand)
            out["results"][cand] = {"ok": ok, "error": err}

    print(json.dumps(out))
    return 0


def cmd_resolve(args):
    try:
        payload = json.loads(args.payload)
        effective, notice = resolve_cluster_ssl_groups(payload)
    except Exception as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1
    print(json.dumps({"effective_ssl_groups": effective, "notice": notice}))
    return 0


def cmd_replica_check(args):
    base_env = drop_privileges_if_possible(args.dbsu)
    env = load_env_file(args.env_file, base_env=base_env)
    if args.pgdata:
        env["PGDATA"] = args.pgdata
    apply_process_env(env)

    if args.has_both_param_overrides:
        print(
            "[ERROR] replica pg_parameters defines both 'ssl_groups' and 'ssl_ecdh_curve'; choose one entry point",
            file=sys.stderr,
        )
        return 3

    if not os.path.isfile(args.pg_bin):
        if args.check_mode:
            print(f"[UNVERIFIED] postgres binary not installed yet: {args.pg_bin}")
            return 0
        print(f"[ERROR] postgres binary not found on candidate replica: {args.pg_bin}", file=sys.stderr)
        return 2

    has_groups, _ = inspect_postgres_gucs(args.pg_bin, env)
    ok, dcs_data, dcs_err = read_dcs_config(args.patroni_bin, args.patroni_conf, args.scope, args.group, env)
    if not ok:
        if args.check_mode:
            print(f"[UNVERIFIED] cannot read Patroni DCS config in check mode: {dcs_err}")
            return 0
        print(f"[ERROR] failed to read target cluster DCS config before joining replica: {dcs_err}", file=sys.stderr)
        return 2

    params = (dcs_data.get("postgresql") or {}).get("parameters") or {}
    if not isinstance(params, dict):
        params = {}

    dcs_has_ssl_groups = "ssl_groups" in params and params["ssl_groups"] is not None
    dcs_has_ecdh = "ssl_ecdh_curve" in params and params["ssl_ecdh_curve"] is not None

    if dcs_has_ssl_groups and not has_groups:
        print(
            f"[ERROR] cluster DCS defines ssl_groups={params['ssl_groups']!r}, "
            f"but candidate replica binary {args.pg_bin} does not support ssl_groups (requires PostgreSQL 18+).",
            file=sys.stderr,
        )
        return 3

    effective_source = None
    effective_value = None
    if args.override_ssl_groups is not None and args.override_ssl_groups != "":
        if not has_groups:
            print(
                f"[ERROR] replica pg_parameters defines ssl_groups={args.override_ssl_groups!r}, "
                f"but {args.pg_bin} does not support ssl_groups.",
                file=sys.stderr,
            )
            return 3
        effective_source = "replica pg_parameters.ssl_groups"
        effective_value = args.override_ssl_groups
    elif args.override_ecdh_curve is not None and args.override_ecdh_curve != "":
        effective_source = "replica pg_parameters.ssl_ecdh_curve"
        effective_value = args.override_ecdh_curve
    elif dcs_has_ssl_groups:
        effective_source = "Patroni DCS ssl_groups"
        effective_value = str(params["ssl_groups"])
    elif dcs_has_ecdh:
        effective_source = "Patroni DCS ssl_ecdh_curve"
        effective_value = str(params["ssl_ecdh_curve"])
    elif has_groups:
        effective_source = "PostgreSQL 18+ built-in default"
        effective_value = DEFAULT_PG18_GROUPS
    else:
        return 0

    crypto_so, ssl_so, lib_err = resolve_linked_openssl(args.pg_bin, env)
    if lib_err:
        if effective_source == "PostgreSQL 18+ built-in default":
            return 0
        print(
            f"[ERROR] cannot verify {effective_source} ({effective_value!r}) on replica: {lib_err}",
            file=sys.stderr,
        )
        return 3

    try:
        verifier = OpenSSLGroupVerifier(crypto_so, ssl_so)
    except Exception as exc:
        if effective_source == "PostgreSQL 18+ built-in default":
            return 0
        print(
            f"[ERROR] failed to load OpenSSL ({ssl_so}) to verify {effective_source}: {exc}",
            file=sys.stderr,
        )
        return 3

    valid, err = verifier.check_groups(effective_value)
    if not valid:
        print(
            f"[ERROR] candidate replica incompatible with {effective_source}={effective_value!r} | "
            f"pg_bin={args.pg_bin}, libssl={ssl_so} ({verifier.version_text}) | detail: {err}",
            file=sys.stderr,
        )
        return 3

    print(f"[OK] verified {effective_source}={effective_value!r} against {ssl_so} ({verifier.version_text})")
    return 0


def build_parser():
    parser = argparse.ArgumentParser(description="Verify and resolve PostgreSQL OpenSSL TLS groups")
    sub = parser.add_subparsers(dest="subcmd", required=True)

    p_probe = sub.add_parser("probe")
    p_probe.add_argument("--pg-bin", required=True)
    p_probe.add_argument("--dbsu", default="postgres")
    p_probe.add_argument("--pgdata", default="")
    p_probe.add_argument("--env-file", default="/etc/patroni_env.conf")
    p_probe.add_argument("--patroni-bin", default="/usr/bin/patronictl")
    p_probe.add_argument("--patroni-conf", default="/etc/patroni/patroni.yml")
    p_probe.add_argument("--scope", default="")
    p_probe.add_argument("--group", default="")
    p_probe.add_argument("--check-mode", action="store_true")
    p_probe.add_argument("--candidate", action="append", default=[])

    p_resolve = sub.add_parser("resolve")
    p_resolve.add_argument("--payload", required=True)

    p_rep = sub.add_parser("replica-check")
    p_rep.add_argument("--pg-bin", required=True)
    p_rep.add_argument("--dbsu", default="postgres")
    p_rep.add_argument("--pgdata", default="")
    p_rep.add_argument("--env-file", default="/etc/patroni_env.conf")
    p_rep.add_argument("--patroni-bin", default="/usr/bin/patronictl")
    p_rep.add_argument("--patroni-conf", default="/etc/patroni/patroni.yml")
    p_rep.add_argument("--scope", required=True)
    p_rep.add_argument("--group", default="")
    p_rep.add_argument("--override-ssl-groups", default="")
    p_rep.add_argument("--override-ecdh-curve", default="")
    p_rep.add_argument("--has-both-param-overrides", action="store_true")
    p_rep.add_argument("--check-mode", action="store_true")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.subcmd == "probe":
        return cmd_probe(args)
    if args.subcmd == "resolve":
        return cmd_resolve(args)
    return cmd_replica_check(args)


if __name__ == "__main__":
    sys.exit(main())
