"""Medhavat Technologies CLI helper for Ed25519 key generation, license signing, and verification.

Usage examples:
  python -m app.cli.license_cli keygen --out-dir ./keys
  python -m app.cli.license_cli sign --private-key ./keys/medhavat_ed25519_private.pem \
      --client-id acme-001 --client-name "Acme Corp" --max-users 50 --domain localhost --days 365
  python -m app.cli.license_cli verify --public-key ./keys/medhavat_ed25519_public.pem --key "<TOKEN>"
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys
from typing import Sequence

from app.core.license import (
    LicenseError,
    generate_ed25519_keypair,
    sign_license_key,
    verify_license_key,
)


def _read_pem_arg(value: str) -> str:
    candidate = Path(value)
    if candidate.is_file():
        return candidate.read_text(encoding="utf-8")
    return value


def _cmd_keygen(args: argparse.Namespace) -> int:
    private_pem, public_pem = generate_ed25519_keypair()
    env_single_line = public_pem.strip().replace("\n", "\\n")

    if args.out_dir:
        out_dir = Path(args.out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        priv_path = out_dir / "medhavat_ed25519_private.pem"
        pub_path = out_dir / "medhavat_ed25519_public.pem"
        priv_path.write_text(private_pem, encoding="utf-8")
        pub_path.write_text(public_pem, encoding="utf-8")
        print(f"Private key saved to: {priv_path}")
        print(f"Public key saved to:  {pub_path}")
    else:
        print("=== MEDHAVAT ED25519 PRIVATE KEY (KEEP SECRET) ===")
        print(private_pem.strip())
        print("\n=== MEDHAVAT ED25519 PUBLIC KEY ===")
        print(public_pem.strip())

    print("\n=== .env CONFIGURATION LINE ===")
    print(f'MEDHAVAT_LICENSE_PUBLIC_KEY="{env_single_line}"')
    return 0


def _cmd_sign(args: argparse.Namespace) -> int:
    private_pem = _read_pem_arg(args.private_key)
    issued_at = datetime.now(timezone.utc)

    if args.expires_at:
        raw_exp = args.expires_at.strip().replace("Z", "+00:00")
        expires_at = datetime.fromisoformat(raw_exp)
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
    else:
        expires_at = issued_at + timedelta(days=args.days)

    features = [f.strip() for f in args.features.split(",") if f.strip()]

    token = sign_license_key(
        private_key_pem=private_pem,
        client_id=args.client_id,
        client_name=args.client_name,
        max_users=args.max_users,
        issued_at=issued_at,
        expires_at=expires_at,
        allowed_domain_or_localhost=args.domain,
        features=features,
        license_code=args.license_code,
        prefixed=args.prefixed,
    )

    if args.json:
        print(
            json.dumps(
                {
                    "license_key": token,
                    "client_id": args.client_id,
                    "client_name": args.client_name,
                    "max_users": args.max_users,
                    "allowed_domain_or_localhost": args.domain,
                    "issued_at": issued_at.isoformat(),
                    "expires_at": expires_at.isoformat(),
                    "features": features,
                },
                indent=2,
            )
        )
    else:
        print(token)
    return 0


def _cmd_verify(args: argparse.Namespace) -> int:
    public_pem = _read_pem_arg(args.public_key)
    hosts = [args.host] if args.host else None
    try:
        verified = verify_license_key(
            args.key,
            public_pem,
            expected_hosts=hosts,
            grace_days=args.grace_days,
        )
    except LicenseError as exc:
        print(
            json.dumps({"valid": False, "code": exc.code, "error": exc.message}, indent=2),
            file=sys.stderr,
        )
        return 1

    print(
        json.dumps(
            {
                "valid": True,
                "status": verified.status,
                "claims": json.loads(verified.claims.model_dump_json()),
            },
            indent=2,
        )
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="medhavat-license",
        description="Medhavat Technologies Ed25519 Subscription License Signer & Verifier",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_keygen = sub.add_parser("keygen", help="Generate a new Ed25519 keypair")
    p_keygen.add_argument(
        "--out-dir",
        type=str,
        default=None,
        help="Optional directory to write private/public PEM files",
    )
    p_keygen.set_defaults(func=_cmd_keygen)

    p_sign = sub.add_parser("sign", help="Sign a client subscription license key")
    p_sign.add_argument(
        "--private-key",
        required=True,
        help="Path to Ed25519 private key PEM file (or raw PEM string)",
    )
    p_sign.add_argument("--client-id", required=True, help="Unique client identifier")
    p_sign.add_argument("--client-name", required=True, help="Licensed organization name")
    p_sign.add_argument(
        "--max-users", type=int, required=True, help="Maximum active user seats (>= 1)"
    )
    p_sign.add_argument(
        "--domain",
        default="localhost",
        help="Bound domain (e.g. timesheet.clientdomain.com, clientdomain.com, localhost, or *)",
    )
    p_sign.add_argument(
        "--days",
        type=int,
        default=365,
        help="Validity duration in days (ignored if --expires-at is set)",
    )
    p_sign.add_argument(
        "--expires-at",
        type=str,
        default=None,
        help="Explicit ISO-8601 UTC expiry timestamp (e.g. 2027-12-31T23:59:59Z)",
    )
    p_sign.add_argument(
        "--features",
        type=str,
        default="timesheets,leaves,approvals,webhooks,api_keys",
        help="Comma-separated feature flags",
    )
    p_sign.add_argument(
        "--license-code",
        type=str,
        default=None,
        help="Optional explicit MLK-XXXX-XXXX-XXXX identifier",
    )
    p_sign.add_argument(
        "--prefixed",
        action="store_true",
        help="Prefix output token with MLK-XXXX-XXXX-XXXX:<jwt>",
    )
    p_sign.add_argument(
        "--json",
        action="store_true",
        help="Output signed token alongside metadata as JSON",
    )
    p_sign.set_defaults(func=_cmd_sign)

    p_verify = sub.add_parser("verify", help="Verify and inspect a signed license key")
    p_verify.add_argument(
        "--public-key",
        required=True,
        help="Path to Ed25519 public key PEM file (or raw PEM string)",
    )
    p_verify.add_argument("--key", required=True, help="License key string to verify")
    p_verify.add_argument(
        "--host",
        default=None,
        help="Optional target host/domain to validate host binding against",
    )
    p_verify.add_argument(
        "--grace-days",
        type=int,
        default=7,
        help="Grace period in days after expires_at",
    )
    p_verify.set_defaults(func=_cmd_verify)

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
