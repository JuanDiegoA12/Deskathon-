#!/usr/bin/env python3
"""Check effective Git identity and the commit objects introduced by a push."""

import argparse
import re
import subprocess
import sys


MATU = ("Matu", "324735343+mateocumbe-jpg@users.noreply.github.com")
JUAN = "JuanDiegoA12"
JUAN_BASE = "c565708cf44d53da4cc0ac8b4dbfaac3ac590506"
JUAN_NOREPLY = re.compile(r"(?:[1-9][0-9]*\+)?JuanDiegoA12@users\.noreply\.github\.com")
IDENT = re.compile(r"(.+) <([^<>]+)> -?\d+ [+-]\d{4}")
OID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")


class CheckFailed(Exception):
    pass


def git(*args):
    result = subprocess.run(
        ["git", "--no-replace-objects", *args], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        text=True, encoding="utf-8", errors="strict", check=False,
    )
    if result.returncode:
        raise CheckFailed(f"Git no pudo verificar {args[0]}.")
    return result.stdout


def allowed(identity, *, historical=False):
    name, email = identity
    if identity == MATU or (historical and identity == ("mateocumbe-jpg", MATU[1])):
        return True
    if name != JUAN:
        return False
    if JUAN_NOREPLY.fullmatch(email):
        return True
    # Use the email already verified in the unchanged commit, without copying it into config.
    return email == git("show", "--no-patch", "--format=%ae", JUAN_BASE).strip()


def check_effective():
    local = (
        git("config", "--local", "--get", "user.name").strip(),
        git("config", "--local", "--get", "user.email").strip(),
    )
    if git("config", "--bool", "--get", "user.useConfigOnly").strip() != "true" or not allowed(local):
        raise CheckFailed("Configura una identidad autorizada y activa user.useConfigOnly.")
    for field in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
        ident = IDENT.fullmatch(git("var", field).rstrip("\n"))
        if not ident or ident.groups() != local:
            raise CheckFailed(f"{field} difiere de la identidad local. Revisa variables de entorno y flags -c.")


def commit_id(ref):
    return git("rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}").strip()


def check_commit(oid):
    record = git("show", "--no-patch", "--format=%an%x00%ae%x00%cn%x00%ce", oid).rstrip("\n").split("\0")
    if len(record) != 4:
        raise CheckFailed(f"No se pudo leer la autoría de {oid}.")
    for label, identity in (("autor", tuple(record[:2])), ("committer", tuple(record[2:]))):
        if not allowed(identity, historical=True):
            raise CheckFailed(f"Identidad de {label} no autorizada en {oid}.")


def check_range(base, tip):
    head = commit_id(tip)
    excluded = [f"^{commit_id(base)}"] if base else []
    for oid in git("rev-list", head, *excluded).splitlines():
        check_commit(oid)


def check_push(updates):
    for line in updates:
        fields = line.split()
        if len(fields) != 4 or not all(OID.fullmatch(fields[index]) for index in (1, 3)):
            raise CheckFailed("Git no proporcionó referencias verificables para el push.")
        _, tip, _, base = fields
        if set(tip) != {"0"}:
            check_range(None if set(base) == {"0"} else base, tip)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    commands.add_parser("effective")
    commands.add_parser("pre-push")
    commit = commands.add_parser("commit")
    commit.add_argument("ref", nargs="?", default="HEAD")
    span = commands.add_parser("range")
    span.add_argument("base")
    span.add_argument("tip", nargs="?", default="HEAD")
    args = parser.parse_args()
    try:
        check_effective()
        if args.action == "commit":
            check_commit(commit_id(args.ref))
        elif args.action == "range":
            check_range(args.base, args.tip)
        elif args.action == "pre-push":
            check_push(sys.stdin)
    except (CheckFailed, OSError, UnicodeError) as exc:
        print(f"Identidad Git: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
