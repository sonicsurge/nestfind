# Security policy

## Reporting a problem

Please report security problems privately, through
[GitHub's private vulnerability reporting](https://github.com/sonicsurge/nestfind/security/advisories/new).
Public issues are visible to everyone, so please keep vulnerability details out
of them.

Include the steps to reproduce the problem, what an attacker could gain, and the
commit you tested. One person maintains this project. I aim to reply within
seven days.

## Supported version

Only the latest commit on `main` is supported.

## Status

Nestfind has been rehearsed in a virtual machine and has no public deployment.
It holds synthetic demo data only. Please test against your own local copy.

## What is already in place

- [Data-flow inventory](docs/security/data-flow-inventory.md): what personal data
  the app stores and who can read it
- [Security overview](docs/security.md): threats, protections and open checks
- [Findings](docs/security/findings.md): each past problem and its status
- [Decisions](docs/adr/README.md): the reasoning behind the security design

CI checks every change with a secret scan, dependency audits for Python and
Node.js, and the security regression tests.
